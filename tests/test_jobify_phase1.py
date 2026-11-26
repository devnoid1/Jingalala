"""Jobify Phase 1: /api/me, /api/me/subscription, /api/jobs, per-user saved/applied."""

import json
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.config import settings
from src.database import get_db
from src.models import Application, Base, CandidateProfile, Job, User
from src.jobify.jobs import service as jj


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()
    engine.dispose()


@pytest.fixture
def client(db_session, supabase_auth):
    from main import app

    app.dependency_overrides[get_db] = lambda: db_session
    yield TestClient(app)
    app.dependency_overrides.pop(get_db, None)


def _job(**kw):
    base = dict(job_id=kw.get("title", "j"), title="Backend Engineer", company="Acme", location="Bengaluru, India",
                description="Build APIs.\n- Design REST services\n- Own Postgres schema", tags=json.dumps(["python", "postgres"]),
                fetched_at=datetime.utcnow())
    base.update(kw)
    return Job(**base)


@pytest.fixture
def jobs(db_session):
    rows = [
        _job(title="Senior Python Engineer", tags=json.dumps(["python", "fastapi"]), salary_min=3_000_000, salary_max=4_500_000,
             salary_currency="INR", experience_level="5-8 years", fetched_at=datetime.utcnow() - timedelta(days=3)),
        _job(title="Go Platform Engineer", company="Quarry", location="Remote", has_remote=True, tags=json.dumps(["go", "kubernetes"]),
             salary_min=150_000, salary_max=190_000, salary_currency="USD", fetched_at=datetime.utcnow() - timedelta(days=1)),
        _job(title="Backend Intern", company="Tessellate", location="Pune, India", work_mode="hybrid",
             tags=json.dumps(["python", "django"]), fetched_at=datetime.utcnow()),
    ]
    db_session.add_all(rows)
    db_session.commit()
    return rows


def _auth(supabase_auth, who="a"):
    return supabase_auth.headers(f"user_{who}", f"{who}@example.com")


# --- me / subscription ---------------------------------------------------------

def test_me_requires_auth(client):
    res = client.get("/api/me")
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "UNAUTHENTICATED"


def test_me_and_default_subscription(client, supabase_auth):
    me = client.get("/api/me", headers=_auth(supabase_auth)).json()
    assert {k: me[k] for k in ("id", "email", "avatar", "source")} == {"id": "user_a", "email": "a@example.com", "avatar": None, "source": "account"}
    assert me["name"]  # full_name from provisioning, else email
    sub = client.get("/api/me/subscription", headers=_auth(supabase_auth)).json()
    assert sub["plan"] is None and sub["status"] == "none"
    assert sub["creditsRemaining"] == settings.welcome_credits and sub["freeStart"] is True and sub["access"] is True
    assert sub["isAdmin"] is False


def test_subscription_reports_admin_access_from_server_user(client, supabase_auth, db_session):
    client.get("/api/me", headers=_auth(supabase_auth))
    user = db_session.query(User).filter(User.auth_user_id == "user_a").one()
    user.is_superuser = True
    db_session.commit()

    sub = client.get("/api/me/subscription", headers=_auth(supabase_auth)).json()
    assert sub["isAdmin"] is True


def test_subscription_maps_paid_tier(client, supabase_auth, db_session):
    client.get("/api/me", headers=_auth(supabase_auth))
    user = db_session.query(User).filter(User.auth_user_id == "user_a").one()
    user.subscription_tier, user.subscription_status = "pro", "active"
    user.current_period_end = datetime(2026, 12, 5)
    db_session.commit()
    sub = client.get("/api/me/subscription", headers=_auth(supabase_auth)).json()
    assert (sub["plan"], sub["status"], sub["renewsAt"]) == ("pro", "active", "2026-12-05T00:00:00Z")


# --- jobs list / detail -----------------------------------------------------------

def test_job_shape(client, supabase_auth, jobs):
    body = client.get("/api/jobs", headers=_auth(supabase_auth), params={"sort": "recent"}).json()
    assert set(body) == {"items", "total", "page", "pageSize"} and body["total"] == 3
    intern, remote, senior = body["items"]
    assert intern["type"] == "Internship" and intern["workMode"] == "Hybrid" and intern["country"] == "India"
    assert remote["workMode"] == "Remote" and remote["salary"] == "$150K–$190K"
    assert senior["salary"] == "₹30L–₹45L" and senior["experience"] == "5-8 years"
    # the list leaves out the description and responsibilities (the drawer fetches them); the detail route has both
    assert "description" not in senior and "responsibilities" not in senior
    full = client.get(f"/api/jobs/{senior['id']}", headers=_auth(supabase_auth)).json()
    assert full["responsibilities"] == ["Design REST services", "Own Postgres schema"] and full["description"].startswith("Build APIs.")
    assert isinstance(senior["id"], str) and senior["skills"] == ["python", "fastapi"]
    assert all(j["match"] == 0 for j in body["items"])  # no CandidateProfile yet


