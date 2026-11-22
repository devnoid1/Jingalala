"""
jobify_gmail_router.py — Phase 3 of the Jobify MVP: real Gmail connection (read-only).

Contract (jobify/docs/INTEGRATION.md): GET /gmail, POST /gmail/connect (returns an OAuth
URL; never fakes success), POST /gmail/sync, DELETE /gmail. State shape:
{ status, email, lastSync, nextScan }. Logic lives in src/jobify/mail/gmail_sync.py.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.api.deps import CURRENT_USER, DB_SESSION
from src.config import settings
from src.core.analytics import capture
from src.jobify.mail import gmail_send as gsend
from src.jobify.mail import gmail_sync as gs
from src.models import User

router = APIRouter(prefix="/api/gmail", tags=["Jobify"])


def _raise(exc: gs.GmailError):
    raise HTTPException(exc.status, {"code": exc.code, "message": exc.message})


def _back_to_app(**params: str) -> RedirectResponse:
    base = settings.frontend_url.rstrip("/")
    return RedirectResponse(f"{base}/app/applications?{urlencode(params)}", status_code=302)


@router.get("")
def get_connection(user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    # `available`: whether this server can offer Gmail at all (OAuth client configured).
    return {**gs.connection_state(gs.mailbox_for(db, user)), "available": gs.read_sync_available()}


@router.post("/connect")
def connect(user: User = CURRENT_USER) -> dict[str, str]:
    try:
        return {"url": gs.auth_url(user)}
    except gs.GmailError as exc:
        _raise(exc)


@router.get("/callback", include_in_schema=False)
def callback(db: Session = DB_SESSION, code: str | None = None, state: str | None = None, error: str | None = Query(default=None)) -> RedirectResponse:
    """Public (Google redirects here without our bearer token); trust comes from the signed state."""
    if error:
        return _back_to_app(gmail="error", reason="ACCESS_DENIED" if error == "access_denied" else "GOOGLE_ERROR")
    if not code or not state:
        return _back_to_app(gmail="error", reason="INVALID_CALLBACK")
    try:
        if gs.state_purpose(state) == gsend.PURPOSE:  # one public callback serves both connect flows
            gsend.complete_connect(db, code, state, gsend.get_client())
            return _back_to_app(gmailSend="connected")
        gs.complete_connect(db, code, state, gs.get_client())
    except gs.GmailError as exc:
        return _back_to_app(gmail="error", reason=exc.code)
    return _back_to_app(gmail="connected")


@router.post("/sync")
def sync(user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    mb = gs.mailbox_for(db, user)
    if mb is None or not mb.oauth_refresh_token_enc:
        _raise(gs.GmailError("GMAIL_NOT_CONNECTED", "Connect Gmail first", 409))
    stale = mb.updated_at is None or mb.updated_at < datetime.utcnow() - timedelta(minutes=10)
    if mb.sync_status == "syncing" and not stale:  # a crashed sync must not block retries forever
        _raise(gs.GmailError("SYNC_IN_PROGRESS", "A sync is already running", 409))
    try:
        result = gs.sync_mailbox(db, mb, gs.get_client())
    except gs.GmailError as exc:
        _raise(exc)
    capture("gmail_mailbox_synced")
    return {**gs.connection_state(mb), "result": result}


@router.delete("")
def disconnect(user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    return gs.connection_state(gs.disconnect(db, user, gs.get_client()))


# --- send from the user's own Gmail (gmail.send only; see services/gmail_send.py) -----------

class SendBody(BaseModel):
    to: str = Field(max_length=254)
    subject: str = Field(max_length=300)
    body: str = Field(max_length=gsend.MAX_BODY)
    applicationId: int | None = None
    expectedSender: str | None = Field(default=None, max_length=254)
    confirm: bool = False  # must be true: only an explicit user click sends


@router.get("/send")
def get_send_connection(user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    return gsend.connection_state(gsend.send_account_for(db, user))


@router.post("/send/connect")
def connect_send(user: User = CURRENT_USER) -> dict[str, str]:
    try:
        return {"url": gsend.auth_url(user)}
    except gs.GmailError as exc:
        _raise(exc)


@router.delete("/send/connection")
def disconnect_send(user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    return gsend.connection_state(gsend.disconnect(db, user, gsend.get_client()))


@router.post("/send", status_code=201)
def send_email(payload: SendBody, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    try:
        result = gsend.send_outreach(db, user, to=payload.to, subject=payload.subject, body=payload.body,
                                     application_id=payload.applicationId, confirm=payload.confirm,
                                     expected_sender=payload.expectedSender,
                                     client=gsend.get_client())
    except gs.GmailError as exc:
        _raise(exc)
    capture("outreach_email_sent", {"has_linked_application": payload.applicationId is not None})
    return result
