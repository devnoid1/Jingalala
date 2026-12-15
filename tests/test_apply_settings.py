"""Tenant isolation, approval boundaries, and retention for apply setup."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from src.answer_bank.models import AnsweredQuestion
from src.answer_bank.service import AnswerBankService
from src.api.customer_app import app
from src.core.auth.account_deletion import purge_user
from src.core.database import get_db
from src.core.model_registry import load_all_models
from src.core.models import Base, User
from src.core.models.apply import ApplyAnswer, ApplyConsent, ApplyProfile, ApplySettings


@pytest.fixture
def workspace(supabase_auth):
    load_all_models()
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        app.dependency_overrides[get_db] = lambda: db
        try:
            yield TestClient(app), db, supabase_auth.headers
        finally:
            app.dependency_overrides.pop(get_db, None)
    engine.dispose()


def test_apply_settings_require_authentication(workspace):
    client, _, _ = workspace
    for endpoint in ("profile", "settings", "answers", "consents"):
        assert client.get(f"/api/apply/{endpoint}").status_code == 401


def test_application_profiles_and_settings_are_private(workspace):
    client, _, headers = workspace
    alice = headers("apply_alice", "alice@example.com")
    bob = headers("apply_bob", "bob@example.com")

    assert client.put("/api/apply/profile", headers=alice,
                      json={"phone": "555 0100", "sponsorship": False}).status_code == 200
    assert client.get("/api/apply/profile", headers=alice).json()["sponsorship"] is False
    assert client.get("/api/apply/profile", headers=bob).json()["phone"] is None

    response = client.put("/api/apply/settings", headers=alice,
                          json={"min_match": 80, "blocklist": ["Acme Ltd", "ACME"]})
    assert response.status_code == 200
    assert response.json()["blocklist"] == ["acme"]
    assert client.get("/api/apply/settings", headers=bob).json()["min_match"] == 65
    for payload in ({"min_match": 49}, {"quiet_start_hour": 23}, {"timezone": "bad/zone"},
                    {"mode": "unattended"}):
        assert client.put("/api/apply/settings", headers=alice, json=payload).status_code == 422


def test_answers_stay_private_from_other_users_and_legacy_consumers(workspace):
    client, db, headers = workspace
    alice = headers("apply_alice", "alice@example.com")
    bob = headers("apply_bob", "bob@example.com")
    url = "/api/apply/answers"
    draft = {"question": "Will you relocate?", "answer": "No.", "approved": False}

    legacy = AnswerBankService(db, ai_service=object())
    legacy.save_answer(draft["question"], "Legacy answer")
    answer = client.put(url, headers=alice, json=draft).json()
    assert answer["approved"] is False
    assert client.get(url, headers=bob).json()["items"] == []
    assert legacy.find_cached_answer(draft["question"]).answer_text == "Legacy answer"

    approved = client.put(url, headers=alice, json={**draft, "question": "will you RELOCATE", "approved": True})
    assert approved.json()["id"] == answer["id"]
    assert approved.json()["approved"] is True
    assert client.put(url, headers=bob, json={**draft, "answer": "Yes."}).status_code == 200
    assert client.get(url, headers=alice).json()["items"][0]["answer_text"] == "No."
    assert [row.answer_text for row in db.query(AnsweredQuestion)] == ["Legacy answer"]
    assert [row.answer_text for row in legacy.list_unapproved()] == ["Legacy answer"]
    for invalid in ({"question": "Will you relocate?\x00"}, {"answer": "No.\x00"}):
        assert client.put(url, headers=alice, json={**draft, **invalid}).status_code == 422


def test_consent_is_versioned_revocable_and_deleted_with_the_account(workspace):
    client, db, headers = workspace
    alice = headers("apply_alice", "alice@example.com")
    bob = headers("apply_bob", "bob@example.com")
    url = "/api/apply/consents/auto_apply"

    assert client.put(url, headers=alice, json={"granted": True, "version": "0"}).status_code == 422
    assert client.put(url, headers=alice, json={"granted": "true", "version": "1"}).status_code == 422
    granted = client.put(url, headers=alice, json={"granted": True, "version": "1"}).json()
    assert granted["grantedAt"].endswith("Z")
    assert client.put(url, headers=alice, json={"granted": True, "version": "1"}).json() == granted
    assert all(item["grantedAt"] is None for item in client.get("/api/apply/consents", headers=bob).json()["items"])
    assert client.put(url, headers=alice, json={"granted": False, "version": "1"}).json()["grantedAt"] is None

    for actor in (alice, bob):
        assert client.put("/api/apply/profile", headers=actor, json={"phone": "555 0102"}).status_code == 200
        assert client.put("/api/apply/settings", headers=actor, json={"daily_cap": 5}).status_code == 200
        assert client.put("/api/apply/answers", headers=actor, json={
            "question": "Available to start?", "answer": "In May.", "approved": True,
        }).status_code == 200

    user = db.query(User).filter_by(auth_user_id="apply_alice").one()
    uid = user.id
    purge_user(db, user)
    for model in (ApplyProfile, ApplySettings, ApplyAnswer, ApplyConsent):
        assert db.query(model).filter_by(user_id=uid).count() == 0
    assert client.get("/api/apply/answers", headers=bob).json()["total"] == 1


def test_demographic_answers_need_consent_and_are_encrypted(workspace, monkeypatch):
    from cryptography.fernet import Fernet

    from src.core.config import settings

    monkeypatch.setattr(settings, "token_encryption_key", None)
    client, db, headers = workspace
    alice = headers("apply_alice", "alice@example.com")
    bob = headers("apply_bob", "bob@example.com")
    eeo = "/api/apply/profile/eeo"
    consent = "/api/apply/consents/eeo"
    data = {"veteran_status": "Protected veteran"}

    assert client.put(eeo, headers=alice, json=data).status_code == 409
    assert client.put(consent, headers=alice, json={"granted": True, "version": "1"}).status_code == 200
    assert client.put(eeo, headers=alice, json=data).status_code == 503
    db.rollback()
    assert db.query(ApplyProfile).count() == 0
    monkeypatch.setattr(settings, "token_encryption_key", Fernet.generate_key().decode())
    assert client.put(eeo, headers=alice, json=data).status_code == 200
    row = db.query(ApplyProfile).one()
    assert row.eeo_encrypted and data["veteran_status"] not in row.eeo_encrypted
    assert data["veteran_status"] not in row.data
    read = client.get(eeo, headers=alice)
    assert read.json()["veteran_status"] == data["veteran_status"]
    assert read.headers["Cache-Control"] == "no-store"
    assert client.get(eeo, headers=bob).json()["veteran_status"] == "Prefer not to say"
    monkeypatch.setattr(settings, "token_encryption_key", Fernet.generate_key().decode())
    assert client.get(eeo, headers=alice).status_code == 503
    assert client.put(consent, headers=alice, json={"granted": False, "version": "1"}).status_code == 200
    db.refresh(row)
    assert row.eeo_encrypted is None
    assert client.put(eeo, headers=alice, json=data).status_code == 409
    assert client.put(consent, headers=alice, json={"granted": True, "version": "1"}).status_code == 200
    assert client.get(eeo, headers=alice).json()["veteran_status"] == "Prefer not to say"


def test_extended_profile_is_private_and_preserves_zero_and_false(workspace):
    from src.core.models import User
    from src.jobify.apply import candidate

    client, db, headers = workspace
    actor = headers("extended_alice", "extended@example.com")
    other = headers("extended_bob", "second@example.com")
    url = "/api/apply/profile"
    details = {"application_email": "apply@example.com", "postal_code": "012345", "serving_notice": False,
               "city": "Example City", "country": "India", "address": "Private Street", "notice_days": 0,
               "graduation_year": 2022, "india_work_auth": True, "us_future_sponsorship": True,
               "variable_ctc": 0, "current_company": "Example", "github": "https://github.com/example"}
    assert client.put(url, headers=actor, json=details).status_code == 200
    for invalid in ({"education_start": 2023}, {"current_ctc": -1}, {"application_email": "bad"},
                    {"github": "https://github.com.evil.example/a"}, {"postal_code": "!"}):
        assert client.put(url, headers=actor, json=invalid).status_code == 422
    response = client.put(url, headers=actor, json={"phone": "555 0100"}).json()
    assert all(response[k] == v for k, v in details.items())
    assert client.get(url, headers=other).json()["application_email"] is None
    user = db.query(User).filter_by(email="extended@example.com").one()
    person = candidate.build(db, user)
    assert person.location == "Example City, India" and person.current_company == "Example"
    assert person.email == "apply@example.com" and person.github == details["github"]
    assert person.details["variable_ctc"] == 0 and person.details["serving_notice"] is False
    assert client.put(url, headers=actor, json={"postal_code": None}).json()["postal_code"] is None
