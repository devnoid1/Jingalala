"""Send from the user's own Gmail (gmail.send only): OAuth, Reply-To routing, guards, tagged inbound."""

import base64
import time
from datetime import datetime
from email import message_from_bytes
from urllib.parse import parse_qs, urlparse

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.config import settings
from src.database import get_db
from src.jobify.mail import gmail_send as gsend
from src.jobify.mail import gmail_sync as gs
from src.jobify.mail import inbox as ib
from src.models import Application, Base, GmailSendAccount, InboundRecruiterMessage, OutreachSend, User

DOMAIN = "mail.jobify.test"
SECRET = "test-inbound-secret"


class FakeGoogle:
    def __init__(self):
        self.scope = f"openid email {gsend.SEND_SCOPE}"
        self.email = "qa.user@gmail.com"
        self.sent = []
        self.refresh_error = None
        self.revoked = []

    def exchange_code(self, code):
        return {"access_token": "at", "refresh_token": "rt-secret", "scope": self.scope}

    def userinfo(self, at):
        return {"email": self.email}

    def refresh(self, rt):
        if self.refresh_error:
            raise self.refresh_error
        assert rt == "rt-secret"
        return "at"

    def send_message(self, at, raw_b64):
        self.sent.append(message_from_bytes(base64.urlsafe_b64decode(raw_b64)))
        return {"id": "gm1", "threadId": "th1"}

    def revoke(self, token):
        self.revoked.append(token)


@pytest.fixture
def google(monkeypatch):
    fake = FakeGoogle()
    monkeypatch.setattr(gsend, "get_client", lambda: fake)
    monkeypatch.setattr(settings, "google_oauth_client_id", "cid.apps.googleusercontent.com")
    monkeypatch.setattr(settings, "google_oauth_client_secret", "csecret")
    monkeypatch.setattr(settings, "token_encryption_key", Fernet.generate_key().decode())
    monkeypatch.setattr(settings, "frontend_url", "http://localhost:3000")
    monkeypatch.setattr(settings, "inbox_domain", DOMAIN)
    monkeypatch.setattr(settings, "inbound_webhook_secret", SECRET)
    monkeypatch.setattr(settings, "inbox_smtp_host", None)
    monkeypatch.setattr(settings, "gmail_send_daily_limit", 3)
    return fake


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
    c = TestClient(app)
    c.follow_redirects = False
    yield c
    app.dependency_overrides.pop(get_db, None)


def _auth(supabase_auth, who="a"):
    return supabase_auth.headers(f"user_{who}", f"{who}@example.com")


def _connect(client, supabase_auth, who="a"):
    url = client.post("/api/gmail/send/connect", headers=_auth(supabase_auth, who)).json()["url"]
    q = parse_qs(urlparse(url).query)
    assert q["scope"][0] == f"openid email {gsend.SEND_SCOPE}" and q["include_granted_scopes"] == ["false"]
    return client.get("/api/gmail/callback", params={"code": "c", "state": q["state"][0]})


def _card(db, clerk_id, company="Acme"):
    user = db.query(User).filter(User.auth_user_id == clerk_id).one()
    app = Application(user_id=user.id, company=company, position="Engineer", kanban_stage="applied",
                      applied_at=datetime(2026, 10, 1), created_at=datetime(2026, 10, 1), updated_at=datetime(2026, 10, 1))
    db.add(app)
    db.commit()
    return app


def _send(client, supabase_auth, who="a", **over):
    body = {"to": "founder@startup.io", "subject": "Hello", "body": "Hi, I'd love to chat.", "confirm": True, **over}
    return client.post("/api/gmail/send", json=body, headers=_auth(supabase_auth, who))


def test_connect_is_send_only_and_token_encrypted(client, supabase_auth, db_session, google):
    res = _connect(client, supabase_auth)
    assert res.status_code == 302 and "gmailSend=connected" in res.headers["location"]
    st = client.get("/api/gmail/send", headers=_auth(supabase_auth)).json()
    assert st["status"] == "connected" and st["email"] == "qa.user@gmail.com"
    acct = db_session.query(GmailSendAccount).one()
    assert "rt-secret" not in acct.oauth_refresh_token_enc and gs.decrypt_token(acct.oauth_refresh_token_enc) == "rt-secret"
    assert "rt-secret" not in str(st)


