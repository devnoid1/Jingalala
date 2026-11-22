"""Referral links: one code per user, a referral only for a new unpaid account, counts for the referrer, the admin report."""
import asyncio
import re
import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.core.auth.account_deletion import purge_user
from src.database import get_db
from src.jobify.referrals import service as rf
from src.models import Base, PaymentEvent, Referral, ReferralCode, User
from src.services.billing_service import claim_payment_event


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    s = sessionmaker(bind=engine)()
    yield s
    s.close()
    engine.dispose()


def now():
    return datetime.now(UTC).replace(tzinfo=None)


def user(db, email=None, age=timedelta(0), admin=False):
    u = User(email=email or f"u-{uuid.uuid4().hex[:8]}@example.com", hashed_password="x", is_active=True,
             is_superuser=admin, created_at=now() - age)
    db.add(u)
    db.commit()
    return u


def pay(db, u, cents=236, key=None):
    db.add(PaymentEvent(provider="dodo", event_key=key or f"payment:{uuid.uuid4().hex}", event_type="payment.succeeded",
                        user_id=u.id, amount_usd_cents=cents))
    db.commit()


# ── codes ─────────────────────────────────────────────────────────────────────────────────────────────────

def test_each_user_gets_one_stable_readable_code(db):
    a, b = user(db), user(db)
    code = rf.get_or_create_code(db, a)
    assert re.fullmatch(r"[a-hj-km-np-z2-9]{8}", code)                   # no 0/o/1/l/i
    assert rf.get_or_create_code(db, a) == code and db.query(ReferralCode).filter_by(user_id=a.id).count() == 1
    assert rf.get_or_create_code(db, b) != code
    mine = rf.my_referral(db, a)
    assert mine == {"code": code, "link": rf.link_for(code), "signups": 0, "paid": 0} and mine["link"].endswith(f"/?ref={code}")


# ── claim rules ───────────────────────────────────────────────────────────────────────────────────────────

def test_a_new_account_is_credited_once_to_the_code_owner(db):
    owner, new = user(db), user(db)
    code = rf.get_or_create_code(db, owner)
    assert rf.claim(db, new, code.upper() + " ") == {"status": "recorded"}       # case and spaces don't matter
    assert rf.claim(db, new, code) == {"status": "already"}
    other = user(db)
    assert rf.claim(db, new, rf.get_or_create_code(db, other)) == {"status": "already"}   # can't switch referrer
    assert db.query(Referral).filter_by(referred_user_id=new.id).one().referrer_user_id == owner.id
    assert rf.my_referral(db, owner)["signups"] == 1


@pytest.mark.parametrize("raw", ["", None, "nope!", "x" * 40, "zzzzzzzz"])
def test_bad_or_unknown_codes_change_nothing(db, raw):
    user(db)
    assert rf.claim(db, user(db), raw) == {"status": "unknown"} and db.query(Referral).count() == 0


def test_you_cannot_refer_yourself(db):
    me = user(db)
    assert rf.claim(db, me, rf.get_or_create_code(db, me)) == {"status": "self"}


def test_an_existing_or_paying_account_cannot_be_claimed(db):
    code = rf.get_or_create_code(db, user(db))
    old = user(db, age=timedelta(hours=rf.settings.referral_claim_window_hours + 1))
    assert rf.claim(db, old, code) == {"status": "not_new"}
    paid_first = user(db)
    pay(db, paid_first)
    assert rf.claim(db, paid_first, code) == {"status": "not_new"}
    assert db.query(Referral).count() == 0


# ── counts and the report ─────────────────────────────────────────────────────────────────────────────────

