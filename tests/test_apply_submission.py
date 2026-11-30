"""Exercise the employer preview, explicit submission, and receipts with a synthetic HTTPS provider."""

import json
from datetime import datetime, timedelta
from types import SimpleNamespace

import httpx
import pytest
from pydantic import SecretStr

from src.core.config import settings
from src.core.models import Application, CreditTransaction, UserJob
from src.core.models.apply import ApplyRun
from src.jobify.apply import greenhouse, submission
from src.workers.apply import submit_run
from tests.test_apply_settings import review_workspace, workspace  # noqa: F401


@pytest.fixture
def employer(review_workspace, monkeypatch):
    client, db, alice, bob, job = review_workspace
    job.url = "https://boards.greenhouse.io/fixture/jobs/123"
    db.commit()
    monkeypatch.setattr(settings, "apply_greenhouse_boards", ("fixture",))
    monkeypatch.setattr(settings, "apply_greenhouse_keys", {"fixture": SecretStr("synthetic-key")})
    form = {
        "id": 123, "internal_job_id": 123, "title": job.title, "company_name": job.company,
        "questions": [
            {"label": label, "required": True, "fields": [{"name": name, "type": "input_text"}]}
            for name, label in (("first_name", "First name"), ("last_name", "Last name"), ("email", "Email"))
        ] + [
            {"label": "Resume", "required": True, "fields": [
                {"name": "resume", "type": "input_file"}, {"name": "resume_text", "type": "textarea"},
            ]},
            {"label": "Select your preferred shifts", "required": True, "fields": [
                {"name": "question_42[]", "type": "multi_value_multi_select", "values": [
                    {"label": "Day", "value": 1}, {"label": "Night", "value": 2},
                ]},
            ]},
        ],
    }
    sent, queued = [], []
    outcome = {"status": 201, "json": {"success": True, "application_id": "fixture-123"}}

    def provider(request):
        assert str(request.url.copy_with(query=None)) == "https://boards-api.greenhouse.io/v1/boards/fixture/jobs/123"
        if request.method == "GET":
            assert request.url.params["questions"] == "true"
            assert "Authorization" not in request.headers
            return httpx.Response(200, json=form)
        assert request.headers["Authorization"].startswith("Basic ")
        sent.append(json.loads(request.content))
        if outcome.get("timeout"):
            raise httpx.ReadTimeout("controlled timeout", request=request)
        return httpx.Response(outcome["status"], json=outcome["json"])

    def provider_client(**options):
        return httpx.Client(transport=httpx.MockTransport(provider), **options)

    def dispatch(name, args, **options):
        assert name == submission.RUN_TASK
        assert options["queue"] == settings.apply_queue
        queued.append(args[0])
        return True

    monkeypatch.setattr(submission, "httpx", SimpleNamespace(Client=provider_client))
    monkeypatch.setattr(submission.task_dispatch, "send", dispatch)
    draft_url = f"/api/apply/reviews/{job.id}"
    draft = client.post(draft_url, headers=alice).json()
    response = client.post(f"{draft_url}/approve", headers=alice, json={"revision": draft["revision"]})
    assert response.status_code == 200
    return SimpleNamespace(client=client, db=db, alice=alice, bob=bob, draft=draft,
                           url=f"{draft_url}/submission", queued=queued, sent=sent,
                           form=form, outcome=outcome, provider_client=provider_client)


def _preview(employer):
    response = employer.client.post(f"{employer.url}/preview", headers=employer.alice,
                                    json={"revision": employer.draft["revision"]})
    assert response.status_code == 200, response.text
    return response.json()


def _confirm(employer, preview, **overrides):
    body = {"revision": preview["revision"], "creditCost": preview["creditCost"], "values": {
        **preview["values"], "question_42": ["1", "2"], **overrides,
    }}
    return employer.client.post(f"{employer.url}/confirm", headers=employer.alice, json=body)


def _work(employer):
    with employer.provider_client() as client:
        submit_run(employer.db, employer.queued[-1], client)


def _status(employer, actor=None):
    return employer.client.get(employer.url, headers=actor or employer.alice).json()["run"]


