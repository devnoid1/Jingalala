"""Welcome credits: a new account with a verified email starts with `settings.welcome_credits`, once per address ever.

Why the rules are strict: every credit is real AI usage, and a free balance invites farming with throwaway accounts.
  * Only a verified email (Google sign-in) is eligible; an account without one starts at 0.
  * One grant per email address, forever: `welcome_grants` keeps a one-way hash (no foreign key to users), so deleting
    the account and signing up again with the same address gives nothing. The email sign-up provider stays disabled.
  * The free start ends when the credits are spent, or as soon as the account pays for anything: from then on access
    follows the paid plan (`has_free_start`, read by GET /api/me/subscription).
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
    """The account may use the app without a plan: it received the welcome credits, still has credits, and has never
    paid (once it pays, access follows the plan it bought)."""
    if (user.credits_balance or 0) <= 0:
        return False
    if db.query(CreditTransaction.id).filter_by(user_id=user.id, action=ACTION).first() is None:
        return False
    return db.query(PaymentEvent.id).filter_by(user_id=user.id).first() is None
