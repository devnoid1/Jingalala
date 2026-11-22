"""Founders list from a cached public catalog: fast, per-user emails only, and rebuilt when the data changes."""
import json
import uuid

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.jobify.founders import service as jf
from src.models import Base, CompanyFounder, FounderUnlock, Job, PortfolioCompany, User, VCFirm


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    s = sessionmaker(bind=engine)()
    jf.reset_catalog()
    yield s
    jf.reset_catalog()
    s.close()
    engine.dispose()


def user(db):
    u = User(email=f"u-{uuid.uuid4().hex[:8]}@example.com", hashed_password="x", credits_balance=100, is_active=True)
    db.add(u)
    db.commit()
    return u


@pytest.fixture
def data(db):
    vc = VCFirm(name="Blume", slug="blume", country_focus="India")
    db.add(vc)
    db.flush()
    fresh = PortfolioCompany(vc_firm_id=vc.id, name="Freshworks", slug="freshworks", domain="freshworks.com",
                             description="CRM", industry_tags=json.dumps(["Enterprise SaaS"]))
    zepto = PortfolioCompany(vc_firm_id=vc.id, name="Zepto", slug="zepto", domain="zeptonow.in",
                             description="Quick commerce", industry_tags="Consumer")
    db.add_all([fresh, zepto])
    db.flush()
    db.add_all([CompanyFounder(company_id=fresh.id, full_name="Example Founder", title="CEO", email="founder@example.com"),
                CompanyFounder(company_id=zepto.id, full_name="Demo Founder", title="CEO", email="demo@example.com")])
    db.add(Job(job_id="j1", title="Backend Engineer", company="Freshworks", url="https://x"))
    db.commit()
    return {"fresh": fresh, "zepto": zepto}


def test_the_cached_public_view_never_holds_an_email(db, data):
    a = user(db)
    db.add(FounderUnlock(user_id=a.id, company_id=data["fresh"].id))
    db.commit()
    assert "@example.com" not in json.dumps(jf.catalog(db).items)          # even after someone unlocked a company


def test_emails_appear_only_for_the_callers_own_unlocks(db, data):
    a, b = user(db), user(db)
    db.add(FounderUnlock(user_id=a.id, company_id=data["fresh"].id))
    db.commit()
    page_a = jf.list_page(db, a, "", "", "", False, 1, 10)
    page_b = jf.list_page(db, b, "", "", "", False, 1, 10)
    by_a = {c["name"]: c for c in page_a["items"]}
    assert by_a["Freshworks"]["founders"][0]["email"] == "founder@example.com"
    assert "email" not in by_a["Zepto"]["founders"][0]                     # not unlocked by a
    assert "@example.com" not in json.dumps(page_b)                        # b unlocked nothing
    assert "@example.com" not in json.dumps(jf.catalog(db).items)          # the shared view was not modified


def test_filters_pagination_and_facets_come_from_the_catalog(db, data):
    a = user(db)
    assert jf.list_page(db, a, "", "", "", True, 1, 10)["total"] == 1      # hiring: Freshworks has an open job
    assert [c["name"] for c in jf.list_page(db, a, "zep", "", "", False, 1, 10)["items"]] == ["Zepto"]
    page = jf.list_page(db, a, "", "", "", False, 2, 1)
    assert page["total"] == 2 and len(page["items"]) == 1 and page["page"] == 2
    f = jf.facets(db)
    assert f["countries"] == ["India"] and f["industries"] == ["Consumer", "Enterprise SaaS"] and f["unlockCost"] >= 1


def test_the_catalog_is_reused_then_rebuilt_when_companies_change_or_it_expires(db, data, monkeypatch):
    builds = []
    real = jf.load_companies
    monkeypatch.setattr(jf, "load_companies",
                        lambda d, u, ids=None, **kw: builds.append(ids) or real(d, u, ids, **kw))
    a = user(db)
    jf.list_page(db, a, "", "", "", False, 1, 10)
    jf.list_page(db, a, "fresh", "", "", False, 1, 10)
    jf.facets(db)
    assert builds == [None]                                                # one build served three requests
    newco = PortfolioCompany(vc_firm_id=data["fresh"].vc_firm_id, name="Newco", slug="newco", description="New")
    db.add(newco)
    db.flush()
    db.add(CompanyFounder(company_id=newco.id, full_name="New Founder", title="CEO"))   # only companies with founders are listed
    db.commit()
    assert jf.list_page(db, a, "", "", "", False, 1, 10)["total"] == 3 and builds == [None, None]
    monkeypatch.setattr(jf, "CATALOG_TTL_S", 0)
    jf.facets(db)
    assert builds == [None, None, None]                                    # expired: rebuilt
