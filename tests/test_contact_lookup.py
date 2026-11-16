"""Paid contact lookup for a job: site_leaders (safe fetch + extraction) and contact_lookup (sources, billing)."""
import asyncio
import json
from datetime import datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.database import get_db
from src.jobify.services import contact_lookup as cl
from src.jobify.services import site_leaders as sl
from src.models import Base, CompanyFounder, ContactLookup, CreditTransaction, Job, PortfolioCompany, User, VCFirm
from src.services import catalog_fetch, task_dispatch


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
    assert run(sl.find_leaders("Acme Robotics")).leaders == []


# ============================================================================= contact_lookup: fixtures

@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()
    engine.dispose()


@pytest.fixture
def sent(monkeypatch):
    calls = []
    monkeypatch.setattr(task_dispatch, "send", lambda name, args=(), **kw: calls.append((name, list(args))) or True)
    monkeypatch.setattr(catalog_fetch, "request_fetch", lambda db, **kw: {})
    return calls


def _user(db, credits=50, email="u@example.com"):
    u = User(email=email, hashed_password="x", credits_balance=credits, is_active=True)
    db.add(u)
    db.commit()
    return u


def _job(db, title="Backend Engineer", company="Acme Robotics"):
    import uuid

    j = Job(job_id=f"j-{uuid.uuid4().hex}", title=title, company=company, url="https://x")
    db.add(j)
    db.commit()
    return j


def _founders(db, company="Acme Robotics Inc", domain="acmerobotics.com"):
    vc = VCFirm(name="VC", slug="vc", country_focus="India")
    db.add(vc)
    db.flush()
    co = PortfolioCompany(vc_firm_id=vc.id, name=company, slug="acme", domain=domain)
    db.add(co)
    db.flush()
    db.add_all([CompanyFounder(company_id=co.id, full_name="Ravi Menon", title="Co-Founder & CEO", email="ravi@acmerobotics.com",
                               linkedin_url="https://linkedin.com/in/ravi"),
                CompanyFounder(company_id=co.id, full_name="Tara Iyer", title="Co-Founder & CTO")])
    db.commit()


async def _no_site(company, domain=None):
    return sl.SiteResult(domain=domain)


async def _mx_yes(domain):
    return True


async def _mx_no(domain):
    return False


# ============================================================================= contact_lookup: sources and ordering

def test_curated_founders_match_by_normalised_company_name(db):
    _founders(db, company="Acme Robotics Inc")
    domain, contacts = cl.curated_contacts(db, "ACME ROBOTICS")
    assert domain == "acmerobotics.com"
    by = {c["name"]: c for c in contacts}
    assert by["Ravi Menon"]["email"] == "ravi@acmerobotics.com" and by["Ravi Menon"]["emailStatus"] == "on_file"
    assert by["Tara Iyer"]["email"] is None and by["Tara Iyer"]["emailStatus"] is None
    assert cl.curated_contacts(db, "Totally Different Co") == (None, [])


def test_engineering_leaders_come_first_for_engineering_jobs_founders_first_otherwise(db):
    _founders(db)
    eng = run(cl.build_contacts(db, _job(db, "Backend Engineer"), leaders_fn=_no_site, mx_fn=_mx_no))
    assert [c["name"] for c in eng] == ["Tara Iyer", "Ravi Menon"]                  # CTO before CEO
    design = run(cl.build_contacts(db, _job(db, "Product Designer"), leaders_fn=_no_site, mx_fn=_mx_no))
    assert [c["name"] for c in design] == ["Ravi Menon", "Tara Iyer"]               # founder/CEO first


def test_site_leaders_are_added_deduplicated_and_labelled(db):
    _founders(db)

    async def site(company, domain=None):
        return sl.SiteResult(domain, [sl.Leader("Tara Iyer", "CTO", 0, "https://acmerobotics.com/team"),
                                      sl.Leader("Omar Said", "Engineering Manager", 4, "https://acmerobotics.com/team",
                                                email="omar@acmerobotics.com")])

    out = {c["name"]: c for c in run(cl.build_contacts(db, _job(db), leaders_fn=site, mx_fn=_mx_no))}
    assert set(out) == {"Tara Iyer", "Ravi Menon", "Omar Said"}                     # Tara not duplicated
    assert out["Omar Said"]["source"] == "company_site" and out["Omar Said"]["emailStatus"] == "published"
    assert out["Ravi Menon"]["source"] == "founders_db"


