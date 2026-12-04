"""Employer-portal logins (Workday) that Jingalala creates for the candidate, and their email check.

- One login per employer tenant (``site_key``), made only with the ``portal_accounts`` consent.
- The login email is the candidate's Jingalala inbox address (``name.xxxx@<INBOX_DOMAIN>``), so the
  portal's verification email arrives where the worker can read it, and later status emails reach the
  candidate's in-app inbox. Their personal address is never given to the portal account.
- The password is random (Workday's rules: upper, lower, digit, symbol), Fernet-encrypted with
  ``TOKEN_ENCRYPTION_KEY``, and decrypted only by the worker or for the candidate's own reveal.
- ``verification_link`` opens only an https link on the same Workday host that the account was made on,
  from mail that reached this candidate's inbox after the account was created.
"""

from __future__ import annotations

import re
import secrets
import string
from datetime import datetime
from html import unescape
from urllib.parse import urlparse

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException
from sqlalchemy.orm import Session

from src.api.contract import iso_utc, scoped
from src.core.config import settings
from src.core.models import MailboxAccount, User
from src.core.models.apply import PortalAccount
from src.core.models.mail import InboundRecruiterMessage
from src.jobify.mail import inbox

LINK = re.compile(r"https://[^\s\"'<>]+", re.I)
VERIFY_WORDS = re.compile(r"verif|activat|confirm|validate", re.I)
SYMBOLS = "!@#$%^&*"


def site_key(url: str) -> str:
    """The tenant a Workday login belongs to: the host, plus the tenant path on myworkdaysite.com."""
    p = urlparse(url or "")
    host = (p.hostname or "").lower()
    if host.endswith(".myworkdaysite.com"):
        parts = [x for x in p.path.split("/") if x]
        if len(parts) >= 2 and parts[0] == "recruiting":
            return f"{host}/recruiting/{parts[1].lower()}"
    return host


def new_password(length: int = 20) -> str:
    pools = (string.ascii_uppercase, string.ascii_lowercase, string.digits, SYMBOLS)
    chars = [secrets.choice(p) for p in pools]
    chars += [secrets.choice("".join(pools)) for _ in range(length - len(chars))]
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def _cipher() -> Fernet:
    try:
        return Fernet((settings.token_encryption_key or "").encode())
    except ValueError as exc:
        raise HTTPException(503, {"code": "VAULT_UNAVAILABLE", "message": "Portal logins can't be stored right now."}) from exc


def password_of(account: PortalAccount) -> str:
    try:
        return _cipher().decrypt(account.password_encrypted.encode()).decode()
    except InvalidToken as exc:
        raise HTTPException(503, {"code": "VAULT_UNAVAILABLE", "message": "This portal login can't be read."}) from exc


def get_or_create(db: Session, user: User, portal: str, url: str) -> PortalAccount:
    """The candidate's login for this employer, made (status ``new``) when there is none yet."""
    site = site_key(url)
    row = scoped(db.query(PortalAccount), PortalAccount, user).filter_by(portal=portal, site=site).one_or_none()
    if row is not None:
        return row
    mb = inbox.get_or_create_inbox(db, user)
    if mb is None:
        raise HTTPException(503, {"code": "INBOX_UNAVAILABLE", "message": "Your Jingalala inbox isn't set up, so a portal login can't be made."})
    row = PortalAccount(user_id=user.id, portal=portal, site=site, login_email=mb.email_address,
                        password_encrypted=_cipher().encrypt(new_password().encode()).decode(), status="new")
    db.add(row)
    db.commit()
    return row


def mark(db: Session, account: PortalAccount, status: str) -> None:
    now = datetime.utcnow()
    if status == "verified" and account.status != "verified":
        account.verified_at = now
    if status in ("created", "verified") and account.status != "verified":
        account.status = status
    account.last_used_at = now
    db.commit()


def verification_link(db: Session, account: PortalAccount, since: datetime) -> str | None:
    """The newest verification link for ``account`` in its owner's inbox, received after ``since``."""
    host = account.site.split("/", 1)[0]
    rows = (db.query(InboundRecruiterMessage.body_text)
            .join(MailboxAccount, InboundRecruiterMessage.mailbox_id == MailboxAccount.id)
            .filter(MailboxAccount.user_id == account.user_id, MailboxAccount.provider == inbox.PROVIDER,
                    InboundRecruiterMessage.received_at >= since)
            .order_by(InboundRecruiterMessage.received_at.desc()).limit(20).all())
    for (body,) in rows:
        for raw in LINK.findall(unescape(body or "")):
            link = raw.rstrip(").,;")
            p = urlparse(link)
            if p.scheme == "https" and (p.hostname or "").lower() == host and VERIFY_WORDS.search(p.path + "?" + p.query):
                return link
    return None


def list_for(db: Session, user: User) -> list[dict]:
    rows = scoped(db.query(PortalAccount), PortalAccount, user).order_by(PortalAccount.id.desc()).all()
    return [{"id": r.id, "portal": r.portal, "site": r.site, "email": r.login_email, "status": r.status,
             "createdAt": iso_utc(r.created_at), "lastUsedAt": iso_utc(r.last_used_at)} for r in rows]


def reveal(db: Session, user: User, account_id: int) -> dict:
    row = scoped(db.query(PortalAccount), PortalAccount, user).filter(PortalAccount.id == account_id).one_or_none()
    if row is None:
        raise HTTPException(404, {"code": "NOT_FOUND", "message": "Login not found"})
    return {"id": row.id, "site": row.site, "email": row.login_email, "password": password_of(row)}


def forget_all(db: Session, user: User) -> None:
    """Revoking the portal_accounts consent removes every stored login (the portal accounts themselves stay)."""
    scoped(db.query(PortalAccount), PortalAccount, user).delete(synchronize_session=False)