def test_only_confirmed_form_is_sent_and_proof_is_private(employer):
    preview = _preview(employer)
    assert preview["state"] == "preview"
    assert preview["values"]["first_name"] == "Alice"
    assert preview["values"]["last_name"] == "Demo"
    assert not employer.sent and not employer.queued
    assert _status(employer, employer.bob) is None
    assert _confirm(employer, preview, question_42=["999"]).status_code == 422
    assert _confirm(employer, preview, resume_text="").status_code == 422
    assert _confirm(employer, preview, undisclosed="value").status_code == 422
    assert _confirm(employer, preview).json()["state"] == "queued"
    assert _confirm(employer, preview).json()["state"] == "queued"
    assert employer.queued[0] == employer.queued[1]
    assert not employer.sent and employer.db.query(Application).count() == 0
    _work(employer)
    _work(employer)
    assert len(employer.sent) == 1
    assert employer.sent[0]["question_42"] == [1, 2]
    result = _status(employer)
    assert result["state"] == "applied" and result["receipt"]["reference"] == "fixture-123"
    assert result["values"]["question_42"] == ["1", "2"]
    app = employer.db.query(Application).one()
    assert app.status == "applied" and json.loads(app.proof_notes)["accepted"]
    assert employer.db.query(UserJob).one().applied_at is not None
    assert employer.db.query(CreditTransaction).filter_by(action="auto_apply").one().amount == -10
    assert employer.db.query(CreditTransaction).filter_by(action="auto_apply_refund").count() == 0


@pytest.mark.parametrize("change", ["question", "consent", "timeout", "ambiguous_success"])
def test_worker_refunds_without_marking_applied_when_proof_is_missing(employer, change):
    preview = _preview(employer)
    assert _confirm(employer, preview).status_code == 200
    if change == "question":
        employer.form["questions"][-1]["label"] = "Changed question"
    elif change == "consent":
        employer.client.put("/api/apply/consents/auto_apply", headers=employer.alice,
                            json={"version": "1", "granted": False})
    elif change == "timeout":
        employer.outcome["timeout"] = True
    else:
        employer.outcome["json"] = {"message": "No receipt"}
    _work(employer)
    _work(employer)
    assert len(employer.sent) == (1 if change in {"timeout", "ambiguous_success"} else 0)
    result = _status(employer)
    assert result["state"] == ("unverified" if employer.sent else "failed")
    assert result["receipt"] is None
    assert result["refunded"] is True
    assert employer.db.query(Application).count() == 0
    assert employer.db.query(CreditTransaction).filter_by(action="auto_apply_refund").one().amount == 10


def test_required_provider_consent_and_expired_preview_prevent_submission(employer):
    employer.form["data_compliance"] = [{"requires_processing_consent": True}]
    blocked = _preview(employer)
    assert blocked["form"]["blocked"]
    assert _confirm(employer, blocked).json()["error"]["code"] == "FORM_REQUIRES_MANUAL"
    employer.form.pop("data_compliance")
    preview = _preview(employer)
    run = employer.db.query(ApplyRun).one()
    run.expires_at = datetime.utcnow() - timedelta(seconds=1)
    employer.db.commit()
    assert _confirm(employer, preview).json()["error"]["code"] == "REVIEW_EXPIRED"
    assert not employer.queued


@pytest.mark.parametrize("url", [
    "http://boards.greenhouse.io/fixture/jobs/123",
    "https://boards.greenhouse.io.attacker.test/fixture/jobs/123",
    "https://boards.greenhouse.io/internal/jobs/123",
    "https://boards.greenhouse.io/fixture/jobs/../other",
    "https://other.test/?gh_jid=123",
])
def test_only_canonical_external_greenhouse_postings_can_receive_data(url):
    assert greenhouse.posting_for(url) is None


def test_public_preview_without_enrollment_never_dispatches(employer, monkeypatch):
    monkeypatch.setattr(settings, "apply_greenhouse_boards", ())
    preview = _preview(employer)
    assert preview["canSubmit"] is False
    assert _confirm(employer, preview).json()["error"]["code"] == "SUBMISSION_UNAVAILABLE"
    assert not employer.queued and not employer.sent


def test_expiry_task_refunds_interrupted_send_without_retry(employer, monkeypatch):
    from contextlib import nullcontext

    from src.workers import apply

    preview = _preview(employer)
    assert _confirm(employer, preview).json()["state"] == "queued"
    run = employer.db.query(ApplyRun).one()
    run.state = "sending"
    run.submit_attempted_at = datetime.utcnow() - timedelta(minutes=6)
    employer.db.commit()
    monkeypatch.setattr(apply, "SessionLocal", lambda: nullcontext(employer.db))
    apply.expire_apply_runs()
    apply.expire_apply_runs()
    _work(employer)
    assert not employer.sent
    result = _status(employer)
    assert result["state"] == "unverified" and result["refunded"]
    assert employer.db.query(CreditTransaction).filter_by(action="auto_apply_refund").count() == 1


