"""
gmail_send.py: "Send from my Gmail". Outreach goes out through the user's own mailbox, replies come back to Jingalala.

Why this shape (see CLAUDE.md, Jingalala inbox):
  * The mail leaves from the user's real Gmail (Google signs it, the user's own reputation applies), so the
    shared Jingalala domain never sends cold email and one user's behaviour can't burn everyone's deliverability.
  * `Reply-To` lists the user's Jingalala address first (tagged `+a<application id>` so a reply always lands on the
    right card, even from an ATS no-reply address) and their own Gmail second, so a reply reaches both.
  * Scope is `gmail.send` only (sensitive, no mailbox read access). It is a separate connection from the
    read-only Gmail sync: requesting both scopes together would make the app restricted-tier.
  * Never automatic: the endpoint needs `confirm: true` from a user click, plain text only, no tracking,
    capped at GMAIL_SEND_DAILY_LIMIT per user per 24 h.
"""

from __future__ import annotations

import base64
import contextlib
import logging
import re
from datetime import datetime, timedelta
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from typing import Any
from urllib.parse import urlencode

from sqlalchemy.orm import Session

from src.api.contract import iso_utc
from src.config import settings
from src.jobify.mail import gmail_sync as gs
from src.jobify.mail import inbox as ib
from src.jobify.mail.gmail_sync import GmailError
from src.models import (
    Application,
    GmailSendAccount,
    InboundRecruiterMessage,
    MailboxAccount,
    OutreachSend,
    User,
)

log = logging.getLogger(__name__)

SEND_SCOPE = "https://www.googleapis.com/auth/gmail.send"
SCOPES = f"openid email {SEND_SCOPE}"
SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"
PURPOSE = "gmail_send"

_ADDRESS = re.compile(r"^[^@\s<>,;\"']+@[^@\s<>,;\"']+\.[^@\s<>,;\"']+$")
MAX_SUBJECT, MAX_BODY = 300, 10_000


class SendClient(gs.GoogleClient):
    """GoogleClient + the one send call (one class so tests can swap it)."""

    def send_message(self, access_token: str, raw_b64: str) -> dict[str, Any]:
        res = self.http.post(SEND_URL, headers={"Authorization": f"Bearer {access_token}"}, json={"raw": raw_b64})
        if res.status_code == 403 and "insufficientPermissions" in res.text:
            raise GmailError("GMAIL_REAUTH_REQUIRED", "Gmail send permission is missing. Connect again.", 409)
        if res.status_code == 429:
            raise GmailError("GMAIL_RATE_LIMITED", "Gmail is rate-limiting sends. Try again later.", 429)
        return self._check(res, "send")


def get_client() -> SendClient:
    return SendClient()


def send_account_for(db: Session, user: User) -> GmailSendAccount | None:
    return db.query(GmailSendAccount).filter(GmailSendAccount.user_id == user.id).first()


def connection_state(acct: GmailSendAccount | None) -> dict[str, Any]:
    connected = bool(acct and acct.oauth_refresh_token_enc and acct.status == "connected")
    status = "connected" if connected else (acct.status if acct and acct.status else "not_connected")
    return {"status": status, "email": acct.email_address if connected else None,
            "dailyLimit": settings.gmail_send_daily_limit, "available": gs.configured()}


# --- connect / disconnect ------------------------------------------------------------------

def auth_url(user: User) -> str:
    if not gs.configured():
        raise GmailError("GMAIL_NOT_CONFIGURED", "Gmail is not configured on this server", 503)
    return gs.AUTH_URL + "?" + urlencode({
        "client_id": settings.google_oauth_client_id, "redirect_uri": settings.google_oauth_redirect_uri,
        "response_type": "code", "scope": SCOPES, "access_type": "offline", "prompt": "consent",
        "include_granted_scopes": "false",  # never merge in the read-only scope
        "state": gs.make_state(user, PURPOSE),
    })


def complete_connect(db: Session, code: str, state: str, client: SendClient) -> GmailSendAccount:
    user = db.query(User).filter(User.id == gs.read_state(state, PURPOSE)).first()
    if user is None:
        raise GmailError("INVALID_STATE", "Account not found")
    tokens = client.exchange_code(code)
    if SEND_SCOPE not in (tokens.get("scope") or ""):
        raise GmailError("GMAIL_SCOPE_DENIED", "Gmail send permission was not granted")
    refresh = tokens.get("refresh_token")
    if not refresh:
        raise GmailError("GMAIL_NO_REFRESH_TOKEN", "Google did not return offline access. Try connecting again.")
    email = (client.userinfo(tokens["access_token"]).get("email") or "").lower()
    if not email:
        raise GmailError("GMAIL_API_ERROR", "Google did not return the account email", 502)
    acct = send_account_for(db, user) or GmailSendAccount(user_id=user.id)
    acct.email_address, acct.oauth_refresh_token_enc = email, gs.encrypt_token(refresh)
    acct.status, acct.last_error = "connected", None
    db.add(acct)
    db.commit()
    return acct


def disconnect(db: Session, user: User, client: SendClient) -> GmailSendAccount | None:
    acct = send_account_for(db, user)
    if acct is None:
        return None
    if acct.oauth_refresh_token_enc:
        with contextlib.suppress(Exception):  # undecryptable/rotated key: still disconnect locally
            client.revoke(gs.decrypt_token(acct.oauth_refresh_token_enc))
    acct.oauth_refresh_token_enc, acct.status, acct.last_error = None, "disconnected", None
    db.commit()
    return acct


# --- sending ---------------------------------------------------------------------------------

