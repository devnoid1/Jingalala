"""Founder enrichment: the public-site fetcher/extractor (safe, conservative) and the chunked batch runner."""
import asyncio
import json
from datetime import datetime, timedelta

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.jobify.founders import enrich
from src.jobify.founders import site_leaders as sl
from src.models import Base, CompanyFounder, Job, PortfolioCompany, VCFirm


def run(coro):
    return asyncio.run(coro)


# ============================================================================= site_leaders: extraction

TEAM_HTML = """
<html><head><title>Acme Robotics | Team</title></head><body>
<h1>Our Team</h1>
<div class="card"><h3>Priya Sharma</h3><p>Co-founder &amp; CTO</p>
  <a href="https://www.linkedin.com/in/priya-sharma-acme/">in</a><a href="mailto:priya@acme.io">email</a></div>
<div class="card"><h3>Marcus O'Neil</h3><p>Engineering Manager</p></div>
<div class="card"><h3>Dana Whitfield</h3><p>Software Engineer</p></div>
<div class="card"><h3>Meet The Team</h3><p>Founder</p></div>
<div class="card"><h3>Lee Wong</h3><p>CEO</p><a href="mailto:hello@acme.io">hello</a></div>
<p>Anne-Marie Cole, VP of Engineering</p>
</body></html>
"""


def test_extracts_only_titled_leaders_with_real_names():
    people = {p.name: p for p in sl.extract_leaders(TEAM_HTML, "https://acme.io/team")}
    assert set(people) == {"Priya Sharma", "Marcus O'Neil", "Lee Wong", "Anne-Marie Cole"}
    assert people["Priya Sharma"].title == "CTO"
    assert people["Priya Sharma"].linkedin == "https://www.linkedin.com/in/priya-sharma-acme/"
    assert people["Priya Sharma"].email == "priya@acme.io"          # published in the same card
    assert people["Lee Wong"].email is None                          # hello@ is a shared inbox, not a person
    assert people["Anne-Marie Cole"].title == "VP of Engineering"    # "Name, Title" in one line
    assert "Dana Whitfield" not in people                            # not a leadership title
    assert "Meet The Team" not in people                             # not a person's name


def test_json_ld_people_are_read():
    html = ('<script type="application/ld+json">{"@type":"Organization","employee":[{"@type":"Person","name":"Sam Rao",'
            '"jobTitle":"Head of Engineering","sameAs":["https://linkedin.com/in/samrao"]},'
            '{"@type":"Person","name":"Kim Lee","jobTitle":"Office Manager"}]}</script>')
    people = sl.extract_leaders(html, "https://x.io/about")
    assert [(p.name, p.title, p.via) for p in people] == [("Sam Rao", "Head of Engineering", "json-ld")]


def test_leaders_are_ranked_cto_before_founder_before_ceo():
    html = ("<p>Zed Ann, CEO</p><p>Bo Li, Founder</p><p>Cy Do, CTO</p><p>Ed Fu, Engineering Manager</p>")
    assert [p.title for p in sl.extract_leaders(html, "u")] == ["CTO", "Engineering Manager", "Founder", "CEO"]


@pytest.mark.parametrize("text,ok", [("Jane O'Neil", True), ("Anne-Marie Cole", True), ("Meet The Team", False),
                                     ("Chief Technology Officer", False), ("jane doe", False), ("J", False),
                                     ("Our Founders", False), ("Tuomas Artman Co-founder", False), ("Jane Doe CTO", False), ("Mary-Jane Watson", True), ("Jane123 Doe", False), ("", False)])
def test_valid_name(text, ok):
    assert (sl.valid_name(text) is not None) is ok


# ============================================================================= site_leaders: domain verification

def test_candidate_domains_skip_ambiguous_short_names():
    assert sl.candidate_domains("Acme Robotics Inc") == [f"acmerobotics.{t}" for t in ("com", "io", "ai", "co", "app", "dev")] + ["acmeroboticshq.com"]
    assert sl.candidate_domains("IBM") == [] and sl.candidate_domains("") == []


def test_homepage_must_name_the_company():
    assert sl.homepage_names_company("<title>Acme Robotics - Home</title>", "Acme Robotics Inc")
    assert sl.homepage_names_company('<meta property="og:site_name" content="Acme Robotics">', "Acme Robotics")
    assert not sl.homepage_names_company("<title>Mosaic tiles for your kitchen</title>", "Mosaic Retail")