def test_filters(client, supabase_auth, jobs):
    h = _auth(supabase_auth)
    get = lambda **p: [j["title"] for j in client.get("/api/jobs", headers=h, params=p).json()["items"]]
    assert get(workModes=["Remote"]) == ["Go Platform Engineer"]
    assert get(types=["Internship"]) == ["Backend Intern"]
    assert sorted(get(countries=["India"])) == ["Backend Intern", "Senior Python Engineer"]
    assert get(skills=["fastapi"]) == ["Senior Python Engineer"]
    assert get(minSalaryUsd=100000) == ["Go Platform Engineer"]  # INR 45L ≈ $54K
    assert "Senior Python Engineer" not in get(maxYears=2)
    assert get(q="quarry") == ["Go Platform Engineer"]
    assert get(sort="salary")[0] == "Go Platform Engineer"


def test_pagination(client, supabase_auth, jobs):
    body = client.get("/api/jobs", headers=_auth(supabase_auth), params={"page": 2, "pageSize": 2, "sort": "title"}).json()
    assert (body["total"], body["page"], body["pageSize"], len(body["items"])) == (3, 2, 2, 1)


def test_match_uses_profile_and_match_only(client, supabase_auth, db_session, jobs):
    client.get("/api/me", headers=_auth(supabase_auth))      # first request provisions the user
    user = db_session.query(User).filter(User.auth_user_id == "user_a").one()
    db_session.add(CandidateProfile(user_identifier=f"user_{user.id}", full_name="A", email="a@example.com", username="a", skills=json.dumps(["python", "fastapi", "postgres"]),
                                    target_roles=json.dumps(["python engineer"]), years_of_experience=6,
                                    target_locations=json.dumps(["india"])))
    db_session.commit()
    body = client.get("/api/jobs", headers=_auth(supabase_auth), params={"sort": "match"}).json()
    top = body["items"][0]
    assert top["title"] == "Senior Python Engineer" and top["match"] == 100
    only = client.get("/api/jobs", headers=_auth(supabase_auth), params={"matchOnly": "true"}).json()
    assert [j["title"] for j in only["items"]] == ["Senior Python Engineer"]


def test_job_detail_and_404(client, supabase_auth, jobs):
    h = _auth(supabase_auth)
    assert client.get(f"/api/jobs/{jobs[0].id}", headers=h).json()["title"] == "Senior Python Engineer"
    res = client.get("/api/jobs/99999", headers=h)
    assert res.status_code == 404 and res.json()["error"]["code"] == "NOT_FOUND"


# --- saved / applied ----------------------------------------------------------------

def test_saved_toggle_and_explicit(client, supabase_auth, jobs):
    h, jid = _auth(supabase_auth), jobs[0].id
    assert client.put(f"/api/me/jobs/{jid}/saved", headers=h).json()["saved"] == [str(jid)]
    assert client.put(f"/api/me/jobs/{jid}/saved", headers=h).json()["saved"] == []
    assert client.put(f"/api/me/jobs/{jid}/saved", headers=h, json={"saved": True}).json()["saved"] == [str(jid)]
    assert client.put(f"/api/me/jobs/{jid}/saved", headers=h, json={"saved": True}).json()["saved"] == [str(jid)]


def test_applied_is_idempotent_and_creates_no_application(client, supabase_auth, db_session, jobs):
    h, jid = _auth(supabase_auth), jobs[0].id
    assert client.post(f"/api/me/jobs/{jid}/applied", headers=h).json()["applied"] == [str(jid)]
    assert client.post(f"/api/me/jobs/{jid}/applied", headers=h).json()["applied"] == [str(jid)]
    # JobsPage.apply() creates the card via POST /applications (Phase 2); no duplicate here.
    assert db_session.query(Application).count() == 0


def test_unknown_job_state_404(client, supabase_auth, jobs):
    assert client.put("/api/me/jobs/99999/saved", headers=_auth(supabase_auth)).status_code == 404


def test_user_state_is_isolated(client, supabase_auth, db_session, jobs):
    a, b, jid = _auth(supabase_auth, "a"), _auth(supabase_auth, "b"), jobs[0].id
    client.put(f"/api/me/jobs/{jid}/saved", headers=a)
    client.post(f"/api/me/jobs/{jid}/applied", headers=a)
    assert client.get("/api/me/jobs/state", headers=b).json() == {"saved": [], "applied": []}
    assert client.get("/api/me/jobs/state", headers=a).json() == {"saved": [str(jid)], "applied": [str(jid)]}


# --- mapper units ---------------------------------------------------------------------

@pytest.mark.parametrize("loc,expected", [("Remote", "Remote"), ("San Francisco, CA", "USA"),
                                          ("Gurugram", "India"), ("Berlin, Germany", "Germany"), ("", "Remote")])
def test_country(loc, expected):
    assert jj.job_country(Job(location=loc)) == expected


def test_sparse_job_degrades_gracefully():
    ui = jj.to_ui_job(Job(id=7, title="Engineer"))
    assert (ui["salary"], ui["experience"], ui["workMode"], ui["skills"], ui["postedDaysAgo"]) == \
        ("Not disclosed", "Not specified", "Onsite", [], 0)