def test_email_guesses_are_limited_labelled_and_need_mail_servers(db):
    _founders(db)
    out = {c["name"]: c for c in run(cl.build_contacts(db, _job(db), leaders_fn=_no_site, mx_fn=_mx_yes))}
    tara = out["Tara Iyer"]
    assert tara["emailStatus"] == "guessed" and tara["email"].endswith("@acmerobotics.com")
    assert len(tara.get("emailAlternatives", [])) <= 1                              # at most two guesses in total
    assert out["Ravi Menon"]["emailStatus"] == "on_file"                            # never overwritten by a guess

    none = {c["name"]: c for c in run(cl.build_contacts(db, _job(db), leaders_fn=_no_site, mx_fn=_mx_no))}
    assert none["Tara Iyer"]["email"] is None                                       # no MX: no guess


def test_a_single_word_name_never_gets_a_guessed_email():
    contacts = [{"name": "Madonna", "title": "CEO", "source": "company_site"}]
    run(cl._guess_emails(contacts, "example.com", _mx_yes))
    assert "email" not in contacts[0]


def test_unknown_company_or_a_failing_site_step_returns_nothing_not_an_error(db):
    async def boom(company, domain=None):
        raise RuntimeError("network down")

    assert run(cl.build_contacts(db, _job(db, company="Nobody Inc"), leaders_fn=boom, mx_fn=_mx_no)) == []
    assert run(cl.build_contacts(db, _job(db, title="x", company=""), leaders_fn=_no_site, mx_fn=_mx_no)) == []


# ============================================================================= contact_lookup: billing

def _balance(db, u):
    db.refresh(u)
    return u.credits_balance


def test_start_charges_once_queues_the_task_and_is_idempotent(db, sent):
    u, j = _user(db), _job(db)
    first = cl.start_lookup(db, u, j.id)
    assert first["status"] == "queued" and first["creditsCharged"] == cl.cost() == 5
    assert _balance(db, u) == 45 and sent == [("src.tasks.find_job_contacts", [first["id"]])]
    again = cl.start_lookup(db, u, j.id)                                            # same job: free, nothing re-queued
    assert again["id"] == first["id"] and _balance(db, u) == 45 and len(sent) == 1
    assert db.query(CreditTransaction).filter_by(user_id=u.id, action="contact_lookup").count() == 1


def test_not_enough_credits_is_a_402_and_leaves_no_row(db, sent):
    u, j = _user(db, credits=2), _job(db)
    with pytest.raises(Exception) as e:
        cl.start_lookup(db, u, j.id)
    assert getattr(e.value, "status_code", None) == 402
    assert db.query(ContactLookup).count() == 0 and _balance(db, u) == 2 and sent == []


def test_unknown_job_is_a_404(db, sent):
    with pytest.raises(Exception) as e:
        cl.start_lookup(db, _user(db), 987654)
    assert e.value.status_code == 404


def test_too_many_running_lookups_is_a_429(db, sent):
    u = _user(db, credits=100)
    for i in range(cl.MAX_ACTIVE_PER_USER):
        cl.start_lookup(db, u, _job(db, company=f"Co {i}").id)
    with pytest.raises(Exception) as e:
        cl.start_lookup(db, u, _job(db, company="One Too Many").id)
    assert e.value.status_code == 429


def test_when_the_worker_cannot_be_reached_the_credits_come_back(db, monkeypatch):
    monkeypatch.setattr(task_dispatch, "send", lambda *a, **k: False)
    u, j = _user(db), _job(db)
    with pytest.raises(Exception) as e:
        cl.start_lookup(db, u, j.id)
    assert e.value.status_code == 503 and _balance(db, u) == 50
    row = db.query(ContactLookup).one()
    assert row.status == "failed" and row.credits_refunded is True