# ============================================================================= site_leaders: SSRF and robots

@pytest.mark.parametrize("ip,public", [("93.184.216.34", True), ("8.8.8.8", True), ("127.0.0.1", False), ("10.0.0.5", False),
                                       ("192.168.1.1", False), ("169.254.169.254", False), ("172.16.0.1", False),
                                       ("::1", False), ("0.0.0.0", False), ("224.0.0.1", False), ("not-an-ip", False)])
def test_public_ip_rule(ip, public):
    assert sl._public_ip(ip) is public


@pytest.mark.parametrize("url,ok", [("https://acme.io/team", True), ("http://acme.io/", True), ("https://acme.io:443/x", True),
                                    ("file:///etc/passwd", False), ("ftp://acme.io", False), ("https://acme.io:8080/", False),
                                    ("https://user:pw@acme.io/", False), ("gopher://acme.io", False), ("https:///nohost", False)])
def test_allowed_url(url, ok):
    assert sl._allowed_url(url) is ok


def test_host_with_any_private_address_is_not_public(monkeypatch):
    async def fake(host, *a, **k):
        return [(0, 0, 0, "", ("93.184.216.34", 0)), (0, 0, 0, "", ("10.0.0.9", 0))]     # public AND private (DNS rebinding trick)

    loop = asyncio.new_event_loop()
    monkeypatch.setattr(loop, "getaddrinfo", fake, raising=False)
    monkeypatch.setattr(asyncio, "get_running_loop", lambda: loop)
    assert run_in(loop, sl.host_is_public("evil.example.com")) is False
    assert run_in(loop, sl.host_is_public("localhost")) is False                         # no dot: rejected before any lookup
    loop.close()


def run_in(loop, coro):
    return loop.run_until_complete(coro)


def _mock_client(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler), headers={"User-Agent": sl.USER_AGENT})


def test_redirect_to_a_private_host_is_refused(monkeypatch):
    async def public_only(host):
        return host == "acme.io"

    monkeypatch.setattr(sl, "host_is_public", public_only)
    hits = []

    def handler(req):
        hits.append(str(req.url))
        if req.url.host == "acme.io":
            return httpx.Response(302, headers={"location": "http://internal.local/admin"})
        return httpx.Response(200, text="<html>secret</html>", headers={"content-type": "text/html"})

    async def go():
        async with _mock_client(handler) as c:
            return await sl.safe_get(c, "https://acme.io/team")

    assert run(go()) is None
    assert hits == ["https://acme.io/team"]                  # the private host was never contacted


def test_oversized_pages_are_truncated(monkeypatch):
    async def ok(host):
        return True

    monkeypatch.setattr(sl, "host_is_public", ok)
    big = "<html>" + "x" * (sl.MAX_BYTES * 3)

    async def go():
        async with _mock_client(lambda r: httpx.Response(200, text=big, headers={"content-type": "text/html"})) as c:
            return await sl.safe_get(c, "https://acme.io/")

    _, html = run(go())
    assert len(html) < sl.MAX_BYTES * 2


def test_non_html_is_ignored(monkeypatch):
    async def ok(host):
        return True

    monkeypatch.setattr(sl, "host_is_public", ok)

    async def go():
        async with _mock_client(lambda r: httpx.Response(200, content=b"%PDF", headers={"content-type": "application/pdf"})) as c:
            return await sl.safe_get(c, "https://acme.io/")

    assert run(go()) is None


def test_robots_txt_is_honoured(monkeypatch):
    async def ok(host):
        return True

    monkeypatch.setattr(sl, "host_is_public", ok)

    def handler(req):
        return httpx.Response(200, text="User-agent: *\nDisallow: /team\n") if req.url.path == "/robots.txt" else httpx.Response(404)

    async def go():
        async with _mock_client(handler) as c:
            return await sl.robots_allows(c, "https://acme.io", "/team"), await sl.robots_allows(c, "https://acme.io", "/about")

    assert run(go()) == (False, True)


# ============================================================================= site_leaders: end to end (mock web)

def _site(monkeypatch, pages, robots=None):
    async def ok(host):
        return True

    def handler(req):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text=robots) if robots else httpx.Response(404)
        html = pages.get((req.url.host, req.url.path))
        return httpx.Response(200, text=html, headers={"content-type": "text/html"}) if html else httpx.Response(404)

    monkeypatch.setattr(sl, "host_is_public", ok)
    monkeypatch.setattr(sl, "_client", lambda: _mock_client(handler))