def _clean_header(value: str, what: str, limit: int) -> str:
    value = (value or "").strip()
    if not value or len(value) > limit or "\r" in value or "\n" in value:
        raise GmailError("INVALID_EMAIL", f"{what} is missing or invalid", 422)
    return value


def reply_to_addresses(db: Session, user: User, application_id: int | None, gmail_address: str) -> list[str]:
    """Jingalala address first (tagged with the application), the user's own Gmail second."""
    out: list[str] = []
    mb = ib.get_or_create_inbox(db, user)
    if mb is not None and mb.email_address:
        local, _, domain = mb.email_address.partition("@")
        out.append(f"{local}+a{application_id}@{domain}" if application_id else mb.email_address)
    out.append(gmail_address)
    return out


def _display_name(user: User) -> str:
    name = (user.full_name or "").strip()
    return "" if not name or re.match(r"^user_[a-z0-9]{10,}$", name, re.I) else name


def sent_last_day(db: Session, user: User, now: datetime) -> int:
    return db.query(OutreachSend).filter(OutreachSend.user_id == user.id, OutreachSend.sent_at >= now - timedelta(days=1)).count()


def send_outreach(db: Session, user: User, *, to: str, subject: str, body: str, application_id: int | None,
                  confirm: bool, client: SendClient, expected_sender: str | None = None,
                  now: datetime | None = None) -> dict[str, Any]:
    if confirm is not True:
        raise GmailError("CONFIRM_REQUIRED", "Review the email and confirm to send it", 400)
    acct = send_account_for(db, user)
    if acct is None or not acct.oauth_refresh_token_enc or acct.status != "connected":
        raise GmailError("GMAIL_SEND_NOT_CONNECTED", "Connect Gmail for sending first", 409)
    # Creating a reply inbox can commit and expire ORM state. Send with the credentials checked here.
    gmail_address = acct.email_address
    refresh_token_enc = acct.oauth_refresh_token_enc
    if expected_sender is not None and expected_sender.strip().lower() != gmail_address.lower():
        raise GmailError("GMAIL_SENDER_CHANGED", "The Gmail account changed. Review the sender before sending.", 409)
    to = _clean_header(to, "Recipient", 254).lower()
    if not _ADDRESS.match(to):
        raise GmailError("INVALID_EMAIL", "Recipient email address is invalid", 422)
    if to == gmail_address.lower() or to.endswith("@" + (settings.inbox_domain or "-").lower()):
        raise GmailError("INVALID_EMAIL", "Choose a recipient other than yourself", 422)
    subject = _clean_header(subject, "Subject", MAX_SUBJECT)
    body = (body or "").strip()
    if not body or len(body) > MAX_BODY:
        raise GmailError("INVALID_EMAIL", f"Message body must be 1 to {MAX_BODY} characters", 422)
    if application_id is not None and not db.query(Application.id).filter(
            Application.id == application_id, Application.user_id == user.id).first():
        raise GmailError("NOT_FOUND", "Application not found", 404)

    now = now or datetime.utcnow()
    if sent_last_day(db, user, now) >= settings.gmail_send_daily_limit:
        raise GmailError("SEND_LIMIT_REACHED", "Daily send limit reached. Try again tomorrow.", 429)

    replies = reply_to_addresses(db, user, application_id, gmail_address)
    message_id = make_msgid(domain=gmail_address.split("@", 1)[1])
    msg = EmailMessage()
    msg["From"] = formataddr((_display_name(user), gmail_address))
    msg["To"] = to
    msg["Subject"] = subject
    msg["Reply-To"] = ", ".join(replies)
    msg["Message-ID"] = message_id
    msg.set_content(body)  # plain text only: no tracking pixel, no link rewriting
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()

    try:
        access = client.refresh(gs.decrypt_token(refresh_token_enc))
        sent = client.send_message(access, raw)
    except GmailError as exc:
        if exc.code == "GMAIL_REAUTH_REQUIRED":
            (db.query(GmailSendAccount)
             .filter(GmailSendAccount.user_id == user.id, GmailSendAccount.oauth_refresh_token_enc == refresh_token_enc)
             .update({"status": "needs_reconnect", "last_error": exc.message}, synchronize_session=False))
            db.commit()
        raise

    row = OutreachSend(user_id=user.id, application_id=application_id, to_email=to, subject=subject[:500],
                       gmail_message_id=str(sent.get("id") or "")[:255] or None,
                       gmail_thread_id=str(sent.get("threadId") or "")[:255] or None,
                       rfc_message_id=message_id[:255], sent_at=now)
    db.add(row)
    mb = db.query(MailboxAccount).filter(MailboxAccount.user_id == user.id, MailboxAccount.provider == ib.PROVIDER).first()
    if mb is not None:  # show it in the Jingalala thread so replies join it
        db.add(InboundRecruiterMessage(
            mailbox_id=mb.id, application_id=application_id, sender_email=gmail_address,
            sender_name=_display_name(user) or None, recipient_email=to, subject=subject[:500],
            snippet=re.sub(r"\s+", " ", body)[:200], body_text=body, classified_intent="OUTBOUND", auto_advanced=False,
            message_id=message_id[:255], thread_id=row.gmail_thread_id or message_id[:255], direction="out",
            is_read=True, sender_verified=True, received_at=now, created_at=now))
    db.commit()
    return {"id": row.id, "to": to, "subject": subject, "sentAt": iso_utc(now), "replyTo": replies,
            "sentToday": sent_last_day(db, user, now), "dailyLimit": settings.gmail_send_daily_limit}
