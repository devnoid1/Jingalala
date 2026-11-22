"""Referral links: who brought whom, and what those people went on to pay.

Rules (each has a test in tests/test_referrals.py):
  * Every signed-in user can have one code; it is created the first time they ask for it and never changes.
  * A referral is recorded once per referred user (a unique row), never for yourself, and only for a NEW account: one
    created within `referral_claim_window_hours` that has not paid yet. An existing user who opens someone's link (or a
    user who pays first and claims later) changes nothing, so nobody can be "re-referred" for credit.
  * The referrer sees counts only (sign-ups, paid). Who was referred, their plan and what they paid is in the admin report.
  * Nothing is granted automatically: the owner reads the report and decides any reward.
"""

from __future__ import annotations

import re
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.config import settings
from src.core.auth.supabase_auth import is_placeholder_email
from src.models import PaymentEvent, Referral, ReferralCode, User

ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"        # no 0/o, 1/l/i: easy to read aloud and type
CODE_LENGTH = 8
CODE_RE = re.compile(r"^[a-z0-9]{4,16}$")


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def normalize(code: str | None) -> str | None:
    code = (code or "").strip().lower()
    return code if CODE_RE.fullmatch(code) else None


def link_for(code: str) -> str:
    return f"{(settings.frontend_url or '').rstrip('/')}/?ref={code}"


def get_or_create_code(db: Session, user: User) -> str:
    row = db.query(ReferralCode).filter_by(user_id=user.id).first()
    if row is not None:
        return row.code
    for _ in range(8):                                  # 31^8 codes: a clash is rare, a retry is enough
        code = "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))
        db.add(ReferralCode(user_id=user.id, code=code))
        try:
            db.commit()
            return code
        except IntegrityError:
            db.rollback()
            row = db.query(ReferralCode).filter_by(user_id=user.id).first()
            if row is not None:                         # a concurrent request created it first
                return row.code
    raise RuntimeError("could not allocate a referral code")


def _paid_users(db: Session, user_ids: Any) -> Any:
    return db.query(PaymentEvent.user_id).filter(PaymentEvent.user_id.in_(user_ids)).distinct()


def my_referral(db: Session, user: User) -> dict[str, Any]:
    """The caller's link and counts. Never names the people referred."""
    code = get_or_create_code(db, user)
    referred = db.query(Referral.referred_user_id).filter(Referral.referrer_user_id == user.id)
    signups = referred.count()
    paid = _paid_users(db, referred.scalar_subquery()).count() if signups else 0
    return {"code": code, "link": link_for(code), "signups": signups, "paid": paid}


def claim(db: Session, user: User, raw_code: str | None) -> dict[str, str]:
    """Credit the caller's account to the owner of `raw_code`. Returns {status}: recorded | already | self | not_new |
    unknown. Never raises for a bad code (the client just forgets it) and never says who owns a code."""
    code = normalize(raw_code)
    owner = db.query(ReferralCode).filter_by(code=code).first() if code else None
    if owner is None:
        return {"status": "unknown"}
    if owner.user_id == user.id:
        return {"status": "self"}
    if db.query(Referral.id).filter_by(referred_user_id=user.id).first() is not None:
        return {"status": "already"}
    window = timedelta(hours=settings.referral_claim_window_hours)
    too_old = user.created_at is None or _now() - user.created_at > window
    if too_old or db.query(PaymentEvent.id).filter_by(user_id=user.id).first() is not None:
        return {"status": "not_new"}
    db.add(Referral(referrer_user_id=owner.user_id, referred_user_id=user.id, code=owner.code))
    try:
        db.commit()
    except IntegrityError:                              # the same account claimed twice at once
        db.rollback()
        return {"status": "already"}
    return {"status": "recorded"}


def _email(u: User | None) -> str | None:
    return u.email if u is not None and not is_placeholder_email(u.email) else None     # never show a <sub>@auth.user address


def admin_report(db: Session, *, detail: bool = False) -> dict[str, Any]:
    """Per referrer: sign-ups, how many paid, payments and USD paid; with `detail`, the referred accounts too.
    Admin only (it names users). Ordered by paying referrals, then sign-ups."""
    rows = db.query(Referral).order_by(Referral.created_at).all()
    if not rows:
        return {"referrers": [], "totals": {"referrers": 0, "signups": 0, "paid": 0, "paidUsdCents": 0}}
    ids = {r.referrer_user_id for r in rows} | {r.referred_user_id for r in rows}
    users = {u.id: u for u in db.query(User).filter(User.id.in_(ids)).all()}
    pay = {uid: (n, cents or 0) for uid, n, cents in db.query(
        PaymentEvent.user_id, func.count(PaymentEvent.id), func.sum(PaymentEvent.amount_usd_cents))
        .filter(PaymentEvent.user_id.in_([r.referred_user_id for r in rows])).group_by(PaymentEvent.user_id).all()}

    by: dict[int, dict[str, Any]] = {}
    for r in rows:
        ref = users.get(r.referrer_user_id)
        entry = by.setdefault(r.referrer_user_id, {
            "userId": r.referrer_user_id, "email": _email(ref), "code": r.code,
            "signups": 0, "paid": 0, "payments": 0, "paidUsdCents": 0, "lastReferralAt": None, "referred": []})
        n, cents = pay.get(r.referred_user_id, (0, 0))
        entry["signups"] += 1
        entry["paid"] += 1 if n else 0
        entry["payments"] += n
        entry["paidUsdCents"] += cents
        entry["lastReferralAt"] = r.created_at.isoformat() if r.created_at else entry["lastReferralAt"]
        if detail:
            u = users.get(r.referred_user_id)
            entry["referred"].append({
                "userId": r.referred_user_id, "email": _email(u),
                "joinedAt": r.created_at.isoformat() if r.created_at else None,
                "plan": u.subscription_tier if u else None, "status": u.subscription_status if u else None,
                "payments": n, "paidUsdCents": cents})
    out = sorted(by.values(), key=lambda e: (-e["paid"], -e["signups"], e["userId"]))
    if not detail:
        for e in out:
            del e["referred"]
    return {"referrers": out, "totals": {
        "referrers": len(out), "signups": sum(e["signups"] for e in out), "paid": sum(e["paid"] for e in out),
        "paidUsdCents": sum(e["paidUsdCents"] for e in out)}}