def test_find_leaders_end_to_end(monkeypatch):
    _site(monkeypatch, {("acmerobotics.com", "/"): "<title>Acme Robotics</title>", ("acmerobotics.com", "/team"): TEAM_HTML})
    res = run(sl.find_leaders("Acme Robotics Inc"))
    assert res.domain == "acmerobotics.com" and [l.name for l in res.leaders][0] == "Priya Sharma"


def test_find_leaders_rejects_a_site_that_does_not_name_the_company(monkeypatch):
    _site(monkeypatch, {("mosaicretail.com", "/"): "<title>Tiles and grout</title>", ("mosaicretail.com", "/team"): TEAM_HTML})
    res = run(sl.find_leaders("Mosaic Retail"))
    assert res.leaders == [] and res.domain is None


def test_find_leaders_respects_robots(monkeypatch):
    _site(monkeypatch, {("acmerobotics.com", "/"): "<title>Acme Robotics</title>", ("acmerobotics.com", "/team"): TEAM_HTML},
          robots="User-agent: *\nDisallow: /\n")

# ============================================================================= batch runner

@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()
    engine.dispose()


def _jobs(db, company, n, expired=False):
    for i in range(n):
        db.add(Job(job_id=f"{company}-{i}", title="Engineer", company=company, url="https://x",
                   expired_at=datetime.utcnow() if expired else None))
    db.commit()


def _finder(people_by_company):
    calls = []

    async def finder(name, domain):
        calls.append(name)
        people = people_by_company.get(name)
        if people is None:
            return sl.SiteResult(note="Couldn't verify the company's website.")
        dom = name.lower().replace(" ", "") + ".com"
        return sl.SiteResult(dom, [sl.Leader(n, t, 0, f"https://{dom}/team", li, em) for n, t, li, em in people])

    finder.calls = calls
    return finder


def test_targets_are_employers_with_open_jobs_most_jobs_first_and_skip_known_or_junk(db, tmp_path):
    _jobs(db, "Acme Robotics Inc", 3)
    _jobs(db, "Acme Robotics", 2)                 # same employer, spelled differently: counted together
    _jobs(db, "Zenith Labs", 1)
    _jobs(db, "Old Closed Co", 4, expired=True)   # no open jobs
    _jobs(db, "Confidential", 9)                  # junk name
    _jobs(db, "IBM", 9)                           # too short to verify a site for
    firm = VCFirm(name="X", slug="x")
    db.add(firm)
    db.flush()
    known = PortfolioCompany(vc_firm_id=firm.id, name="Have Founders", slug="hf")
    db.add(known)
    db.flush()
    db.add(CompanyFounder(company_id=known.id, full_name="Some Body", title="Founder"))
    _jobs(db, "Have Founders", 8)                 # already has founders: skipped
    db.commit()
    got = enrich.pick_targets(db, 10, {})
    assert [(t.name, t.jobs) for t in got] == [("Acme Robotics Inc", 5), ("Zenith Labs", 1)] or \
           [(t.name, t.jobs) for t in got] == [("Acme Robotics", 5), ("Zenith Labs", 1)]


def test_limit_and_recent_attempts_are_respected(db):
    for name, n in (("Alpha Works", 5), ("Beta Works", 4), ("Gamma Works", 3)):
        _jobs(db, name, n)
    now = datetime(2026, 11, 19)
    state = {"alphaworks": {"at": (now - timedelta(days=5)).isoformat()}}          # tried 5 days ago: skipped
    assert [t.name for t in enrich.pick_targets(db, 1, state, retry_days=60, now=now)] == ["Beta Works"]
    state["alphaworks"]["at"] = (now - timedelta(days=90)).isoformat()             # old enough: eligible again
    assert [t.name for t in enrich.pick_targets(db, 5, state, retry_days=60, now=now)] == ["Alpha Works", "Beta Works", "Gamma Works"]


def test_dry_run_writes_nothing_and_marks_nothing(db, tmp_path):
    _jobs(db, "Alpha Works", 2)
    f = _finder({"Alpha Works": [("Priya Sharma", "CTO", None, None)]})
    state = tmp_path / "s.json"
    out = enrich.run_chunk(db, limit=5, apply=False, state_path=state, finder=f, delay=0)
    assert out["tried"] == 1 and out["with_people"] == 1 and out["applied"] is False
    assert db.query(CompanyFounder).count() == 0 and db.query(PortfolioCompany).count() == 0 and not state.exists()