def test_read_flow_state_cannot_complete_send_flow(client, supabase_auth, db_session, google):
    client.get("/api/me", headers=_auth(supabase_auth))
    user = db_session.query(User).one()
    state = gs.make_state(user)  # a Gmail *read* connect state
    with pytest.raises(gs.GmailError):
        gsend.complete_connect(db_session, "c", state, google)


def test_wrong_scope_is_rejected(client, supabase_auth, db_session, google):
    google.scope = "openid email"
    res = _connect(client, supabase_auth)
    assert "reason=GMAIL_SCOPE_DENIED" in res.headers["location"] and db_session.query(GmailSendAccount).count() == 0


def test_send_sets_reply_to_jobify_first_then_gmail_and_is_plain_text(client, supabase_auth, db_session, google):
    _connect(client, supabase_auth)
    app = _card(db_session, "user_a")
    res = _send(client, supabase_auth, applicationId=app.id, expectedSender="QA.User@gmail.com")
    assert res.status_code == 201
    msg = google.sent[0]
    inbox = ib.get_or_create_inbox(db_session, db_session.query(User).one()).email_address
    local, domain = inbox.split("@")
    assert msg["Reply-To"] == f"{local}+a{app.id}@{domain}, qa.user@gmail.com"
    assert "qa.user@gmail.com" in msg["From"] and msg["To"] == "founder@startup.io"
    assert msg.get_content_type() == "text/plain" and not msg.is_multipart()
    assert db_session.query(OutreachSend).one().application_id == app.id
    out = db_session.query(InboundRecruiterMessage).filter_by(direction="out").one()
    assert out.application_id == app.id and out.message_id == msg["Message-ID"]


def test_send_rejects_a_sender_changed_after_review(client, supabase_auth, db_session, google):
    _connect(client, supabase_auth)
    reviewed = client.get("/api/gmail/send", headers=_auth(supabase_auth)).json()["email"]
    google.email = "other.account@gmail.com"
    _connect(client, supabase_auth)

    res = _send(client, supabase_auth, expectedSender=reviewed)

    assert res.status_code == 409 and res.json()["error"]["code"] == "GMAIL_SENDER_CHANGED"
    assert not google.sent and db_session.query(OutreachSend).count() == 0


def test_confirm_is_required(client, supabase_auth, db_session, google):
    _connect(client, supabase_auth)
    res = _send(client, supabase_auth, confirm=False)
    assert res.status_code == 400 and res.json()["error"]["code"] == "CONFIRM_REQUIRED" and not google.sent


def test_not_connected_and_validation(client, supabase_auth, db_session, google):
    assert _send(client, supabase_auth).json()["error"]["code"] == "GMAIL_SEND_NOT_CONNECTED"
    _connect(client, supabase_auth)
    for bad in ({"to": "not-an-email"}, {"to": "a@b.co\nBcc: x@y.z"}, {"subject": "hi\r\nBcc: x@y.z"},
                {"body": "   "}, {"to": "qa.user@gmail.com"}, {"to": f"x@{DOMAIN}"}):
        res = _send(client, supabase_auth, **bad)
        assert res.status_code == 422, bad
    assert not google.sent


def test_cannot_send_against_someone_elses_application(client, supabase_auth, db_session, google):
    _connect(client, supabase_auth, "a")
    client.get("/api/me", headers=_auth(supabase_auth, "b"))
    theirs = _card(db_session, "user_b")
    res = _send(client, supabase_auth, "a", applicationId=theirs.id)
    assert res.status_code == 404 and not google.sent


def test_daily_cap(client, supabase_auth, db_session, google):
    _connect(client, supabase_auth)
    assert all(_send(client, supabase_auth).status_code == 201 for _ in range(3))
    res = _send(client, supabase_auth)
    assert res.status_code == 429 and res.json()["error"]["code"] == "SEND_LIMIT_REACHED" and len(google.sent) == 3


def test_revoked_access_marks_reconnect_and_sends_nothing(client, supabase_auth, db_session, google):
    _connect(client, supabase_auth)
    google.refresh_error = gs.GmailError("GMAIL_REAUTH_REQUIRED", "revoked", 409)
    assert _send(client, supabase_auth).status_code == 409
    assert client.get("/api/gmail/send", headers=_auth(supabase_auth)).json()["status"] == "needs_reconnect"
    assert db_session.query(OutreachSend).count() == 0