# --- matching profile ----------------------------------------------------------------

def test_profile_empty_then_saved_drives_match(client, supabase_auth, jobs):
    h = _auth(supabase_auth)
    assert client.get("/api/me/profile", headers=h).json() == {
        "skills": [], "targetRoles": [], "yearsOfExperience": None, "locations": [], "complete": False}
    saved = client.put("/api/me/profile", headers=h, json={
        "skills": [" Python ", "python", "FastAPI"], "targetRoles": ["Python Engineer"],
        "yearsOfExperience": 6, "locations": ["India"]}).json()
    assert saved["skills"] == ["Python", "FastAPI"] and saved["complete"] is True
    assert client.get("/api/me/profile", headers=h).json() == saved
    top = client.get("/api/jobs", headers=h, params={"sort": "match"}).json()["items"][0]
    assert top["title"] == "Senior Python Engineer" and top["match"] > 80


def test_profile_validation(client, supabase_auth):
    h = _auth(supabase_auth)
    res = client.put("/api/me/profile", headers=h, json={"skills": ["x"], "yearsOfExperience": -1})
    assert res.status_code == 422 and res.json()["error"]["code"] == "VALIDATION_ERROR"
    assert client.put("/api/me/profile", headers=h, json={"skills": ["s"] * 51}).status_code == 422


def test_profile_is_per_user(client, supabase_auth):
    client.put("/api/me/profile", headers=_auth(supabase_auth, "a"), json={"skills": ["go"]})
    assert client.get("/api/me/profile", headers=_auth(supabase_auth, "b")).json()["skills"] == []


# --- job modal: sections and match breakdown -------------------------------------------

def test_empty_profile_gives_no_match(client, supabase_auth, jobs):
    """A profile row with no skills and no roles used to score every job a flat 25% (neutral years + location)."""
    h = _auth(supabase_auth)
    client.put("/api/me/profile", headers=h, json={"skills": [], "targetRoles": [], "locations": ["India"], "yearsOfExperience": 5})
    items = client.get("/api/jobs", headers=h).json()["items"]
    assert items and all(j["match"] == 0 for j in items)
    detail = client.get(f"/api/jobs/{items[0]['id']}", headers=h).json()
    assert detail["matchDetail"] is None


def test_job_detail_sections_come_from_the_posting(client, supabase_auth, db_session):
    row = _job(title="Sectioned", description="Acme builds rockets.\n\nWhat you'll do:\n- Build the launch API\n- Own on-call\n"
                                               "Requirements\n- 5+ years Python\nBenefits:\n- Remote-first")
    plain = _job(title="Plain snippet", description="...Backend EngineerLocation: San Francisco (On-site)")
    db_session.add_all([row, plain])
    db_session.commit()
    h = _auth(supabase_auth)
    one = client.get(f"/api/jobs/{row.id}", headers=h).json()
    assert one["overview"] == "Acme builds rockets."
    assert one["responsibilities"] == ["Build the launch API", "Own on-call"]
    assert one["requirements"] == ["5+ years Python"] and one["benefits"] == ["Remote-first"]
    two = client.get(f"/api/jobs/{plain.id}", headers=h).json()
    assert two["requirements"] == [] and two["benefits"] == []   # nothing invented for a bare snippet
    assert two["overview"].startswith("...Backend Engineer")


def test_match_breakdown_agrees_with_the_score(client, supabase_auth, jobs):
    h = _auth(supabase_auth)
    client.put("/api/me/profile", headers=h, json={"skills": ["Python", "FastAPI"], "targetRoles": ["Python Engineer"],
                                                   "yearsOfExperience": 6, "locations": ["India"]})
    top = client.get("/api/jobs", headers=h, params={"sort": "match"}).json()["items"][0]
    d = client.get(f"/api/jobs/{top['id']}", headers=h).json()["matchDetail"]
    assert d["score"] == top["match"] and d["label"] == "Strong match"
    assert {s["key"] for s in d["signals"]} == {"skills", "role", "experience", "location"}
    assert sum(s["weight"] for s in d["signals"]) == 100
    assert sorted(d["sharedSkills"]) == ["fastapi", "python"]


def test_job_without_a_description_gets_a_fact_only_overview(client, supabase_auth, db_session):
    row = _job(title="Backend Java Developer", company="NAM Info", location="Delhi, India", description="")
    db_session.add(row)
    db_session.commit()
    one = client.get(f"/api/jobs/{row.id}", headers=_auth(supabase_auth)).json()
    assert one["overview"].startswith("NAM Info is hiring for Backend Java Developer in Delhi, India")
    assert "responsibilities" in one and one["requirements"] == []


def test_contact_lookup_is_gone(client, supabase_auth, jobs):
    h = _auth(supabase_auth)
    assert client.post(f"/api/jobs/{jobs[0].id}/contacts", headers=h).status_code in (404, 405)
    assert client.get(f"/api/jobs/{jobs[0].id}/contacts", headers=h).status_code in (404, 405)
