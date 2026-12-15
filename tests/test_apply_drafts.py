"""Auto-apply Phase 1b: drafts, review, approval, the one confirmed send, and what it costs.

The service and route tests stub the browser (``runs._engines``) and the queue (``task_dispatch.send``);
the browser tests at the end send a fictional Greenhouse-shaped form to a local server and prove the send
happens once, only with the approved values, and never when the form changed.
"""

import json
import os
import threading
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from src.api.customer_app import app
from src.core.config import settings
from src.core.database import get_db
from src.core.model_registry import load_all_models
from src.core.models import Application, Base, Job, ResumeProfile, User, UserJob
from src.core.models.apply import ApplyAnswer, ApplyDraft
from src.jobify.apply import candidate as candidate_mod
from src.jobify.apply import runs
from src.jobify.apply.forms.fields import FieldResult, Report
from src.services import task_dispatch

FIXTURES = Path(__file__).parent / "fixtures" / "apply_forms"
GH_URL = "https://job-boards.greenhouse.io/northwind/jobs/1"
RESUME = {
    "basics": {"name": "Asha Rao", "email": "candidate@example.com", "phone": "+91 98765 43210", "city": "Bengaluru",
               "country": "India", "linkedin": "https://www.linkedin.com/in/example"},
    "experience": [{"id": "e1", "role": "Backend Engineer", "company": "Example Corp", "current": True,
                    "start": "2022", "bullets": ["Built the billing API <v2> & its tests."]}],
    "skills": [{"id": "s1", "name": "Python"}],
}


@pytest.fixture
def ws(supabase_auth, monkeypatch):
    from src.services import catalog_fetch

    # Test users must not trigger a catalog refresh or contact Redis at sign-up.
    monkeypatch.setattr(catalog_fetch, "claim", lambda *args, **kwargs: False)
    load_all_models()
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    queued: list[tuple[str, list]] = []
    monkeypatch.setattr(task_dispatch, "send", lambda name, args=(), **_: queued.append((name, list(args))) or True)
    monkeypatch.setattr(settings, "apply_browser_enabled", True)
    with Session(engine) as db:
        app.dependency_overrides[get_db] = lambda: db
        try:
            yield SimpleNamespace(client=TestClient(app), db=db, headers=supabase_auth.headers, queued=queued)
        finally:
            app.dependency_overrides.pop(get_db, None)
    engine.dispose()


def _user(ws, name="alice", credits=50, consent=True):
    h = ws.headers(f"draft_{name}", f"{name}@example.com")
    assert ws.client.get("/api/apply/profile", headers=h).status_code == 200      # provisions the account
    user = ws.db.query(User).filter(User.email == f"{name}@example.com").one()
    user.credits_balance = credits
    ws.db.add(ResumeProfile(user_id=user.id, data=json.dumps(RESUME)))
    ws.db.commit()
    if consent:
        assert ws.client.put("/api/apply/consents/auto_apply", headers=h, json={"granted": True, "version": "1"}).status_code == 200
    return h, user


def _job(ws, url=GH_URL):
    job = Job(job_id=f"j-{len(ws.db.query(Job).all())}", title="Backend Engineer", company="Northwind Labs", url=url)
    ws.db.add(job)
    ws.db.commit()
    return job


def _report(ok=True):
    fields = [
        FieldResult("First Name", "text", True, "filled", "profile:first_name", "Asha"),
        FieldResult("Resume/CV", "file", True, "filled", "profile:resume", "/tmp/x/Asha_Rao_Resume.pdf"),
        FieldResult("Are you legally authorized to work in India?", "select", True, "filled", "answers~overlap", "Yes",
                    guessed=True, matched="Authorized to work in India?", options=["Select...", "Yes", "No"]),
        FieldResult("Why do you want to work at Northwind Labs?", "textarea", True, "ask"),
        FieldResult("Phone", "tel", False, "skipped"),
    ]
    return Report(url=GH_URL, portal="greenhouse", ok=ok, fields=fields if ok else [], signature="sig-1",
                  error="" if ok else "no form fields found on the page")


def _stub_engines(monkeypatch, report=None, outcome=None, seen=None):
    seen = seen if seen is not None else {}

    def run(url, cand, matcher=None, *, inspect_only=False):
        seen["cand"] = cand
        seen["resume_exists"] = bool(cand.resume_path) and Path(cand.resume_path).is_file()
        seen["inspect_only"] = inspect_only
        return report or _report()

    def send(url, approved, sig, *, authorize, application_code=None):
        seen["provider"] = application_code
        authorize()
        seen["sent"] = approved
        seen["sig"] = sig
        seen["resume_exists"] = any(f["kind"] == "file" and f["value"] and Path(f["value"]).is_file() for f in approved)
        return outcome or SimpleNamespace(status="submitted", detail="", receipt={"url": "x/thanks", "text": "Thank you for applying"},
                                          clicked=True)

    monkeypatch.setattr(runs, "_engines", lambda: (SimpleNamespace(run=run), SimpleNamespace(send=send),
                                                    lambda answers: None))
    return seen


def _ready_draft(ws, monkeypatch, h):
    job = _job(ws)
    d = ws.client.post("/api/apply/drafts", headers=h, json={"jobId": job.id}).json()
    _stub_engines(monkeypatch)
    runs.prepare(ws.db, d["id"])
    return job, ws.client.get(f"/api/apply/drafts/{d['id']}", headers=h).json()


def _approve(ws, h, d, why="I like the team's work on billing."):
    d = ws.client.put(f"/api/apply/drafts/{d['id']}/fields", headers=h,
                      json={"revision": d["revision"], "values": [{"index": 3, "value": why}]}).json()
    r = ws.client.post(f"/api/apply/drafts/{d['id']}/approve", headers=h, json={"revision": d["revision"]})
    assert r.status_code == 200, r.text
    return r.json()


# ── creating and reading ─────────────────────────────────────────────────────────────────────────────

def test_drafts_need_sign_in(ws):
    assert ws.client.get("/api/apply/drafts").status_code == 401
    assert ws.client.post("/api/apply/drafts", json={"jobId": 1}).status_code == 401