def test_disconnect_revokes_and_clears_token(client, supabase_auth, db_session, google):
    _connect(client, supabase_auth)
    res = client.delete("/api/gmail/send/connection", headers=_auth(supabase_auth))
    assert res.json()["status"] == "disconnected" and google.revoked == ["rt-secret"]
    assert db_session.query(GmailSendAccount).one().oauth_refresh_token_enc is None
    assert _send(client, supabase_auth).status_code == 409


def test_users_cannot_see_each_others_send_state(client, supabase_auth, db_session, google):
    _connect(client, supabase_auth, "a")
    client.get("/api/me", headers=_auth(supabase_auth, "b"))
    assert client.get("/api/gmail/send", headers=_auth(supabase_auth, "b")).json()["status"] == "not_connected"


# --- reply routing: the tagged address ---------------------------------------------------------

def _deliver(client, raw, to):
    ts = str(int(time.time()))
    return client.post("/api/inbound/email", content=raw, headers={
        "Content-Type": "message/rfc822", "X-Jobify-Timestamp": ts,
        "X-Jobify-Signature": ib.sign(SECRET, ts, raw), "X-Jobify-Envelope-To": to})


def _raw(sender, subject, body, to):
    return (f"From: {sender}\r\nTo: {to}\r\nSubject: {subject}\r\nMessage-ID: <{time.time_ns()}@s.example>\r\n"
            f"Date: Thu, 05 Nov 2026 10:00:00 +0530\r\nContent-Type: text/plain\r\n\r\n{body}\r\n").encode()


def test_reply_to_tagged_address_lands_on_that_card_even_from_unrelated_sender(client, supabase_auth, db_session, google):
    client.get("/api/me", headers=_auth(supabase_auth))
    inbox = client.get("/api/inbox", headers=_auth(supabase_auth)).json()["address"]
    app = _card(db_session, "user_a", "Initech")
    local, domain = inbox.split("@")
    to = f"{local}+a{app.id}@{domain}"
    res = _deliver(client, _raw("Pat <pat@unrelated-mail.example>", "Re: Hello", "Thanks, let's talk.", to), to)
    assert res.json()["stored"] is True
    row = db_session.query(InboundRecruiterMessage).filter_by(direction="in").one()
    assert row.application_id == app.id  # no company name or domain in common: only the tag matched it


def test_tag_naming_another_users_application_is_ignored(client, supabase_auth, db_session, google):
    client.get("/api/me", headers=_auth(supabase_auth, "a"))
    client.get("/api/me", headers=_auth(supabase_auth, "b"))
    inbox = client.get("/api/inbox", headers=_auth(supabase_auth, "a")).json()["address"]
    theirs = _card(db_session, "user_b", "Globex")
    local, domain = inbox.split("@")
    to = f"{local}+a{theirs.id}@{domain}"
    _deliver(client, _raw("Pat <pat@x.example>", "Re: Hello", "Hi", to), to)
    assert db_session.query(InboundRecruiterMessage).filter_by(direction="in").one().application_id is None


# --- the read-only sync stays off in production; sending is unaffected -----------------------------

def test_read_sync_is_off_in_production_but_send_stays_available(client, supabase_auth, db_session, google, monkeypatch):
    monkeypatch.setattr(settings, "env", "production")
    monkeypatch.setattr(settings, "gmail_read_sync_enabled", False)
    assert client.get("/api/gmail", headers=_auth(supabase_auth)).json()["available"] is False
    res = client.post("/api/gmail/connect", headers=_auth(supabase_auth))
    assert res.status_code == 503 and res.json()["error"]["code"] == "GMAIL_NOT_CONFIGURED"
    assert client.get("/api/gmail/send", headers=_auth(supabase_auth)).json()["available"] is True
    assert client.post("/api/gmail/send/connect", headers=_auth(supabase_auth)).status_code == 200
    monkeypatch.setattr(settings, "gmail_read_sync_enabled", True)
    assert client.get("/api/gmail", headers=_auth(supabase_auth)).json()["available"] is True
