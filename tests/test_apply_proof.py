"""Auto-apply proof: the final page kept after submit, and the employer's confirmation email in the inbox.

The browser test sends the fictional Greenhouse-shaped form (tests/test_apply_drafts.py) and checks a JPEG
and the page text come back. The service tests cover storing and serving the screenshot to its owner only,
and the inbox: a confirmation email turns an unverified send into a sent one (nothing charged again), and
spoofed, vague, stale or ambiguous emails change nothing.
"""

import json
import time
from datetime import datetime, timedelta
from types import SimpleNamespace

from src.core.models import Application, User
from src.core.models.apply import ApplyDraft, ApplyProof
from src.jobify.apply import drafts, proof
from src.jobify.mail import inbox
from tests.test_apply_drafts import _approved_fields, _job, _user, browser, site, ws  # noqa: F401  (fixtures)
from tests.test_apply_workday_submit import WD_URL, vault  # noqa: F401  (fixture)

JPEG = b"\xff\xd8\xff\xe0" + b"x" * 100


def test_send_keeps_the_final_page(site, browser, tmp_path):  # noqa: F811
    from src.jobify.apply.forms.submit import send

    url, posts, _ = site
    sig, fields = _approved_fields(url, browser, tmp_path)
    out = send(url, fields, sig, browser=browser, receipt_wait_ms=3000)
    assert out.status == "submitted"
    assert out.proof["image"].startswith(b"\xff\xd8") and len(out.proof["image"]) < 400_000
    assert "Thank you for applying" in out.proof["text"]


def test_no_proof_before_the_click(site, browser, tmp_path):  # noqa: F811
    from src.jobify.apply.forms.submit import send

    url, _, _ = site
    sig, fields = _approved_fields(url, browser, tmp_path)
    assert send(url, fields, "other", browser=browser).proof == {}


def _sent_draft(ws, user, job, status="unverified", age=timedelta(0)):  # noqa: F811
    now = datetime.utcnow() - age
    d = ApplyDraft(user_id=user.id, job_id=job.id, url=job.url, portal="workday", status=status, fields="[]",
                   revision=1, receipt=json.dumps({}), created_at=now, updated_at=now,
                   submitted_at=now if status == "submitted" else None)
    ws.db.add(d)
    ws.db.commit()
    return d


def test_final_page_is_stored_and_served_to_its_owner_only(ws):  # noqa: F811
    h, alice = _user(ws)
    hb, _ = _user(ws, "bob")
    d = ApplyDraft(user_id=alice.id, job_id=_job(ws).id, url="https://x", portal="greenhouse", status="sending",
                   fields="[]", credits_charged=10)
    ws.db.add(d)
    ws.db.commit()
    drafts.finish(ws.db, d, "submitted", receipt={"text": "Thank you"}, final_page={"image": JPEG, "text": "Thank you"})
    assert ws.db.query(ApplyProof).one().page_text == "Thank you"
    assert ws.client.get(f"/api/apply/drafts/{d.id}", headers=h).json()["hasProof"] is True
    r = ws.client.get(f"/api/apply/drafts/{d.id}/proof", headers=h)
    assert r.status_code == 200 and r.content == JPEG and r.headers["content-type"] == "image/jpeg"
    assert r.headers["cache-control"] == "no-store"
    assert ws.client.get(f"/api/apply/drafts/{d.id}/proof", headers=hb).status_code == 404
    assert ws.client.get(f"/api/apply/drafts/{d.id}/proof").status_code == 401


def test_text_receipt_does_not_offer_a_missing_screenshot(ws):
    h, alice = _user(ws)
    d = _sent_draft(ws, alice, _job(ws), "submitted")
    for image in (None, b""):
        proof.store(ws.db, d, {"text": "Application received", "image": image})
        ws.db.commit()
        assert ws.db.query(ApplyProof).one().page_text == "Application received"
        assert ws.client.get(f"/api/apply/drafts/{d.id}", headers=h).json()["hasProof"] is False


def test_a_failed_send_keeps_no_proof(ws):  # noqa: F811
    _, alice = _user(ws)
    d = ApplyDraft(user_id=alice.id, url="https://x", portal="greenhouse", status="sending", fields="[]")
    ws.db.add(d)
    ws.db.commit()
    drafts.finish(ws.db, d, "failed", "nothing sent", final_page={"image": JPEG, "text": "x"})
    assert ws.db.query(ApplyProof).count() == 0


