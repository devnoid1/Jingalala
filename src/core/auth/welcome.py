"""Welcome credits: a new account with a verified email starts with `settings.welcome_credits`, once per address ever.

Why the rules are strict: every credit is real AI usage, and a free balance invites farming with throwaway accounts.
  * Only a verified email (Google sign-in) is eligible; an account without one starts at 0.
  * One grant per email address, forever: `welcome_grants` keeps a one-way hash (no foreign key to users), so deleting
    the account and signing up again with the same address gives nothing. The email sign-up provider stays disabled.
  * The free start ends when the credits are spent, or as soon as the account pays for anything: from then on access
    follows the paid plan (`has_free_start`, read by GET /api/me/subscription).
  * Any account that has credits left and has never paid can use the app, wherever the credits came from. An account
    can only hold credits without paying if they were free ones (welcome credits, the old sign-up credits, an admin
    top-up), so there is nothing to check beyond "has credits, never paid". Accounts created before the welcome credits
    existed therefore are not locked out.
  * `backfill()` gives the welcome credits, once, to accounts that were created before they existed and so were sent
    straight to the plans page with nothing to spend.
This is a one-time starting balance, not a free plan.
"""

from __future__ import annotations

import hashlib

from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.models import CreditTransaction, PaymentEvent, User, WelcomeGrant

ACTION = "welcome_credits"
_SALT = "jingalala-welcome-v1:"           # fixed: changing it would make every address eligible again


def email_hash(email: str) -> str:
    return hashlib.sha256((_SALT + email.strip().lower()).encode()).hexdigest()


def eligible(db: Session, email: str) -> bool:
    """True when this verified address has never received the welcome credits. An empty email (unverified) never is."""
    if not email or settings.welcome_credits <= 0:
        return False
    return db.query(WelcomeGrant.id).filter_by(email_hash=email_hash(email)).first() is None


def record(db: Session, user: User, email: str, credits: int) -> None:
    """Remember the grant and log the credit, in the caller's transaction (a duplicate hash fails the whole insert)."""
    db.add(WelcomeGrant(email_hash=email_hash(email), credits=credits))
    db.add(CreditTransaction(user_id=user.id, amount=credits, balance_after=credits, action=ACTION,
                             notes="Welcome credits for a new account"))


def has_free_start(db: Session, user: User) -> bool:
    """The account may use the app without a plan: it still has credits and has never paid. (Once it pays, access follows
    the plan it bought; once the credits are spent, it is asked to choose a plan.)"""
    if (user.credits_balance or 0) <= 0:
        return False
    return db.query(PaymentEvent.id).filter_by(user_id=user.id).first() is None


def mask(email: str) -> str:
    """ab***@example.com: enough to recognise an account in a report without printing the address."""
    name, _, domain = (email or "").partition("@")
    return f"{name[:2]}***@{domain}"


def backfill_candidates(db: Session, limit: int = 0) -> list[User]:
    """Accounts that should get the welcome credits and haven't: active, not an admin, a real (verified) email address
    that has never received them, no welcome credits already logged, and never paid. Oldest first."""
    from src.core.auth.supabase_auth import is_placeholder_email

    granted = {row[0] for row in db.query(WelcomeGrant.email_hash).all()}
    already = {row[0] for row in db.query(CreditTransaction.user_id).filter_by(action=ACTION).all()}
    paid = {row[0] for row in db.query(PaymentEvent.user_id).filter(PaymentEvent.user_id.isnot(None)).distinct().all()}
    out: list[User] = []
    for u in db.query(User).filter(User.is_active.isnot(False), User.is_superuser.isnot(True)).order_by(User.id).all():
        email = (u.email or "").strip().lower()
        if not email or is_placeholder_email(email) or u.id in already or u.id in paid or email_hash(email) in granted:
            continue
        out.append(u)
        if limit and len(out) >= limit:
            break
    return out


def backfill(db: Session, *, apply: bool = False, limit: int = 0) -> dict:
    """Give the welcome credits to older accounts (see backfill_candidates). A dry run unless `apply`. Idempotent: an
    account is granted once (its welcome-credits transaction and the email hash are both recorded), so running it again
    finds nothing new. Returns {"count", "credits", "applied", "accounts": [masked emails]}."""
    amount = settings.welcome_credits
    users = backfill_candidates(db, limit) if amount > 0 else []
    if apply:
        for u in users:
            locked = db.query(User).filter(User.id == u.id).with_for_update().one()   # the balance is read and written under a row lock
            locked.credits_balance = (locked.credits_balance or 0) + amount
            db.add(WelcomeGrant(email_hash=email_hash(locked.email), credits=amount))
            db.add(CreditTransaction(user_id=locked.id, amount=amount, balance_after=locked.credits_balance, action=ACTION,
                                     notes="Welcome credits for an account created before they existed"))
            db.commit()                                                           # one account per transaction: a failure keeps the earlier ones
    return {"count": len(users), "credits": amount, "applied": bool(apply), "accounts": [mask(u.email) for u in users]}