def test_confirmation_binds_the_displayed_cost_and_payload(employer):
    preview = _preview(employer)
    bad_cost = employer.client.post(f"{employer.url}/confirm", headers=employer.alice, json={
        "revision": preview["revision"], "creditCost": 0,
        "values": {**preview["values"], "question_42": ["1"]},
    })
    assert bad_cost.json()["error"]["code"] == "SUBMISSION_COST_CHANGED"
    assert not employer.queued
    assert _confirm(employer, preview).status_code == 200
    changed = _confirm(employer, preview, question_42=["1"])
    assert changed.json()["error"]["code"] == "SUBMISSION_CONFIRMED"
    assert len(employer.queued) == 1


def test_worker_rechecks_consent_after_durable_attempt_marker(employer, monkeypatch):
    preview = _preview(employer)
    assert _confirm(employer, preview).status_code == 200
    mark = submission.begin_attempt

    def revoke_after_marker(db, run, form):
        result = mark(db, run, form)
        response = employer.client.put("/api/apply/consents/auto_apply", headers=employer.alice,
                                      json={"version": "1", "granted": False})
        assert response.status_code == 200
        return result

    monkeypatch.setattr(submission, "begin_attempt", revoke_after_marker)
    _work(employer)
    assert not employer.sent
    result = _status(employer)
    assert result["state"] == "failed" and result["refunded"] and not result["attempted"]


def _task_list(employer, actor=None):
    response = employer.client.get("/api/apply/tasks", headers=actor or employer.alice)
    assert response.status_code == 200
    return response.json()["items"]


def test_manual_form_task_is_private_idempotent_and_clears_without_sending(employer):
    employer.form["data_compliance"] = [{"requires_processing_consent": True}]
    _preview(employer)
    first, = _task_list(employer)
    assert first["kind"] == "manual_form"
    assert first["postingUrl"] == "https://job-boards.greenhouse.io/fixture/jobs/123"
    _preview(employer)
    assert _task_list(employer) == [first]
    assert _task_list(employer, employer.bob) == []
    url = f"/api/apply/tasks/{first['id']}/complete"
    body = {"basis": first["basis"]}
    assert employer.client.post(url, headers=employer.bob, json=body).status_code == 404
    assert employer.client.post(url, headers=employer.alice, json=body).status_code == 204
    assert employer.client.post(url, headers=employer.alice, json=body).status_code == 204
    _preview(employer)
    assert _task_list(employer) == []
    assert not employer.queued and not employer.sent
    assert employer.db.query(Application).count() == 0


def test_changed_form_creates_task_until_the_candidate_reopens_current_form(employer):
    preview = _preview(employer)
    assert _confirm(employer, preview).status_code == 200
    employer.form["questions"][-1]["label"] = "Changed question"
    _work(employer)
    first, = _task_list(employer)
    assert first["kind"] == "review_form"
    assert not employer.sent
    _preview(employer)
    assert _task_list(employer) == []


def test_unverified_receipt_reminder_expires_without_resending(employer):
    from src.core.models.apply import ApplyTask

    preview = _preview(employer)
    assert _confirm(employer, preview).status_code == 200
    employer.outcome["timeout"] = True
    _work(employer)
    _work(employer)
    first, = _task_list(employer)
    assert first["kind"] == "check_receipt"
    task = employer.db.query(ApplyTask).one()
    assert task.expires_at - task.created_at == timedelta(hours=48)
    task.expires_at = datetime.utcnow() - timedelta(seconds=1)
    employer.db.commit()
    assert _task_list(employer) == []
    response = employer.client.post(f"/api/apply/tasks/{first['id']}/complete", headers=employer.alice,
                                    json={"basis": first["basis"]})
    assert response.status_code == 409
    assert len(employer.sent) == 1
    assert employer.db.query(Application).count() == 0


def test_withdrawing_consent_closes_unsent_reminders(employer):
    preview = _preview(employer)
    assert _confirm(employer, preview).status_code == 200
    employer.form["questions"][-1]["label"] = "Changed question"
    _work(employer)
    assert len(_task_list(employer)) == 1
    response = employer.client.put("/api/apply/consents/auto_apply", headers=employer.alice,
                                   json={"version": "1", "granted": False})
    assert response.status_code == 200
    assert _task_list(employer) == []