def test_a_finished_lookup_with_results_keeps_the_charge(db, sent):
    _founders(db)
    u, j = _user(db), _job(db)
    lid = cl.start_lookup(db, u, j.id)["id"]
    out = run(cl.run_lookup(db, lid, leaders_fn=_no_site, mx_fn=_mx_no))
    assert out == {"status": "done", "contacts": 2, "refunded": False}
    state = cl.get_state(db, u, j.id)
    assert state["status"] == "done" and [c["name"] for c in state["contacts"]] == ["Tara Iyer", "Ravi Menon"]
    assert _balance(db, u) == 45


def test_finding_nobody_refunds_exactly_once(db, sent):
    u, j = _user(db), _job(db, company="Nobody Inc")
    lid = cl.start_lookup(db, u, j.id)["id"]
    first = run(cl.run_lookup(db, lid, leaders_fn=_no_site, mx_fn=_mx_no))
    assert first == {"status": "done", "contacts": 0, "refunded": True}
    assert _balance(db, u) == 50
    run(cl.run_lookup(db, lid, leaders_fn=_no_site, mx_fn=_mx_no))                  # a retried task must not refund again
    assert _balance(db, u) == 50
    assert db.query(CreditTransaction).filter_by(user_id=u.id, action="contact_lookup_refund").count() == 1
    state = cl.get_state(db, u, j.id)
    assert state["status"] == "done" and state["contacts"] == [] and state["refunded"] is True


def test_a_crash_in_the_worker_ends_failed_and_refunded(db, sent, monkeypatch):
    u, j = _user(db), _job(db)
    lid = cl.start_lookup(db, u, j.id)["id"]

    async def boom(*a, **k):
        raise RuntimeError("kaboom")

    monkeypatch.setattr(cl, "build_contacts", boom)
    assert run(cl.run_lookup(db, lid))["status"] == "failed"
    assert _balance(db, u) == 50
    state = cl.get_state(db, u, j.id)
    assert state["status"] == "failed" and "refunded" in state["error"]
    cl.start_lookup(db, u, j.id)                                                    # after a failure the user may try again (charged again)
    assert _balance(db, u) == 45


def test_a_stuck_lookup_is_failed_and_refunded_when_next_read(db, sent):
    u, j = _user(db), _job(db)
    lid = cl.start_lookup(db, u, j.id)["id"]
    db.get(ContactLookup, lid).created_at = datetime.utcnow() - timedelta(minutes=30)
    db.commit()
    assert cl.get_state(db, u, j.id)["status"] == "failed" and _balance(db, u) == 50


# ============================================================================= API

@pytest.fixture
def client(db, supabase_auth, sent):
    from main import app

    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.pop(get_db, None)


def test_api_requires_a_login(client, db):
    j = _job(db)
    assert client.get(f"/api/jobs/{j.id}/contacts").status_code == 401
    assert client.post(f"/api/jobs/{j.id}/contacts").status_code == 401


def test_api_flow_and_user_isolation(client, db, supabase_auth):
    j = _job(db)
    a = supabase_auth.headers("user_ca", "ca@example.com")
    b = supabase_auth.headers("user_cb", "cb@example.com")
    assert client.get(f"/api/jobs/{j.id}/contacts", headers=a).json() == {"status": "none", "jobId": j.id, "creditCost": 5}

    res = client.post(f"/api/jobs/{j.id}/contacts", headers=a)
    assert res.status_code == 202 and res.json()["status"] == "queued" and res.json()["creditsCharged"] == 5
    assert client.get(f"/api/jobs/{j.id}/contacts", headers=a).json()["status"] == "queued"
    assert client.get(f"/api/jobs/{j.id}/contacts", headers=b).json()["status"] == "none"        # B cannot see A's lookup
    assert db.query(ContactLookup).count() == 1

    assert client.post("/api/jobs/987654/contacts", headers=a).status_code == 404
    assert client.get("/api/jobs/987654/contacts", headers=a).json()["status"] == "none"


def test_api_402_when_out_of_credits(client, db, supabase_auth):
    j = _job(db)
    h = supabase_auth.headers("user_poor", "poor@example.com")
    client.get("/api/me", headers=h)
    u = db.query(User).filter_by(auth_user_id="user_poor").one()
    u.credits_balance = 1
    db.commit()
    res = client.post(f"/api/jobs/{j.id}/contacts", headers=h)
    assert res.status_code == 402 and res.json()["error"]["code"] == "CREDITS_REQUIRED"