def test_create_is_refused_until_switched_on_consented_and_supported(ws, monkeypatch):
    h, _ = _user(ws, consent=False)
    job = _job(ws)
    monkeypatch.setattr(settings, "apply_browser_enabled", False)
    assert ws.client.post("/api/apply/drafts", headers=h, json={"jobId": job.id}).json()["error"]["code"] == "APPLY_UNAVAILABLE"
    monkeypatch.setattr(settings, "apply_browser_enabled", True)
    assert ws.client.post("/api/apply/drafts", headers=h, json={"jobId": job.id}).json()["error"]["code"] == "CONSENT_REQUIRED"
    other = _job(ws, "https://example.com/careers/1")
    assert ws.client.post("/api/apply/drafts", headers=h, json={"jobId": other.id}).json()["error"]["code"] == "UNSUPPORTED_PORTAL"
    workday = _job(ws, "https://acme.wd5.myworkdayjobs.com/External/job/Pune/Data-Engineer_R1")   # read-only until Phase 2b
    assert ws.client.post("/api/apply/drafts", headers=h, json={"jobId": workday.id}).json()["error"]["code"] == "UNSUPPORTED_PORTAL"
    assert ws.client.post("/api/apply/drafts", headers=h, json={"jobId": 999}).status_code == 404
    assert ws.queued == []


def test_create_queues_a_free_read_and_reuses_the_open_draft(ws):
    h, user = _user(ws)
    job = _job(ws)
    first = ws.client.post("/api/apply/drafts", headers=h, json={"jobId": job.id}).json()
    assert first["status"] == "reading" and first["portal"] == "greenhouse"
    assert ws.queued == [("src.tasks.prepare_apply_draft", [first["id"]])]
    again = ws.client.post("/api/apply/drafts", headers=h, json={"jobId": job.id}).json()
    assert again["id"] == first["id"] and len(ws.queued) == 1
    ws.db.refresh(user)
    assert user.credits_balance == 50


def test_prepare_stores_the_form_for_review_with_a_real_resume(ws, monkeypatch):
    h, _ = _user(ws)
    job = _job(ws)
    d = ws.client.post("/api/apply/drafts", headers=h, json={"jobId": job.id}).json()
    seen = _stub_engines(monkeypatch)
    assert runs.prepare(ws.db, d["id"]) == "review"
    assert seen["resume_exists"] and seen["cand"].email == "candidate@example.com"
    assert seen["cand"].current_company == "Example Corp"
    got = ws.client.get(f"/api/apply/drafts/{d['id']}", headers=h).json()
    assert got["status"] == "review" and got["company"] == "Northwind Labs"
    assert got["missing"] == ["Why do you want to work at Northwind Labs?"]
    resume = got["fields"][1]
    assert resume["value"] == "resume" and resume["editable"] is False      # no worker temp path is stored
    assert got["fields"][2]["guessed"] and got["fields"][2]["matched"] == "Authorized to work in India?"
    assert runs.prepare(ws.db, d["id"]) == "skipped"                         # read once


def test_unreadable_form_fails_the_draft(ws, monkeypatch):
    h, _ = _user(ws)
    d = ws.client.post("/api/apply/drafts", headers=h, json={"jobId": _job(ws).id}).json()
    _stub_engines(monkeypatch, report=_report(ok=False))
    assert runs.prepare(ws.db, d["id"]) == "failed"
    assert "no form fields" in ws.client.get(f"/api/apply/drafts/{d['id']}", headers=h).json()["error"]


# ── review and approval ──────────────────────────────────────────────────────────────────────────────

def test_edits_are_checked_and_void_approval(ws, monkeypatch):
    h, user = _user(ws)
    _, d = _ready_draft(ws, monkeypatch, h)
    url = f"/api/apply/drafts/{d['id']}"
    assert ws.client.post(f"{url}/approve", headers=h, json={"revision": d["revision"]}).json()["error"]["code"] == "ANSWERS_MISSING"
    bad = [{"index": 2, "value": "Maybe"}, {"index": 1, "value": "/etc/passwd"}, {"index": 99, "value": "x"}]
    for value in bad:
        assert ws.client.put(f"{url}/fields", headers=h, json={"revision": d["revision"], "values": [value]}).status_code == 422
    assert ws.client.put(f"{url}/fields", headers=h,
                         json={"revision": d["revision"] - 1, "values": [{"index": 3, "value": "x"}]}).json()["error"]["code"] == "STALE"

    approved = _approve(ws, h, d)
    assert approved["status"] == "approved" and approved["approvedRevision"] == approved["revision"]
    saved = {a.question_text: (a.answer_text, a.approved) for a in ws.db.query(ApplyAnswer).filter_by(user_id=user.id)}
    assert saved["Why do you want to work at Northwind Labs?"] == ("I like the team's work on billing.", True)
    assert saved["Are you legally authorized to work in India?"] == ("Yes", True)    # the confirmed guess
    assert "First Name" not in saved                                                  # profile values stay in the profile

    edited = ws.client.put(f"{url}/fields", headers=h,
                           json={"revision": approved["revision"], "values": [{"index": 4, "value": "+91 90000 00000"}]}).json()
    assert edited["status"] == "review" and edited["approvedRevision"] is None
    r = ws.client.post(f"{url}/submit", headers=h, json={"revision": edited["revision"], "confirm": True})
    assert r.json()["error"]["code"] == "NOT_APPROVED"


def test_drafts_are_private(ws, monkeypatch):
    h, _ = _user(ws)
    bob, _ = _user(ws, "bob")
    _, d = _ready_draft(ws, monkeypatch, h)
    url = f"/api/apply/drafts/{d['id']}"
    assert ws.client.get(url, headers=bob).status_code == 404
    assert ws.client.put(f"{url}/fields", headers=bob, json={"revision": d["revision"], "values": [{"index": 3, "value": "x"}]}).status_code == 404
    assert ws.client.post(f"{url}/approve", headers=bob, json={"revision": d["revision"]}).status_code == 404
    assert ws.client.post(f"{url}/submit", headers=bob, json={"revision": d["revision"], "confirm": True}).status_code == 404
    assert ws.client.delete(url, headers=bob).status_code == 404
    assert ws.client.get("/api/apply/drafts", headers=bob).json()["items"] == []


# ── sending ──────────────────────────────────────────────────────────────────────────────────────────

