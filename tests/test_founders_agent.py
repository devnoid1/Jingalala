"""Founder-finding agent (src/jobify/founders/agent.py): the website comes only from what the employer published, a
customer quote on a company's site is never read as its leader, Wikidata is used only for an unambiguous match, and a
dry run writes nothing. No network: every fetch is faked."""
import asyncio
import json

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.jobify.founders import agent, enrich
from src.jobify.founders import site_leaders as sl
from src.models import Base, CompanyFounder, Job


@pytest.mark.parametrize(("host", "dom"), [("careers.acme.com", "acme.com"), ("www.acme.co.uk", "acme.co.uk"),
                                           ("jobs.lever.co", "lever.co"), ("10.0.0.1", None), ("localhost", None)])
def test_registrable(host, dom):
    assert agent.registrable(host) == dom


def test_job_boards_are_never_taken_for_the_employer_site():
    assert agent.is_job_host("lever.co") and agent.is_job_host("boards.greenhouse.io") and agent.is_job_host(None)
    assert not agent.is_job_host("acme.com")


# ── customer quotes on a company's own site ─────────────────────────────────────────────────────────────

STORY_HTML = """<html><body>
<div class="quote"><p>“Stripe made payments easy for everyone involved, and that helps our writers get paid.”</p>
  <p>Seth McMillan, Engineering Manager, Substack</p><a href="/customers/substack">Read the story</a></div>
<div class="quote"><p>Dax Dasilva, Founder and CEO, Lightspeed</p><a href="/customers/lightspeed">Read the story</a></div>
<div class="card"><h3>Priya Sharma</h3><p>Co-founder &amp; CTO</p></div>
<p>Anne Cole, VP of Engineering, Platform</p>
</body></html>"""


BOARD_HTML = """<html><body>
<figure><figcaption><h3>John Ternus</h3><h4>CEO</h4><a href="https://www.linkedin.com/in/x">LinkedIn</a></figcaption></figure>
<figure><figcaption><h3>Andrea Jung</h3><h4>President and CEO<br>Grameen America</h4></figcaption></figure>
<figure><figcaption><h3>Ron Sugar</h3><h4>Former CEO and Chairman</h4></figcaption></figure>
<figure><figcaption><h3>Sue Wagner</h3><h4>Co-Founder</h4><p>BlackRock</p></figcaption></figure>
<figure><figcaption><h3>MATTHEW RABINOWITZ</h3><h4>Founder</h4></figcaption></figure>
</body></html>"""


def test_board_bios_and_other_companies_titles_are_skipped():
    got = {(p.name, p.title) for p in sl.extract_leaders(BOARD_HTML, "https://apple.com/leadership", "Apple")}
    assert got == {("John Ternus", "CEO"), ("Matthew Rabinowitz", "Founder")}


def test_a_customer_quote_is_not_read_as_the_companys_leader():
    names = {p.name for p in sl.extract_leaders(STORY_HTML, "https://stripe.com/team", "Stripe")}
    assert names == {"Priya Sharma", "Anne Cole"}            # "Platform" is a unit, not another company


def test_alternative_labels_keep_the_company_checks():
    html = """<script type="application/ld+json">
    {"@type": "Organization", "founder": [{"@type": "Person", "name": "June Lee"}]}
    </script>
    <img alt="PRIYA SHARMA, CTO">
    <img aria-label="Seth McMillan, Engineering Manager, Substack">
    <div><img alt="Dax Dasilva, CEO"><a href="/customers/lightspeed">Read the story</a></div>"""
    found = sl.extract_leaders(html, "https://stripe.com/team", "Stripe")
    assert [(lead.name, lead.title) for lead in found] == [("Priya Sharma", "CTO"), ("June Lee", "Founder")]


# ── the website ──────────────────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    s = sessionmaker(bind=engine)()
    yield s
    s.close()
    engine.dispose()


def add_job(db, company, url, site=None, n=1):
    db.add(Job(job_id=f"{company}-{n}", title="Engineer", company=company, url=url, company_website=site, source="x"))
    db.commit()


def test_hints_skip_job_boards_and_read_post_links(db):
    add_job(db, "Acme Robotics", "https://jobs.ashbyhq.com/acme/123", n=1)
    add_job(db, "Acme Robotics", "https://news.ycombinator.com/item?id=9", site="https://www.acmerobotics.ai", n=2)
    add_job(db, "Acme Robotics", "https://careers.acmerobotics.ai/jobs/7", n=3)
    h = agent.hints_for(db, enrich.Target(name="Acme Robotics", key="acmerobotics", jobs=3))
    assert h.ashby_slug == "acme" and h.candidates == ["acmerobotics.ai"] and h.trusted is None


def resolve(t, h, monkeypatch, pages=None, ashby=None):
    async def fake_get(client, url):
        html = (pages or {}).get(url)
        return (url, html) if html is not None else None

    async def fake_ashby(client, slug):
        return ashby
    monkeypatch.setattr(sl, "safe_get", fake_get)
    monkeypatch.setattr("src.jobify.jobs.logo_enrich.fetch_ashby", fake_ashby)
    return asyncio.run(agent.resolve_domain(None, t, h))


