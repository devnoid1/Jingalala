"""Companies imported twice (Lenskart: lenskart.in under Premji Invest + lenskart.com in a registry) are one company."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.models import Base, CompanyFounder, FounderUnlock, PortfolioCompany, SavedFounderCompany, User, VCFirm
from src.vc_intelligence import dedupe_companies
from src.vc_intelligence.import_founder_data import Importer, company_key


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()
    engine.dispose()


def _firm(db, slug):
    f = VCFirm(name=slug, slug=slug)
    db.add(f)
    db.flush()
    return f


@pytest.mark.parametrize("a,b", [("Lenskart", "LENSKART Ltd."), ("Lenskart", "Lens-kart"), ("Stripe, Inc.", "Stripe"),
                                 ("Jio Financial Services Limited", "Jio Financial Services")])
def test_company_key_treats_spelling_variants_as_one(a, b):
    assert company_key(a) == company_key(b) != ""


@pytest.mark.parametrize("a,b", [("Meta", "Metabase"), ("Jio Financial Services Limited", "JioSaavn"), ("Zepto", "Zeptonow")])
def test_company_key_never_joins_different_names(a, b):
    assert company_key(a) != company_key(b)


def test_importer_reuses_the_company_when_domain_and_firm_differ(db):
    premji, registry = _firm(db, "premji-invest"), _firm(db, "indian-app-startups")
    imp = Importer(db)
    first = imp.company(premji, "Lenskart", "lenskart.in", description="Omnichannel eyewear retailer")
    again = imp.company(registry, "Lenskart", "lenskart.com", description="50M+ Downloads")
    assert again is first and imp.stats["companies_created"] == 1
    assert first.description == "Omnichannel eyewear retailer"           # first (richest) value wins
    other = imp.company(registry, "Metabase", "metabase.com")
    assert other is not first and imp.stats["companies_created"] == 2


def _two_lenskarts(db):
    premji, registry = _firm(db, "premji-invest"), _firm(db, "indian-app-startups")
    rich = PortfolioCompany(vc_firm_id=premji.id, name="Lenskart", slug="lenskart", domain="lenskart.in", description="Eyewear")
    thin = PortfolioCompany(vc_firm_id=registry.id, name="Lenskart", slug="lenskart", domain="lenskart.com",
                            description="50M+ Downloads", logo_url="https://logo/x.png", jobs_count=7)
    db.add_all([rich, thin])
    db.flush()
    db.add_all([CompanyFounder(company_id=rich.id, full_name="Peyush Bansal", title="CEO"),
                CompanyFounder(company_id=rich.id, full_name="Founder Two", title="CTO"),
                CompanyFounder(company_id=rich.id, full_name="Founder Three", title="COO"),
                CompanyFounder(company_id=thin.id, full_name="Amit Chaudhary", title="Co-Founder", email="amit@example.com"),
                CompanyFounder(company_id=thin.id, full_name="peyush bansal", email="p@example.com", linkedin_url="https://linkedin.com/in/p")])
    db.commit()
    return rich, thin


def test_dry_run_changes_nothing(db):
    _two_lenskarts(db)
    out = dedupe_companies.run(db)
    assert (out["groups"], out["merged"], out["applied"]) == (1, 1, False)
    assert db.query(PortfolioCompany).count() == 2 and db.query(CompanyFounder).count() == 5


def test_apply_merges_into_the_row_with_founders_and_keeps_what_users_paid_for(db):
    rich, thin = _two_lenskarts(db)
    a, b = User(email="a@example.com"), User(email="b@example.com")
    db.add_all([a, b])
    db.flush()
    db.add_all([FounderUnlock(user_id=a.id, company_id=thin.id, credits_spent=5),
                FounderUnlock(user_id=b.id, company_id=rich.id, credits_spent=5), FounderUnlock(user_id=b.id, company_id=thin.id, credits_spent=5),
                SavedFounderCompany(user_id=a.id, company_id=thin.id)])
    db.commit()
    keep_id = rich.id
    out = dedupe_companies.run(db, apply=True)
    assert out["merged"] == 1 and out["founders_moved"] == 1 and out["founders_dropped"] == 1
    rows = db.query(PortfolioCompany).all()
    assert [r.id for r in rows] == [keep_id] and rows[0].domain == "lenskart.in"
    assert (rows[0].logo_url, rows[0].jobs_count, rows[0].description) == ("https://logo/x.png", 7, "Eyewear")   # blanks filled only
    founders = {f.full_name: f for f in db.query(CompanyFounder)}
    assert set(founders) == {"Peyush Bansal", "Founder Two", "Founder Three", "Amit Chaudhary"} and all(f.company_id == keep_id for f in founders.values())
    assert founders["Peyush Bansal"].email == "p@example.com" and founders["Peyush Bansal"].linkedin_url      # blanks filled from the duplicate
    assert {(u.user_id, u.company_id) for u in db.query(FounderUnlock)} == {(a.id, keep_id), (b.id, keep_id)}   # a's unlock moved, b's not doubled
    assert [(s.user_id, s.company_id) for s in db.query(SavedFounderCompany)] == [(a.id, keep_id)]
    assert dedupe_companies.run(db, apply=True)["groups"] == 0                                                  # idempotent


def test_exclude_keeps_a_name_unmerged_even_when_domains_look_compatible(db):
    # The real case: Brazilian bank neon.com.br and Postgres host neon.com share the label "neon".
    one, two = _firm(db, "one"), _firm(db, "two")
    bank = PortfolioCompany(vc_firm_id=one.id, name="Neon", slug="neon", domain="neon.com.br")
    pg = PortfolioCompany(vc_firm_id=two.id, name="Neon", slug="neon", domain="neon.com")
    db.add_all([bank, pg])
    db.commit()
    _two_lenskarts(db)               # an unrelated duplicate that must still merge
    assert dedupe_companies.run(db)["merged"] == 2                                  # without the flag Neon would be merged
    out = dedupe_companies.run(db, apply=True, exclude=["neon"])                    # name is matched like the grouping does
    assert (out["merged"], out["skipped"]) == (1, 1)
    assert {d["keep"][1]: d["excluded"] for d in out["details"]} == {"Neon": True, "Lenskart": False}
    names = sorted((c.name, c.domain) for c in db.query(PortfolioCompany))
    assert names == [("Lenskart", "lenskart.in"), ("Neon", "neon.com"), ("Neon", "neon.com.br")]


def test_a_mistyped_exclude_fails_before_anything_is_written(db):
    _two_lenskarts(db)
    with pytest.raises(ValueError, match="Lenskrat"):
        dedupe_companies.run(db, apply=True, exclude=["Lenskrat"])
    assert db.query(PortfolioCompany).count() == 2          # nothing merged: the safety flag failed closed


def test_same_name_with_a_different_domain_is_reported_not_merged(db):
    one, two = _firm(db, "one"), _firm(db, "two")
    a = PortfolioCompany(vc_firm_id=one.id, name="Mercury", slug="mercury", domain="mercury.com")
    b = PortfolioCompany(vc_firm_id=two.id, name="Mercury", slug="mercury", domain="mercuryinsurance.com")
    db.add_all([a, b])
    db.commit()
    out = dedupe_companies.run(db, apply=True)
    assert (out["groups"], out["merged"], out["skipped"]) == (1, 0, 1)
    assert db.query(PortfolioCompany).count() == 2
