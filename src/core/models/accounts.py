"""Users, their credits and payments, and the welcome-flow answers."""

from sqlalchemy import (
    Boolean, Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, true,
)
from sqlalchemy.orm import relationship
from datetime import datetime

from .base import Base


class User(Base):
    """Multi-tenant User account for SaaS commercialization."""
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    network_import_generation = Column(Integer, nullable=False, server_default="0")
    clerk_user_id = Column(String(255), unique=True, nullable=True, index=True)
    auth_user_id = Column(String(64), unique=True, nullable=True, index=True)  # Supabase Auth user id (the token's `sub`)
    email = Column(String(255), unique=True, nullable=False, index=True)
    hashed_password = Column(String(500), nullable=True)
    full_name = Column(String(255), nullable=True)
    subscription_tier = Column(String(50), default="free")  # free, starter, pro, unlimited
    credits_balance = Column(Integer, default=50)  # Complimentary starting credits
    is_active = Column(Boolean, default=True)
    is_superuser = Column(Boolean, default=False)
    stripe_customer_id = Column(String(255), nullable=True)
    stripe_subscription_id = Column(String(255), nullable=True)
    dodo_subscription_id = Column(String(255), nullable=True, index=True)  # resolves renewal payments that carry no metadata
    subscription_status = Column(String(50), default="active")  # active, past_due, canceled
    current_period_end = Column(DateTime, nullable=True)
    analytics_enabled = Column(Boolean, nullable=False, default=True, server_default=true())
    last_active_at = Column(DateTime, nullable=True, index=True)   # stamped at most daily on sign-in; Network retention reads it
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    applications = relationship("Application", back_populates="user")
    resumes = relationship("Resume", back_populates="user")
    credit_transactions = relationship("CreditTransaction", back_populates="user")
    contacts = relationship("Contact", back_populates="user", cascade="all, delete-orphan")
    outreach_records = relationship("OutreachRecord", back_populates="user", cascade="all, delete-orphan")


class CreditTransaction(Base):
    """Audit log of credit additions, purchases, and AI generation/application deductions."""
    __tablename__ = "credit_transactions"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    amount = Column(Integer, nullable=False)  # e.g. -1 for tailor, +100 for top-up
    balance_after = Column(Integer, nullable=False)
    action = Column(String(100), nullable=False)  # "welcome_bonus", "resume_tailor", "workday_apply", "nextraise_apply", "topup"
    reference_id = Column(String(255), nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="credit_transactions")


class PaymentEvent(Base):
    """One row per payment-provider event that granted or changed something (idempotency).

    Providers retry webhooks and send several events per purchase; the unique (provider, event_key)
    makes "grant credits for payment X" happen at most once, even under concurrent deliveries.
    """
    __tablename__ = "payment_events"
    __table_args__ = (UniqueConstraint("provider", "event_key", name="uq_payment_events_provider_key"),)

    id = Column(Integer, primary_key=True)
    provider = Column(String(32), nullable=False)
    event_key = Column(String(255), nullable=False)      # e.g. "payment:pay_123" (what was granted for)
    event_type = Column(String(100), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    # What a payment came to in US cents, tax included (Dodo's USD settlement), when the provider told us; NULL for
    # subscription-state events, older rows and payments we can't read in dollars. Read by the referral report.
    amount_usd_cents = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class WelcomeGrant(Base):
    """One row per email address that has ever received the welcome credits (src/core/auth/welcome.py).

    Only a one-way hash of the normalised email is kept, and there is no foreign key to `users` on purpose: deleting an
    account must not make its email eligible for free credits again, and the hash says nothing readable about the person.
    """
    __tablename__ = "welcome_grants"

    id = Column(Integer, primary_key=True)
    email_hash = Column(String(64), nullable=False, unique=True)
    credits = Column(Integer, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class UserOnboarding(Base):
    """Jobify welcome flow: what the user told us about their search (validated choices, see
    src/jobify/onboarding/service.py). `answers` is JSON; one row per user, saved step by step."""
    __tablename__ = "user_onboarding"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True)
    answers = Column(Text, nullable=False, default="{}")
    completed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