def test_apply_saves_people_labels_emails_unverified_and_resumes(db, tmp_path):
    _jobs(db, "Alpha Works", 5)
    _jobs(db, "Beta Works", 4)
    state = tmp_path / "s.json"
    f = _finder({"Alpha Works": [("Priya Sharma", "CTO", "https://linkedin.com/in/priya", "priya@alphaworks.com"),
                                 ("Lee Wong", "CEO", None, None)]})
    out = enrich.run_chunk(db, limit=1, apply=True, state_path=state, finder=f, delay=0)
    assert (out["companies_with_people"], out["founders_added"], out["emails_published"], out["linkedin"]) == (1, 2, 1, 1)
    co = db.query(PortfolioCompany).filter_by(name="Alpha Works").one()
    assert co.domain == "alphaworks.com" and co.jobs_count == 5 and co.vc_firm.slug == enrich.EMPLOYER_FIRM_SLUG
    people = {p.full_name: p for p in db.query(CompanyFounder)}
    assert people["Priya Sharma"].email == "priya@alphaworks.com" and people["Priya Sharma"].email_verified is False
    assert people["Priya Sharma"].source == "site:alphaworks.com" and people["Lee Wong"].email is None
    # The next chunk continues with the next employer, not the one already tried.
    out2 = enrich.run_chunk(db, limit=1, apply=True, state_path=state, finder=f, delay=0)
    assert f.calls == ["Alpha Works", "Beta Works"] and out2["with_people"] == 0
    st = json.loads(state.read_text(encoding="utf-8"))
    assert st["alphaworks"]["outcome"] == "found" and st["betaworks"]["outcome"] == "no-site"
    # Alpha now has founders and Beta was tried recently: nothing left to do.
    assert enrich.run_chunk(db, limit=5, apply=True, state_path=state, finder=f, delay=0)["tried"] == 0


def test_applying_twice_does_not_duplicate_people(db, tmp_path):
    _jobs(db, "Alpha Works", 2)
    f = _finder({"Alpha Works": [("Priya Sharma", "CTO", None, None)]})
    outcomes = asyncio.run(enrich.fetch_chunk(enrich.pick_targets(db, 5, {}), f, delay=0))
    assert enrich.apply_outcomes(db, outcomes)["founders_added"] == 1
    assert enrich.apply_outcomes(db, outcomes)["founders_added"] == 0
    assert db.query(CompanyFounder).count() == 1


def test_an_existing_company_without_founders_gets_them_and_keeps_its_row(db, tmp_path):
    firm = VCFirm(name="YC", slug="yc")
    db.add(firm)
    db.flush()
    co = PortfolioCompany(vc_firm_id=firm.id, name="Alpha Works", slug="alpha-works", domain="alpha.example")
    db.add(co)
    db.commit()
    _jobs(db, "Alpha Works", 2)
    f = _finder({"Alpha Works": [("Priya Sharma", "CTO", None, None)]})
    enrich.run_chunk(db, limit=5, apply=True, state_path=tmp_path / "s.json", finder=f, delay=0)
    assert db.query(PortfolioCompany).count() == 1 and db.query(CompanyFounder).filter_by(company_id=co.id).count() == 1


def test_a_failing_site_does_not_end_the_chunk(db, tmp_path):
    _jobs(db, "Alpha Works", 3)
    _jobs(db, "Beta Works", 2)

    async def finder(name, domain):
        if name == "Alpha Works":
            raise RuntimeError("boom")
        return sl.SiteResult("betaworks.com", [sl.Leader("Lee Wong", "CEO", 0, "u")])

    out = enrich.run_chunk(db, limit=5, apply=True, state_path=tmp_path / "s.json", finder=finder, delay=0)
    assert out["tried"] == 2 and out["with_people"] == 1 and db.query(CompanyFounder).count() == 1


def test_at_most_four_people_per_company(db, tmp_path):
    _jobs(db, "Alpha Works", 2)
    f = _finder({"Alpha Works": [(f"Person Number{c}", "Founder", None, None) for c in "ABCDEF"]})
    out = enrich.run_chunk(db, limit=5, apply=True, state_path=tmp_path / "s.json", finder=f, delay=0)
    assert out["founders_added"] == enrich.MAX_PER_COMPANY
