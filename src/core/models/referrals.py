"""Referral links: every user can share a link, and a new account that arrived through one is credited to its owner.

  ReferralCode  one per user, created the first time they open "Invite friends"; the code in `?ref=<code>`
  Referral      one per referred user (unique): who brought them and through which code

The referrer only ever sees counts. Who was referred, and what they paid (payment_events), is in the admin report only
(src/jobify/referrals/service.py). Both tables point at users with ON DELETE CASCADE, and account deletion clears them.
"""

from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String

from .base import Base


class ReferralCode(Base):
    __tablename__ = "referral_codes"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True)
    code = Column(String(16), nullable=False, unique=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class Referral(Base):
    __tablename__ = "referrals"

    id = Column(Integer, primary_key=True)
    referrer_user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    referred_user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True)
    code = Column(String(16), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