def test_confirmation_email_in_the_inbox_marks_the_send_as_sent(ws, vault):  # noqa: F811
    h, user = _user(ws)
    job = _job(ws, WD_URL)
    d = _sent_draft(ws, user, job)
    address = ws.client.get("/api/inbox", headers=h).json()["address"]
    raw = (f"From: Northwind Labs <noreply@myworkday.com>\r\nTo: {address}\r\nSubject: Thank you for applying\r\n"
           f"Authentication-Results: mx.example; dmarc=pass\r\nMessage-ID: <{time.time_ns()}@myworkday.com>\r\n"
           "Content-Type: text/plain; charset=utf-8\r\n\r\nWe have received your application for Backend Engineer (R1).\r\n").encode()
    before = ws.db.get(User, user.id).credits_balance
    assert inbox.receive(ws.db, raw, address)["stored"]
    ws.db.refresh(d)
    assert d.status == "submitted" and d.error is None
    assert json.loads(d.receipt)["email"]["subject"] == "Thank you for applying"
    assert ws.db.query(Application).filter_by(user_id=user.id, job_id=job.id, source="auto_apply").count() == 1
    assert ws.db.get(User, user.id).credits_balance == before                 # never charged after the fact
    ui = ws.client.get(f"/api/apply/drafts/{d.id}", headers=h).json()
    assert ui["status"] == "submitted" and ui["receipt"]["email"]["from"] == "noreply@myworkday.com"


def _row(**kw):
    base = {"sender_verified": None, "direction": "in", "subject": "Thank you for applying",
            "body_text": "Northwind Labs received your application.", "snippet": "", "sender_name": "Northwind Labs",
            "sender_email": "noreply@myworkday.com", "received_at": datetime.utcnow()}
    return SimpleNamespace(**{**base, **kw})


def test_unclear_or_untrusted_emails_change_nothing(ws):  # noqa: F811
    _, user = _user(ws)
    _, bob = _user(ws, "bob")
    job = _job(ws, WD_URL)
    d = _sent_draft(ws, user, job)
    assert proof.confirm_from_email(ws.db, user.id, _row(sender_verified=False)) is None          # spoofed
    assert proof.confirm_from_email(ws.db, user.id, _row(subject="Your interview", body_text="Northwind Labs")) is None
    assert proof.confirm_from_email(ws.db, user.id, _row(sender_name="Acme", body_text="Acme received your application.")) is None
    assert proof.confirm_from_email(ws.db, bob.id, _row()) is None                               # not bob's draft
    other = _job(ws, WD_URL.replace("northwind", "acme"))
    other.company = "Northwind Labs Ventures"
    ws.db.commit()
    _sent_draft(ws, user, other)
    assert proof.confirm_from_email(ws.db, user.id, _row(body_text="Northwind Labs Ventures received your application.")) is None  # two employers match
    ws.db.refresh(d)
    assert d.status == "unverified"


def test_old_sends_are_not_confirmed(ws):  # noqa: F811
    _, user = _user(ws)
    d = _sent_draft(ws, user, _job(ws, WD_URL), age=timedelta(days=30))
    assert proof.confirm_from_email(ws.db, user.id, _row()) is None
    ws.db.refresh(d)
    assert d.status == "unverified"


def test_a_sent_application_gets_the_email_as_extra_proof(ws):  # noqa: F811
    _, user = _user(ws)
    d = _sent_draft(ws, user, _job(ws, WD_URL), status="submitted")
    assert proof.confirm_from_email(ws.db, user.id, _row(sender_verified=True, body_text="Northwind Labs received your application for R1")).id == d.id
    ws.db.refresh(d)
    assert d.status == "submitted" and json.loads(d.receipt)["email"]["from"] == "noreply@myworkday.com"


def test_only_new_and_complete_review_confirmation_counts():
    from src.jobify.apply.forms.submit import confirmation_line

    message = ("Thank you for you interest in joining our team. "
               "We will review your application as soon as possible and get back to you with an update.")
    assert confirmation_line(message, "Submit application") == message
    assert confirmation_line(message.replace("you interest", "your interest"), "")
    assert not confirmation_line(message.split(". ")[0], "")
    assert not confirmation_line(message.split(". ")[1], "")
    assert not confirmation_line(message, message)
    assert not confirmation_line(message + " Please complete your application first.", "")