def test_send_needs_confirmation_and_charges_once(ws, monkeypatch):
    h, user = _user(ws)
    job, d = _ready_draft(ws, monkeypatch, h)
    d = _approve(ws, h, d)
    url = f"/api/apply/drafts/{d['id']}/submit"
    assert ws.client.post(url, headers=h, json={"revision": d["revision"], "confirm": False}).status_code == 422
    assert ws.client.post(url, headers=h, json={"revision": d["revision"]}).status_code == 422
    sent = ws.client.post(url, headers=h, json={"revision": d["revision"], "confirm": True}).json()
    assert sent["status"] == "submitting" and sent["creditsCharged"] == 10
    assert ws.client.post(url, headers=h, json={"revision": d["revision"], "confirm": True}).status_code == 409
    assert ws.client.delete(f"/api/apply/drafts/{d['id']}", headers=h).status_code == 409
    ws.db.refresh(user)
    assert user.credits_balance == 40
    assert ws.queued[-1] == ("src.tasks.submit_apply_draft", [d["id"]])

    seen = _stub_engines(monkeypatch)
    assert runs.submit(ws.db, d["id"]) == "submitted"
    assert callable(seen["provider"])
    assert seen["sig"] == "sig-1" and seen["resume_exists"]
    assert [f["value"] for f in seen["sent"]][3] == "I like the team's work on billing."
    assert runs.submit(ws.db, d["id"]) == "skipped"                 # a redelivered task never sends again
    done = ws.client.get(f"/api/apply/drafts/{d['id']}", headers=h).json()
    assert done["status"] == "submitted" and done["receipt"]["text"] == "Thank you for applying"
    assert ws.db.query(UserJob).filter_by(user_id=user.id, job_id=job.id).one().applied_at is not None
    card = ws.db.query(Application).filter_by(user_id=user.id, job_id=job.id).one()
    assert card.source == "auto_apply" and card.kanban_stage == "applied"
    ws.db.refresh(user)
    assert user.credits_balance == 40
    assert ws.client.post("/api/apply/drafts", headers=h, json={"jobId": job.id}).json()["error"]["code"] == "ALREADY_APPLIED"


def test_send_without_credits_changes_nothing(ws, monkeypatch):
    h, _ = _user(ws, credits=5)
    _, d = _ready_draft(ws, monkeypatch, h)
    d = _approve(ws, h, d)
    r = ws.client.post(f"/api/apply/drafts/{d['id']}/submit", headers=h, json={"revision": d["revision"], "confirm": True})
    assert r.status_code == 402
    assert ws.client.get(f"/api/apply/drafts/{d['id']}", headers=h).json()["status"] == "approved"


def test_expired_approval_must_be_given_again(ws, monkeypatch):
    h, _ = _user(ws)
    _, d = _ready_draft(ws, monkeypatch, h)
    d = _approve(ws, h, d)
    row = ws.db.get(ApplyDraft, d["id"])
    row.expires_at = datetime.utcnow() - timedelta(minutes=1)
    ws.db.commit()
    r = ws.client.post(f"/api/apply/drafts/{d['id']}/submit", headers=h, json={"revision": d["revision"], "confirm": True})
    assert r.json()["error"]["code"] == "APPROVAL_EXPIRED"
    assert ws.client.get(f"/api/apply/drafts/{d['id']}", headers=h).json()["status"] == "review"


@pytest.mark.parametrize(("status", "clicked", "final", "requeued"), [
    ("unverified", True, "unverified", False),
    ("failed", False, "failed", False),
    ("failed", True, "unverified", False),          # pressed, then broke: it may have arrived
    ("changed", False, "reading", True),            # read the new form, review again
])
def test_results_other_than_submitted_restore_credits(ws, monkeypatch, status, clicked, final, requeued):
    h, user = _user(ws)
    _, d = _ready_draft(ws, monkeypatch, h)
    d = _approve(ws, h, d)
    ws.client.post(f"/api/apply/drafts/{d['id']}/submit", headers=h, json={"revision": d["revision"], "confirm": True})
    _stub_engines(monkeypatch, outcome=SimpleNamespace(status=status, detail="why", receipt={}, clicked=clicked))
    assert runs.submit(ws.db, d["id"]) == final
    ws.db.refresh(user)
    assert user.credits_balance == 50
    assert (ws.queued[-1] == ("src.tasks.prepare_apply_draft", [d["id"]])) is requeued
    assert ws.db.query(Application).filter_by(user_id=user.id).count() == 0
    assert runs.submit(ws.db, d["id"]) == "skipped"


def test_a_send_that_never_reports_back_is_not_retried(ws, monkeypatch):
    h, user = _user(ws)
    _, d = _ready_draft(ws, monkeypatch, h)
    d = _approve(ws, h, d)
    ws.client.post(f"/api/apply/drafts/{d['id']}/submit", headers=h, json={"revision": d["revision"], "confirm": True})
    row = ws.db.get(ApplyDraft, d["id"])
    row.status, row.updated_at = "sending", datetime.utcnow() - timedelta(minutes=30)
    ws.db.commit()
    assert ws.client.get(f"/api/apply/drafts/{d['id']}", headers=h).json()["status"] == "unverified"
    ws.db.refresh(user)
    assert user.credits_balance == 50
    assert runs.submit(ws.db, d["id"]) == "skipped"


def test_candidate_uses_only_the_users_own_data(ws):
    _, user = _user(ws)
    user.email = "abc123@auth.user"
    ws.db.add(ApplyAnswer(user_id=user.id, question_text="Q?", normalized_question="q", answer_text="A", approved=False))
    ws.db.commit()
    data = json.loads(ws.db.query(ResumeProfile).filter_by(user_id=user.id).one().data)
    data["basics"]["email"] = ""
    ws.db.query(ResumeProfile).filter_by(user_id=user.id).update({"data": json.dumps(data)})
    ws.db.commit()
    c = candidate_mod.build(ws.db, user)
    assert c.email == "" and c.answers == {} and c.first_name == "Asha" and c.location == "Bengaluru, India"


def test_resume_pdf_is_a_pdf_and_escapes_markup(tmp_path):
    path = candidate_mod.resume_pdf(RESUME, str(tmp_path))
    assert Path(path).read_bytes().startswith(b"%PDF") and Path(path).name == "Asha_Rao_Resume.pdf"
    assert candidate_mod.resume_pdf({"basics": {"name": "x"}}, str(tmp_path)) == ""


# ── the real send, in a browser, against a local fictional form ──────────────────────────────────────