def test_referrer_sees_counts_and_the_admin_sees_who_paid_what(db):
    alice, bob = user(db, "alice@example.com"), user(db, "bob@example.com")
    a_code, b_code = rf.get_or_create_code(db, alice), rf.get_or_create_code(db, bob)
    p1, p2, p3 = user(db, "p1@example.com"), user(db, "p2@example.com"), user(db, "3f0c@auth.user")
    for u, c in ((p1, a_code), (p2, a_code), (p3, b_code)):
        assert rf.claim(db, u, c)["status"] == "recorded"
    pay(db, p1, 236)
    pay(db, p1, 500)
    pay(db, p3, None)                                    # a payment we couldn't read in dollars still counts as paid

    assert rf.my_referral(db, alice) | {"code": "", "link": ""} == {"code": "", "link": "", "signups": 2, "paid": 1}
    assert "p1@example.com" not in str(rf.my_referral(db, alice))          # never names the people referred

    report = rf.admin_report(db)
    a, b = report["referrers"]
    assert (a["email"], a["code"], a["signups"], a["paid"], a["payments"], a["paidUsdCents"]) == ("alice@example.com", a_code, 2, 1, 2, 736)
    assert (b["email"], b["signups"], b["paid"], b["paidUsdCents"]) == ("bob@example.com", 1, 1, 0)
    assert "referred" not in a
    assert report["totals"] == {"referrers": 2, "signups": 3, "paid": 2, "paidUsdCents": 736}

    detail = rf.admin_report(db, detail=True)["referrers"]
    assert [(r["email"], r["payments"], r["paidUsdCents"]) for r in detail[0]["referred"]] == [("p1@example.com", 2, 736), ("p2@example.com", 0, 0)]
    assert detail[1]["referred"][0]["email"] is None                      # placeholder sign-in addresses are never shown


def test_empty_report(db):
    assert rf.admin_report(db) == {"referrers": [], "totals": {"referrers": 0, "signups": 0, "paid": 0, "paidUsdCents": 0}}


def test_the_dodo_payment_amount_is_recorded(db):
    u = user(db)
    assert claim_payment_event(db, "dodo", "payment:pay_1", "payment.succeeded", u.id, 236)
    db.commit()
    assert db.query(PaymentEvent).filter_by(event_key="payment:pay_1").one().amount_usd_cents == 236


def test_deleting_either_account_removes_the_referral(db):
    owner, new = user(db), user(db)
    rf.claim(db, new, rf.get_or_create_code(db, owner))
    purge_user(db, new)
    assert db.query(Referral).count() == 0 and db.query(ReferralCode).count() == 1
    other = user(db)
    rf.claim(db, other, rf.get_or_create_code(db, owner))
    purge_user(db, owner)
    assert db.query(Referral).count() == 0 and db.query(ReferralCode).count() == 0


# ── API ───────────────────────────────────────────────────────────────────────────────────────────────────

class Client:
    def __init__(self, app):
        self.app = app

    def request(self, method, path, **kw):
        async def go():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url="http://test") as c:
                return await c.request(method, path, **kw)
        return asyncio.run(go())

    def get(self, path, **kw):
        return self.request("GET", path, **kw)

    def post(self, path, **kw):
        return self.request("POST", path, **kw)


@pytest.fixture
def client(db, supabase_auth):
    from src.api.customer_app import app

    app.dependency_overrides[get_db] = lambda: db
    yield Client(app)
    app.dependency_overrides.pop(get_db, None)


def test_api_needs_a_login(client):
    assert client.get("/api/me/referral").status_code == 401
    assert client.post("/api/me/referral/claim", json={"code": "abcdefgh"}).status_code == 401
    assert client.get("/api/admin/referrals").status_code == 401


def test_api_flow_and_admin_only_report(client, db, supabase_auth):
    a = supabase_auth.headers("user_ref_a", "ref-a@example.com")
    b = supabase_auth.headers("user_ref_b", "ref-b@example.com")
    mine = client.get("/api/me/referral", headers=a).json()
    assert mine["signups"] == 0 and mine["link"].endswith(mine["code"])
    assert client.post("/api/me/referral/claim", headers=b, json={"code": mine["code"]}).json() == {"status": "recorded"}
    assert client.post("/api/me/referral/claim", headers=a, json={"code": mine["code"]}).json() == {"status": "self"}
    assert client.get("/api/me/referral", headers=a).json()["signups"] == 1
    assert client.get("/api/admin/referrals", headers=a).status_code == 403            # not an admin

    db.query(User).filter_by(email="ref-a@example.com").update({"is_superuser": True})
    db.commit()
    report = client.get("/api/admin/referrals?detail=true", headers=a).json()
    assert report["referrers"][0]["email"] == "ref-a@example.com"
    assert report["referrers"][0]["referred"][0]["email"] == "ref-b@example.com"