def test_domain_order_trusted_then_ashby_then_verified_posting_link(monkeypatch):
    t = enrich.Target(name="Acme Robotics", key="acmerobotics", jobs=1)
    assert resolve(t, agent.Hints(trusted="acme.io"), monkeypatch) == ("acme.io", "dataset")
    assert resolve(t, agent.Hints(ashby_slug="acme"), monkeypatch, ashby={"website": "https://www.acme.dev"}) == ("acme.dev", "ashby")
    named = {"https://acme.ai/": "<title>Acme Robotics - robots</title>"}
    assert resolve(t, agent.Hints(candidates=["acme.ai"]), monkeypatch, pages=named) == ("acme.ai", "posting")
    other = {"https://acme.ai/": "<title>Someone else entirely</title>"}
    assert resolve(t, agent.Hints(candidates=["acme.ai"]), monkeypatch, pages=other) == (None, "none")   # not verified


# ── Wikidata ─────────────────────────────────────────────────────────────────────────────────────────────

def item(qid, site, founders=(), ceo=None, ceo_ended=False, rank="preferred"):
    claims = {"P856": [{"mainsnak": {"datavalue": {"value": site}}}]} if site else {}
    claims["P112"] = [{"mainsnak": {"snaktype": "value", "datavalue": {"value": {"id": f}}}} for f in founders]
    if ceo:
        claims["P169"] = [{"mainsnak": {"snaktype": "value", "datavalue": {"value": {"id": ceo}}}, "rank": rank,
                           "qualifiers": {"P582": [{}]} if ceo_ended else {}}]
    return {"id": qid, "claims": claims}


def person(name, dead=False, human=True):
    claims = {"P31": [{"mainsnak": {"snaktype": "value", "datavalue": {"value": {"id": "Q5" if human else "Q43229"}}}}]}
    if dead:
        claims["P570"] = [{}]
    return {"labels": {"en": {"value": name}}, "claims": claims}


def test_wikidata_needs_one_unambiguous_item():
    a, b = item("Q1", "https://www.mosaic.com"), item("Q2", "https://mosaic.tech")
    assert agent.wikidata_pick([a, b], None) is None                     # two companies called Mosaic: never guess
    assert agent.wikidata_pick([a, b], "mosaic.tech")["id"] == "Q2"
    assert agent.wikidata_pick([item("Q3", None)], None) is None          # no website: can't tell it's the employer


def test_wikidata_people_are_living_humans_and_current_ceos():
    co = item("Q1", "https://stripe.com", founders=["P1", "P2", "P3", "P4"], ceo="P1")
    people = {"P1": person("Patrick Collison"), "P2": person("John Collison"), "P3": person("Old Founder", dead=True),
              "P4": person("Holding Company Ltd", human=False)}
    got = [(p.name, p.title, p.via) for p in agent.wikidata_people(co, people)]
    assert got == [("Patrick Collison", "Founder & CEO", "wikidata"), ("John Collison", "Founder", "wikidata")]
    ended = item("Q1", "https://x.com", ceo="P9", ceo_ended=True)
    assert agent.wikidata_people(ended, {"P9": person("Former Boss")}) == []
    stale = item("Q1", "https://elastic.co", ceo="P9", rank="normal")         # not flagged current: may be years old
    assert agent.wikidata_people(stale, {"P9": person("Old Ceo")}) == []


# ── a chunk ──────────────────────────────────────────────────────────────────────────────────────────────

def fake_lookup(monkeypatch, people_from="wikidata"):
    async def look(t, h, wiki=True):
        leaders = [sl.Leader("Jane Founder", "Founder", 1, "https://www.wikidata.org/wiki/Q1", via=people_from)]
        return agent.Found(enrich.Outcome(t, sl.SiteResult("acme.io", leaders)), "posting", people_from)
    monkeypatch.setattr(agent, "look_up", look)


def test_chunk_verifies_job_website_before_using_it(db, monkeypatch, tmp_path):
    add_job(db, "Acme Robotics", "https://jobs.lever.co/acme/123", site="https://unrelated.example")
    finder_domains = []

    async def wrong_homepage(client, url):
        return url, "<title>A Different Company</title>"

    async def find_leaders(company, domain):
        finder_domains.append(domain)
        return sl.SiteResult()

    monkeypatch.setattr(sl, "safe_get", wrong_homepage)
    monkeypatch.setattr(sl, "find_leaders", find_leaders)
    result = agent.run_chunk(db, state_path=tmp_path / "state.json", delay=0, wiki=False)
    assert finder_domains == [None]
    assert result["website_from"] == {"none": 1}


def test_dry_run_writes_nothing_and_apply_saves_unverified_people(db, monkeypatch, tmp_path):
    add_job(db, "Acme Robotics", "https://careers.acme.io/1")
    fake_lookup(monkeypatch)
    state, report = tmp_path / "state.json", tmp_path / "report.json"
    dry = agent.run_chunk(db, limit=5, apply=False, state_path=state, report_path=report, delay=0)
    assert dry["with_people"] == 1 and dry["people_from"] == {"wikidata": 1}
    assert db.query(CompanyFounder).count() == 0 and not state.exists() and not report.exists()

    out = agent.run_chunk(db, limit=5, apply=True, state_path=state, report_path=report, delay=0)
    f = db.query(CompanyFounder).one()
    assert (f.full_name, f.source, f.email_verified) == ("Jane Founder", "wikidata", False)
    assert out["founders_added"] == 1 and json.loads(report.read_text())[-1]["with_people"] == 1
    assert agent.run_chunk(db, limit=5, apply=True, state_path=state, report_path=report, delay=0)["tried"] == 0   # done