@pytest.fixture(scope="module")
def site():
    posts: list[bytes] = []
    state = {"page": "greenhouse.html", "reply": b"<h1>Thank you for applying to Northwind Labs!</h1>"}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            body = (FIXTURES / state["page"]).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            posts.append(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(state["reply"])

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/greenhouse.html", posts, state
    server.shutdown()


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    pw = sync_api.sync_playwright().start()
    exe = os.environ.get("JG_CHROMIUM") or ("/opt/pw-browsers/chromium" if Path("/opt/pw-browsers/chromium").exists() else None)
    try:
        b = pw.chromium.launch(executable_path=exe)
    except Exception as exc:                          # noqa: BLE001
        pw.stop()
        pytest.skip(f"Chromium not available: {exc}")
    yield b
    b.close()
    pw.stop()


def _approved_fields(url, browser, tmp_path):
    from dataclasses import asdict

    from src.jobify.apply.forms.dry_run import run
    from src.jobify.apply.forms.mapping import Candidate

    cv = Path(candidate_mod.resume_pdf(RESUME, str(tmp_path)))
    cand = Candidate.from_dict({"name": "Asha Rao", "email": "candidate@example.com", "location": "Bengaluru",
                                "resume_path": str(cv), "sponsorship": False,
                                "answers": {"Are you legally authorized to work in India?": "Yes"}})
    rep = run(url, cand, browser=browser)
    assert rep.ok, rep.error
    fields = [asdict(f) for f in rep.fields]
    for f in fields:
        if f["label"].startswith("Why do you want"):
            f["value"] = "Your billing work."
    return rep.signature, fields


def test_send_submits_the_approved_values_once_and_reads_the_receipt(site, browser, tmp_path):
    from src.jobify.apply.forms.submit import send

    url, posts, state = site
    sig, fields = _approved_fields(url, browser, tmp_path)
    posts.clear()
    out = send(url, fields, sig, browser=browser, receipt_wait_ms=5000)
    assert out.status == "submitted", out.detail
    assert out.clicked and "Thank you for applying" in out.receipt["text"]
    assert len(posts) == 1
    body = posts[0]
    assert b"Asha" in body and b"candidate@example.com" in body and b"Your billing work." in body
    assert b"%PDF" in body                                         # the resume file went with it


def test_send_without_a_receipt_is_unverified(site, browser, tmp_path):
    from src.jobify.apply.forms.submit import send

    url, posts, state = site
    sig, fields = _approved_fields(url, browser, tmp_path)
    posts.clear()
    state["reply"] = b"<p>ok</p>"
    try:
        out = send(url, fields, sig, browser=browser, receipt_wait_ms=2000)
    finally:
        state["reply"] = b"<h1>Thank you for applying to Northwind Labs!</h1>"
    assert out.status == "unverified" and out.clicked and len(posts) == 1


def test_a_changed_form_or_missing_answer_sends_nothing(site, browser, tmp_path):
    from src.jobify.apply.forms.submit import send

    url, posts, _ = site
    sig, fields = _approved_fields(url, browser, tmp_path)
    posts.clear()
    assert send(url, fields, "another-signature", browser=browser).status == "changed"
    assert send(url, fields[:-1], sig, browser=browser).status == "changed"
    blank = [{**f, "value": None} if f["label"].startswith("Why do you want") else f for f in fields]
    out = send(url, blank, sig, browser=browser)
    assert out.status == "failed" and not out.clicked
    assert posts == []


def test_queued_send_stops_after_consent_revocation(ws, monkeypatch):
    h, user = _user(ws)
    _, d = _ready_draft(ws, monkeypatch, h)
    d = _approve(ws, h, d)
    route = f"/api/apply/drafts/{d['id']}/submit"
    assert ws.client.post(route, headers=h, json={"revision": d["revision"], "confirm": True}).status_code == 200
    ws.client.put("/api/apply/consents/auto_apply", headers=h, json={"granted": False, "version": "1"})
    seen = _stub_engines(monkeypatch)
    assert runs.submit(ws.db, d["id"]) == "failed"
    assert "sent" not in seen
    ws.db.refresh(user)
    assert user.credits_balance == 50


def test_unverified_attempt_blocks_tracking_url_variant(ws, monkeypatch):
    h, _ = _user(ws)
    _, d = _ready_draft(ws, monkeypatch, h)
    d = _approve(ws, h, d)
    ws.client.post(f"/api/apply/drafts/{d['id']}/submit", headers=h,
                   json={"revision": d["revision"], "confirm": True})
    _stub_engines(monkeypatch, outcome=SimpleNamespace(status="unverified", detail="", receipt={}, clicked=True))
    assert runs.submit(ws.db, d["id"]) == "unverified"
    dup = ws.client.post("/api/apply/drafts", headers=h, json={"url": "https://boards.greenhouse.io/northwind?gh_jid=1&utm_source=other"})
    assert dup.json()["id"] == d["id"]
    assert dup.json()["status"] == "unverified"


def test_saved_attachment_is_private_and_matches_the_upload(ws, monkeypatch):
    import hashlib

    h, user = _user(ws)
    other, _ = _user(ws, name="other")
    _, d = _ready_draft(ws, monkeypatch, h)
    link = f"/api/apply/drafts/{d['id']}/attachment"
    assert ws.client.get(link, headers=other).status_code == 404
    pdf = ws.client.get(link, headers=h).content
    assert hashlib.sha256(pdf).hexdigest() == d["resumeSha256"]
    row = ws.db.query(ResumeProfile).filter_by(user_id=user.id).one()
    row.data = "{}"
    ws.db.commit()
    d = _approve(ws, h, d)
    ws.client.post(f"/api/apply/drafts/{d['id']}/submit", headers=h,
                   json={"revision": d["revision"], "confirm": True})
    _, sender, _ = runs._engines()
    send = sender.send

    def check_attachment(url, approved, signature, *, authorize, application_code=None):
        assert next(Path(f["value"]).read_bytes() for f in approved if f["kind"] == "file") == pdf
        return send(url, approved, signature, authorize=authorize)

    monkeypatch.setattr(sender, "send", check_attachment)
    # The fixture returns a new stub namespace each time; bind the checked one for this run.
    monkeypatch.setattr(runs, "_engines", lambda: (None, sender, None))
    assert runs.submit(ws.db, d["id"]) == "submitted"


def test_blocklist_is_checked_again_after_queueing(ws, monkeypatch):
    h, _ = _user(ws)
    _, d = _ready_draft(ws, monkeypatch, h)
    d = _approve(ws, h, d)
    assert ws.client.post(f"/api/apply/drafts/{d['id']}/submit", headers=h,
                          json={"revision": d["revision"], "confirm": True}).status_code == 200
    assert ws.client.put("/api/apply/settings", headers=h, json={"blocklist": ["Northwind Labs"]}).status_code == 200
    assert runs.submit(ws.db, d["id"]) == "failed"
    assert "blocklist" in ws.client.get(f"/api/apply/drafts/{d['id']}", headers=h).json()["error"]


@pytest.mark.parametrize("url", [GH_URL, "https://jobs.ashbyhq.com/northwind/abc", "https://jobs.lever.co/northwind/123"])
def test_apply_request_continues_once_and_emails_the_result(ws, monkeypatch, url):
    from src.jobify.apply import notify

    h, user = _user(ws)
    job = _job(ws, url)
    report = _report()
    report.fields = report.fields[:2]
    seen = _stub_engines(monkeypatch, report)
    mail = []
    monkeypatch.setattr(notify, "_send", lambda recipient, subject, body, d: mail.append((recipient.id, subject)))
    request = {"jobId": job.id, "apply": True}
    draft = ws.client.post("/api/apply/drafts", headers=h, json=request).json()
    assert draft["requestedAt"]
    assert ws.client.post("/api/apply/drafts", headers=h, json=request).json()["id"] == draft["id"]
    assert runs.prepare(ws.db, draft["id"]) == "submitting"
    assert seen["inspect_only"]
    assert runs.prepare(ws.db, draft["id"]) == "skipped"
    assert runs.submit(ws.db, draft["id"]) == "submitted"
    assert runs.submit(ws.db, draft["id"]) == "skipped"
    assert len(ws.queued) == 2
    assert len(mail) == 1 and mail[0][0] == user.id
    ws.db.refresh(user)
    assert user.credits_balance == 40


def test_requested_application_emails_missing_questions_and_resumes_after_answers(ws, monkeypatch):
    from src.jobify.apply import notify

    h, user = _user(ws)
    job = _job(ws)
    _stub_engines(monkeypatch)
    mail = []
    monkeypatch.setattr(notify, "_send", lambda recipient, subject, body, d: mail.append((recipient.id, body)))
    d = ws.client.post("/api/apply/drafts", headers=h, json={"url": job.url, "apply": True}).json()
    assert runs.prepare(ws.db, d["id"]) == "awaiting_answers"
    path = f"/api/apply/drafts/{d['id']}"
    draft = ws.client.get(path, headers=h).json()
    assert draft["missing"] == [draft["fields"][i]["label"] for i in (2, 3)]
    assert len(mail) == 1 and all(label in mail[0][1] for label in draft["missing"])
    assert len(ws.queued) == 1 and user.credits_balance == 50
    for i, answer in [(2, "Yes"), (3, "I like the role.")]:
        payload = {"revision": draft["revision"], "values": [{"index": i, "value": answer}]}
        response = ws.client.put(path + "/fields", headers=h, json=payload)
        assert response.status_code == 200, response.text
        draft = response.json()
        assert draft["status"] == ("awaiting_answers" if i == 2 else "submitting")
        assert ws.db.query(ApplyAnswer).filter_by(user_id=user.id, answer_text=answer, approved=True).one()
    assert ws.client.put(path + "/fields", headers=h, json=payload).status_code == 409
    assert len(ws.queued) == 2
    assert runs.submit(ws.db, d["id"]) == "submitted"


def test_existing_preview_requires_apply_click_before_automatic_send(ws, monkeypatch):
    h, _ = _user(ws)
    job, preview = _ready_draft(ws, monkeypatch, h)
    assert preview["status"] == "review" and not preview["requestedAt"]
    report = _report()
    report.fields = report.fields[:2]
    _stub_engines(monkeypatch, report)
    d = ws.client.post("/api/apply/drafts", headers=h, json={"jobId": job.id, "apply": True}).json()
    assert d["id"] == preview["id"] and d["requestedAt"]
    assert runs.prepare(ws.db, d["id"]) == "submitting"
    assert sum(name == "src.tasks.submit_apply_draft" for name, _ in ws.queued) == 1


def test_waiting_application_can_attach_profile_resume_and_respects_revocation(ws, monkeypatch):
    from src.jobify.apply import notify

    h, user = _user(ws)
    job = _job(ws)
    report = _report()
    field = report.fields[1]
    field.value, field.status = None, "ask"
    report.fields = [field]
    _stub_engines(monkeypatch, report)
    monkeypatch.setattr(notify, "_send", lambda *_: True)
    d = ws.client.post("/api/apply/drafts", headers=h, json={"jobId": job.id, "apply": True}).json()
    assert runs.prepare(ws.db, d["id"]) == "awaiting_answers"
    path = f"/api/apply/drafts/{d['id']}"
    d = ws.client.get(path, headers=h).json()
    h2, _ = _user(ws, name="other")
    payload = {"revision": d["revision"], "values": [{"index": 0, "value": "resume"}]}
    assert ws.client.put(path + "/fields", headers=h2, json=payload).status_code == 404
    assert ws.client.put("/api/apply/consents/auto_apply", headers=h, json={"granted": False, "version": "1"}).status_code == 200
    result = ws.client.put(path + "/fields", headers=h, json=payload).json()
    assert result["status"] == "failed" and result["resumeSha256"]
    ws.db.refresh(user)
    assert user.credits_balance == 50 and len(ws.queued) == 1


def test_employer_application_row_tracks_only_the_signed_in_students_job(ws, monkeypatch):
    from src.jobify.apply import notify
    from src.jobify.apply.forms import employer
    from src.jobify.apply.forms.submit import Outcome

    headers, _ = _user(ws)
    other, _ = _user(ws, name="other")
    job = _job(ws, "https://jobs.example.org/openings?position=42")
    response = ws.client.post("/api/apply/drafts", headers=headers, json={"jobId": job.id, "apply": True})
    assert response.status_code == 200, response.text
    draft = response.json()
    assert draft["portal"] == "employer" and draft["status"] == "reading"
    path = f"/api/apply/posting-status?jobId={job.id}"
    assert ws.client.get(path).status_code == 401
    assert ws.client.get(path, headers=other).json() == {"items": []}
    report = _report()
    report.fields = report.fields[:2]
    monkeypatch.setattr(employer, "preview", lambda url, candidate: report)
    monkeypatch.setattr(notify, "_send", lambda *_: True)
    sent = []

    def send(url, answers, fingerprint, authorize, application_code=None):
        authorize()
        sent.append((url, fingerprint))
        return Outcome("submitted", receipt={"text": "Application received"}, clicked=True)

    monkeypatch.setattr(employer, "send", send)
    assert runs.prepare(ws.db, draft["id"]) == "submitting"
    assert runs.submit(ws.db, draft["id"]) == "submitted"
    assert runs.submit(ws.db, draft["id"]) == "skipped"
    assert sent == [(job.url, report.signature)]
    checked = ws.client.post("/api/apply/links/check", headers=headers, json={"url": job.url}).json()
    assert checked["draftId"] == draft["id"] and checked["canTryEmployerForm"]
    [row] = ws.client.get(path, headers=headers).json()["items"]
    assert set(row) == {"id", "jobId", "status", "updatedAt", "noticePending"}
    assert row["id"] == draft["id"] and row["status"] == "submitted"


@pytest.mark.parametrize(("phase", "expected"), [("reading", "failed"), ("submitting", "failed"), ("sending", "unverified")])
def test_jobs_row_recovers_stale_work_and_refunds_once(ws, monkeypatch, phase, expected):
    from src.jobify.apply import drafts

    headers, user = _user(ws)
    job = _job(ws)
    started = ws.client.post("/api/apply/drafts", headers=headers, json={"jobId": job.id, "apply": True}).json()
    d = ws.db.get(ApplyDraft, started["id"])
    if phase != "reading":
        report = _report()
        report.fields = report.fields[:2]
        _stub_engines(monkeypatch, report)
        assert runs.prepare(ws.db, d.id) == "submitting"
    d.status, d.updated_at = phase, datetime.utcnow() - timedelta(minutes=11)
    ws.db.commit()

    path = f"/api/apply/posting-status?jobId={job.id}"
    for _ in range(2):
        assert ws.client.get(path, headers=headers).json()["items"][0]["status"] == expected
    drafts.finish(ws.db, d, "submitted", receipt={"text": "Application received"})
    assert d.status == expected and d.credits_charged == 0 and user.credits_balance == 50
    assert ws.db.query(Application).count() == 0


def test_jazzhr_reads_identified_form_and_rejects_unsafe_destinations(browser):
    from src.jobify.apply.forms import portals
    from src.jobify.apply.forms.reader import READ_SCRIPT, parse

    page = browser.new_page()
    try:
        page.route("**/*", lambda route: route.fulfill(status=200, content_type="text/html", body="""<html>
            <form method="post" action="/apply/abc">
            <label for="resumator-firstname-value">First name*</label><input id="resumator-firstname-value">
            <label for="resumator-email-value">Email Address*</label><input type="email" id="resumator-email-value">
            <button type="submit">Submit Application</button></form></html>"""))
        page.goto("https://northwind.applytojob.com/apply/abc")
        assert not portals.form_problem(page, "jazzhr")
        fields = parse(page.evaluate(READ_SCRIPT, portals.FORM_ROOT["jazzhr"]))
        assert [(field.label, field.required) for field in fields] == [("First name", True), ("Email Address", True)]
        page.evaluate("document.forms[0].action = 'https://other.example.org/collect'")
        assert portals.form_problem(page, "jazzhr")
        page.evaluate("document.forms[0].action = '/apply/abc'; document.forms[0].className = 'captcha'")
        assert portals.form_problem(page, "jazzhr") == portals.VERIFY
    finally:
        page.close()


def test_lever_ignores_upload_messages_and_hidden_submit(browser):
    from src.jobify.apply.forms import dry_run, submit
    from src.jobify.apply.forms.mapping import Candidate, choose

    page = browser.new_page()
    try:
        page.set_content("""
        <form class="application-form">
          <label><span class="application-label">Resume/CV ✱</span>
            <input type=file name=resume><span>ATTACH RESUME/CV</span><span>Analyzing resume...</span></label>
          <label><div class="application-label">Current location ✱</div><input name=location>
            <span>No location found. Try entering a different location</span></label>
          <button type=submit hidden></button><button type=button>SUBMIT APPLICATION</button>
        </form>""")
        fields = dry_run.parse(page.evaluate(dry_run.READ_SCRIPT, "form"))
        assert [(f.label, f.required) for f in fields] == [("Resume/CV", True), ("Current location", True)]
        assert choose(fields[0], Candidate(resume_path="Resume.pdf")).source == "profile:resume"
        button = submit._submit_button(page, "form")
        assert button.inner_text() == "SUBMIT APPLICATION"
        button.click(trial=True, timeout=1000)
        page.locator("button:visible").evaluate("b => b.remove()")
        assert submit._submit_button(page, "form") is None
    finally:
        page.close()


def test_ashby_waits_for_hydrated_form(browser):
    from src.jobify.apply.forms import dry_run

    page = browser.new_page()
    try:
        page.set_content("""<body><script>
          setTimeout(() => document.body.innerHTML = '<input type=email>', 100)
        </script></body>""")
        dry_run.wait_for_application(page, "ashby", 3000)
        assert page.locator("input[type=email]").is_visible()
    finally:
        page.close()


def test_ashby_yesno_retains_negative_answer_and_never_hits_submit(browser):
    from src.jobify.apply.forms import dry_run, submit

    page = browser.new_page()
    try:
        page.set_content("""
          <form onsubmit="window.sent=true;return false">
            <button type=submit>Upload file</button>
            <div class="ashby-application-form-field-entry">
              <label class="ashby-application-form-question-title _required">Can you relocate?</label>
              <div class="ashby-application-form-input-yesno">
                <button data-option=yes aria-pressed=false>Yes</button>
                <button data-option=no aria-pressed=false
                  onclick="event.preventDefault();this.setAttribute('aria-pressed','true')">No</button>
                <input type=checkbox hidden>
              </div>
            </div>
            <button type=submit>Submit application</button>
          </form>""")
        fields = dry_run.parse(page.evaluate(dry_run.READ_SCRIPT, "body"))
        assert len(fields) == 1 and fields[0].required
        assert fields[0].label == "Can you relocate?" and fields[0].options == ["Yes", "No"]
        assert submit._submit_button(page, "body").inner_text() == "Submit application"
        page.evaluate(dry_run.LOCK_SCRIPT)
        assert dry_run._fill_one(page, fields[0], "No") == "No"
        assert not page.evaluate("Boolean(window.sent)")
    finally:
        page.close()


def test_generic_attach_does_not_confuse_cover_letter_with_resume(browser):
    from src.jobify.apply.forms import dry_run
    from src.jobify.apply.forms.mapping import Candidate, choose

    page = browser.new_page()
    try:
        page.set_content("""
            <label for=resume>Attach</label><input id=resume type=file>
            <label for=cover_letter>Attach</label><input id=cover_letter type=file>
            <label for=other>Attach</label><input id=other type=file>""")
        fields = dry_run.parse(page.evaluate(dry_run.READ_SCRIPT, "body"))
        c = Candidate(resume_path="Resume.pdf")
        assert [choose(f, c).value for f in fields] == ["Resume.pdf", None, None]
    finally:
        page.close()


def test_greenhouse_attachment_must_be_in_resume_wrapper(browser):
    from src.jobify.apply.forms.dry_run import _read_attachment

    page = browser.new_page()
    try:
        page.set_content('<div class="file-upload" aria-labelledby="upload-label-cover_letter">Resume.pdf</div>')
        assert not _read_attachment(page, "f0", "Resume.pdf")
        page.set_content('<div class="file-upload" aria-labelledby="upload-label-resume"><span>Resume.pdf</span></div>')
        assert _read_attachment(page, "f0", "Resume.pdf") == "Resume.pdf"
    finally:
        page.close()


def test_file_staging_allows_only_one_upload_before_click(tmp_path):
    from src.jobify.apply.forms.upload import ResumeUpload

    class Request:
        method = "POST"
        frame = SimpleNamespace(url=GH_URL)
        headers = {"content-type": "multipart/form-data"}
        url = "https://grnhse-prod-jben-us-west-2.s3.us-west-2.amazonaws.com/"

    gate = ResumeUpload(GH_URL)
    req = Request()
    assert not gate.allow(req)
    gate.begin(tmp_path / "Resume.pdf")
    for destination in [GH_URL, "https://example.com/", Request.url + "applications"]:
        wrong = Request()
        wrong.url = destination
        assert not gate.allow(wrong)
    assert gate.allow(req) and not gate.allow(Request())
    gate.completed(SimpleNamespace(request=req, ok=True))
    assert gate.finish(SimpleNamespace(wait_for_timeout=lambda _: None)) and gate.path is None


@pytest.mark.parametrize("posting", [GH_URL, "https://jobs.lever.co/example/abc", "https://jobs.ashbyhq.com/example/abc"])
def test_staging_requires_a_completed_transfer(tmp_path, posting):
    from src.jobify.apply.forms.upload import ResumeUpload

    gate = ResumeUpload(posting)
    gate.begin(tmp_path / "Resume.pdf")
    assert not gate.finish(SimpleNamespace(wait_for_timeout=lambda _: None))
    assert gate.path is None


def test_ashby_upload_cannot_authorize_application_mutation(tmp_path):
    from src.jobify.apply.forms.upload import ResumeUpload

    posting = "https://jobs.ashbyhq.com/example/abc"
    doc = tmp_path / "Resume.pdf"
    doc.write_bytes(b"example")

    class Request:
        method = "POST"
        frame = SimpleNamespace(url=posting)
        url = "https://jobs.ashbyhq.com/api/non-user-graphql"
        headers = {"content-type": "application/json"}
        post_data_json = {"operationName": "Apply", "variables": {
            "filename": doc.name, "contentLength": doc.stat().st_size, "contentType": "application/pdf",
        }}

    req = Request()
    gate = ResumeUpload(posting)
    gate.begin(doc)
    assert not gate.allow(req)
    req.post_data_json["operationName"] = "ApiCreateFileUploadHandle"
    assert gate.allow(req)
    gate.completed(SimpleNamespace(request=req, ok=True))
    assert not gate.finish(SimpleNamespace(wait_for_timeout=lambda _: None))


def test_ashby_multipart_upload_requires_authorized_handle(tmp_path):
    from src.jobify.apply.forms.upload import ResumeUpload

    posting = "https://jobs.ashbyhq.com/example/abc"
    doc = tmp_path / "Resume.pdf"
    doc.write_bytes(b"example")
    gate = ResumeUpload(posting)
    gate.begin(doc)

    class Request:
        method = "POST"
        frame = SimpleNamespace(url=posting)
        url = "https://ashbyhq-infra-prd-main-app-uploaded-files-us-east-1.s3.us-east-1.amazonaws.com/"
        headers = {"content-type": "multipart/form-data; boundary=example"}

    transfer = Request()
    assert not gate.allow(transfer)
    handle = Request()
    handle.url = "https://jobs.ashbyhq.com/api/non-user-graphql"
    handle.headers = {"content-type": "application/json"}
    handle.post_data_json = {"operationName": "ApiCreateFileUploadHandle", "variables": {
        "filename": doc.name, "contentLength": doc.stat().st_size, "contentType": "application/pdf",
    }}
    assert gate.allow(handle)
    gate.completed(SimpleNamespace(request=handle, ok=True))
    wrong = Request()
    wrong.url = Request.url.replace("us-east-1", "us-west-2")
    assert not gate.allow(wrong)
    wrong.url = Request.url + "applications"
    assert not gate.allow(wrong)
    assert gate.allow(transfer)
    assert not gate.allow(Request())
    gate.completed(SimpleNamespace(request=transfer, ok=True))
    assert gate.finish(SimpleNamespace(wait_for_timeout=lambda _: None))


def test_phone_country_required_and_dial_code_readback(browser):
    from src.jobify.apply.forms import dry_run
    from src.jobify.apply.forms.mapping import Candidate

    page = browser.new_page()
    try:
        page.set_content("""
            <form>
            <label for=country>Country</label>
            <div class=select__control><input id=country role=combobox>
              <span id=code></span></div>
            <div role=option>British Indian Ocean Territory +246</div>
            <div role=option onclick="document.querySelector('#code').innerText='+91'">India +91</div>
            <label for=telephone>Phone</label><input id=telephone type=tel>
            <div class=file-upload aria-required=true>
              <label for=resume>Attach</label><input type=file id=resume>
            </div></form>""")
        fields = dry_run.parse(page.evaluate(dry_run.READ_SCRIPT, "form"))
        results = dry_run._fill_all(page, fields, Candidate(phone="5550100"), None, inspect_only=True)
        assert results[0].required and results[0].status == "ask"
        assert fields[2].label == "Resume" and fields[2].required
        assert dry_run._fill_one(page, fields[0], "India") == "India"
        assert page.locator("#code").inner_text() == "+91"
    finally:
        page.close()


def test_receipt_preserves_form_errors_after_long_job_description(browser):
    from src.jobify.apply.forms import submit

    page = browser.new_page()
    try:
        page.set_content("<h1>Software developer</h1>" + ("Details " * 500) + "<p>Resume.pdf failed to upload</p>")
        proof = submit.capture_proof(page)
        assert len(proof["text"]) <= submit.PROOF_TEXT_CHARS
        assert "Software developer" in proof["text"]
        assert "upload error" in submit._uncertain_reason(page, proof)
        assert submit._receipt(page, page.url) is None
    finally:
        page.close()


def test_text_recheck_restores_a_cleared_name_and_stops_on_conflict(browser):
    from src.jobify.apply.forms import dry_run, submit

    page = browser.new_page()
    try:
        page.set_content('<form><label>First Name<input name=given required></label></form>')
        fields = dry_run.parse(page.evaluate(dry_run.READ_SCRIPT, "form"))
        values = [{"value": "Sample"}]
        assert submit._check_text_values(page, fields, values) == ""
        assert page.locator("input").input_value() == "Sample"
        page.locator("input").fill("Different")
        assert "changed" in submit._check_text_values(page, fields, values)
        assert page.locator("input").input_value() == "Different"
        page.locator("input").evaluate("el => { el.value=''; el.oninput=()=>el.value=''; }")
        assert "changed" in submit._check_text_values(page, fields, values)
    finally:
        page.close()


def test_greenhouse_handoff_is_private_bound_to_the_attempt_and_single_use(ws, monkeypatch):
    from unittest.mock import MagicMock

    from src.jobify.apply import application_code

    h, owner = _user(ws)
    other, _ = _user(ws, "other")
    d = ApplyDraft(user_id=owner.id, job_id=_job(ws).id, url=GH_URL, portal="greenhouse",
                   fields="[]", status="sending", attempted_at=datetime.utcnow())
    ws.db.add(d)
    ws.db.commit()
    path = f"/api/apply/drafts/{d.id}"
    endpoint = path + "/application-code"
    cache = {}
    bus = MagicMock()
    bus.__enter__.return_value = bus
    channel = bus.pubsub.return_value.__enter__.return_value
    monkeypatch.setattr(application_code, "_client", lambda: bus)
    bus.mget.side_effect = lambda keys: [cache.get(key) for key in keys]

    def put(key, value, ex, nx):
        assert nx and ex == 120 and not cache
        cache[key] = value
        return True

    def deliver(script, count, key, nonce, value):
        assert count == 1 and script == application_code._DELIVER
        if cache.get(key) != nonce:
            return 0
        channel.subscribe.assert_called_once_with(f"{key}:{nonce}")
        del cache[key]
        return 1

    def message(timeout):
        if not cache:
            return {"type": "subscribe"}
        challenge = ws.client.get(path, headers=h).json()["applicationChallenge"]
        status = ws.client.get(f"/api/apply/posting-status?jobId={d.job_id}", headers=h).json()["items"][0]
        assert status["needsCode"] and challenge not in str(status)
        payload = {"challenge": challenge, "code": "Ab123456"}
        assert ws.client.post(endpoint, headers=other, json=payload).status_code == 404
        assert ws.client.post(endpoint, headers=h, json={**payload, "code": "short"}).status_code == 422
        assert ws.client.post(endpoint, headers=h, json={**payload, "challenge": "0" * 32}).status_code == 409
        assert ws.client.post(endpoint, headers=h, json=payload).status_code == 204
        assert ws.client.post(endpoint, headers=h, json=payload).status_code == 409
        assert not ws.client.get(path, headers=h).json()["applicationChallenge"]
        return {"type": "message", "data": payload["code"]}

    bus.set.side_effect = put
    bus.eval.side_effect = deliver
    channel.get_message.side_effect = message
    assert application_code.provider(d)(GH_URL, "candidate@example.com") == "Ab123456"
    assert not cache and d.fields == "[]"
    d.status = "unverified"
    assert application_code.provider(d) is None


@pytest.mark.parametrize("denied_at", [1, 2])
def test_greenhouse_rechecks_permission_after_wait_and_before_confirmation(monkeypatch, denied_at):
    from unittest.mock import Mock

    from fastapi import HTTPException

    from src.jobify.apply.forms import submit

    page = Mock()
    button = page.get_by_role.return_value
    button.count.return_value = 1
    monkeypatch.setattr(submit, "_pending_code", lambda *_: True)
    enter = Mock(return_value=True)
    monkeypatch.setattr(submit, "_enter_application_code", enter)
    provider = Mock(return_value="Ab123456")
    authorize = Mock(side_effect=[None] * (denied_at - 1) + [HTTPException(409)])
    with pytest.raises(HTTPException):
        submit._confirm_application(page, GH_URL, GH_URL, "", "candidate@example.com", provider, 1000, authorize)
    provider.assert_called_once()
    assert enter.call_count == denied_at - 1
    button.click.assert_not_called()


@pytest.mark.parametrize("count", [7, 8, 9])
def test_greenhouse_code_only_for_one_matching_application(browser, count):
    from src.jobify.apply.forms import submit

    page = browser.new_page()
    supplied = []
    try:
        html = ("A verification code was sent to candidate@example.com. "
                "To submit your application, enter the 8-character code. "
                '<label for="first">Security code</label><input id="first" maxlength="1">'
                + '<input maxlength="1">' * (count - 1)
                + '<button onclick="document.body.innerText=\'Thank you for applying.\'">Submit application</button>')
        page.route("**/*", lambda route: route.fulfill(content_type="text/html", body=html))
        page.goto(GH_URL)

        def provide(url, email):
            supplied.append((url, email))
            return "Ab123456"

        recipient = "candidate@example.com"
        for url, email in [(GH_URL + "7", recipient), (GH_URL, "candidate@example.co")]:
            assert not submit._confirm_application(page, url, GH_URL, "", email, provide, 1000, lambda: None)
        assert not supplied
        receipt = submit._confirm_application(page, GH_URL, GH_URL, "", recipient, provide, 1000, lambda: None)
        assert supplied == [(GH_URL, recipient)]
        if count == 8:
            assert receipt == {"url": GH_URL, "text": "Thank you for applying."}
        else:
            assert not receipt and page.locator("#first").input_value() == ""
    finally:
        page.close()


def test_greenhouse_code_refuses_login_and_interactive_challenges(browser):
    from src.jobify.apply.forms import submit

    page = browser.new_page()
    try:
        page.route("**/*", lambda route: route.fulfill(content_type="text/html", body=""))
        page.goto(GH_URL)
        text = ("A verification code was sent to candidate@example.com. "
                "To submit your application, enter the 8-character code. Security code")
        for unsafe in ('<input type="password">', '<iframe src="/captcha"></iframe>'):
            page.set_content(text + unsafe)
            assert not submit._pending_code(page, GH_URL, "candidate@example.com")
    finally:
        page.close()

def test_email_step_skips_remaining_receipt_delay(browser):
    from src.jobify.apply.forms import submit

    page = browser.new_page()
    try:
        page.route("**/*", lambda route: route.fulfill(content_type="text/html", body=(
            "A verification code was sent to candidate@example.com. "
            "To submit your application, enter the 8-character code. Security code"
            '<input maxlength="1">'
        )))
        page.goto(GH_URL)
        delays = []
        page.wait_for_timeout = delays.append
        assert submit._await_receipt(page, GH_URL, 20000, stop_for_code=True) is None
        assert delays == [250]
        delays.clear()
        assert submit._await_receipt(page, GH_URL, 1550) is None
        assert sum(delays) == 1550
    finally:
        page.close()
