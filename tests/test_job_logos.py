"""Company logos on the Jobs page: only an exact employer match gets one, only https URLs from a public host are stored, the
batch never records a network error as "no logo", never replaces a logo with "none", and the list/detail API carry the logo."""
import asyncio
import json
from datetime import datetime, timedelta
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src import tasks
from src.database import get_db
from src.jobify.jobs import logo_enrich as le
from src.jobify.jobs import logos
from src.jobify.jobs import service as jj
from src.models import Base, CompanyLogo, Job, PortfolioCompany, VCFirm

ASHBY = "https://jobs.ashbyhq.com/modal/abc-123"
LEVER = "https://jobs.lever.co/palantir/xyz"


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()
    engine.dispose()


@pytest.fixture
def client(db_session, supabase_auth):
    from main import app

    app.dependency_overrides[get_db] = lambda: db_session
    yield TestClient(app)
    app.dependency_overrides.pop(get_db, None)


def _job(company, url=ASHBY, title="Engineer", **kw):
    return Job(job_id=f"{company}-{title}-{url}", title=title, company=company, url=url, location="Remote",
               description="Build things.", tags=json.dumps(["python"]), fetched_at=datetime.utcnow(), **kw)


# --- pure helpers ---------------------------------------------------------------------------------

@pytest.mark.parametrize("name,key", [
    ("Stripe, Inc.", "stripe"), ("Stripe", "stripe"), ("  STRIPE  ", "stripe"), ("Open AI", "openai"), ("open-ai", "openai"),
    ("Acme Pvt Ltd", "acme"), ("Rover.com", "rovercom"), ("", ""), (None, ""), ("...", ""),
])
def test_company_key_ignores_case_punctuation_spacing_and_one_legal_suffix(name, key):
    assert logos.company_key(name) == key


def test_similar_names_do_not_share_a_key():
    assert logos.company_key("Meta") != logos.company_key("Metabase")
    assert logos.company_key("Turing") != logos.company_key("Turing Labs")


@pytest.mark.parametrize("url,expected", [
    ("https://jobs.ashbyhq.com/modal/abc", ("ashby", "modal")),
    ("https://jobs.lever.co/palantir/123?x=1", ("lever", "palantir")),
    ("http://jobs.lever.co/palantir", ("lever", "palantir")),
    ("https://jobs.ashbyhq.com/concentrate%20ai/1", None),      # a space in a slug: not a valid board name
    ("https://boards.greenhouse.io/airbnb/jobs/1", None),       # Greenhouse exposes no logo
    ("https://evil.example/jobs.ashbyhq.com/x", None),
    ("https://jobs.ashbyhq.com/", None), ("", None), (None, None),
    ("https://jobs.ashbyhq.com/..%2f..%2fadmin/1", None),
])
def test_board_of(url, expected):
    assert le.board_of(url) == expected


@pytest.mark.parametrize("url,ok", [
    ("https://cdn.example.com/logo.png", True),
    ("http://cdn.example.com/logo.png", False), ("javascript:alert(1)", False), ("data:image/png;base64,AAAA", False),
    ("https://127.0.0.1/logo.png", False), ("https://[::1]/logo.png", False), ("https://10.0.0.5/logo.png", False),
    ("https://8.8.8.8/logo.png", False), ("https://localhost/logo.png", False), ("https://db.internal/logo.png", False),
    ("https://printer.local/logo.png", False), ("https://user:pw@cdn.example.com/logo.png", False),
    ("https://www.google.com/s2/favicons?domain=x.com&sz=128", False), ("https://t1.gstatic.com/faviconV2?x", False),
    ("https://singlelabel/logo.png", False), ("", False), (None, False), ("https://cdn.example.com/" + "a" * 1100, False),
])
def test_safe_https(url, ok):
    assert (le.safe_https(url) is not None) is ok


def test_parse_ashby_prefers_the_square_logo_and_keeps_the_website():
    payload = {"data": {"organization": {"name": "Modal", "publicWebsite": "https://modal.com/",
                                         "theme": {"logoSquareImageUrl": "https://cdn.ashby.example/sq.png",
                                                   "logoWordmarkImageUrl": "https://cdn.ashby.example/wm.png"}}}}
    assert le.parse_ashby(payload) == {"logo": "https://cdn.ashby.example/sq.png", "website": "https://modal.com/"}


def test_parse_ashby_falls_back_to_the_wordmark_and_ignores_unusable_data():
    wm = {"data": {"organization": {"publicWebsite": "javascript:x", "theme": {"logoSquareImageUrl": "http://insecure.example/a.png",
                                                                              "logoWordmarkImageUrl": "https://cdn.example/wm.png"}}}}
    assert le.parse_ashby(wm) == {"logo": "https://cdn.example/wm.png", "website": ""}      # insecure square skipped, odd website dropped
    for bad in (None, {}, {"data": None}, {"data": {"organization": None}}, {"data": {"organization": {"theme": {}}}}, "text", 5):
        assert le.parse_ashby(bad) is None


def test_parse_lever_header_logo_then_og_image_and_resolves_relative_urls():
    html = '<html><head><meta property="og:image" content="https://cdn.example/og.png"></head><body><a class="main-header-logo"><img src="/logo.png"></a></body></html>'
    assert le.parse_lever(html, "https://jobs.lever.co/acme") == "https://jobs.lever.co/logo.png"
    assert le.parse_lever('<meta property="og:image" content="https://cdn.example/og.png">', "https://jobs.lever.co/acme") == "https://cdn.example/og.png"
    assert le.parse_lever('<img class="main-header-logo" src="http://insecure.example/a.png">', "https://jobs.lever.co/acme") is None
    assert le.parse_lever("<html></html>", "https://jobs.lever.co/acme") is None and le.parse_lever("", "https://jobs.lever.co/acme") is None


# --- request-time lookup ----------------------------------------------------------------------------

def test_logos_for_returns_only_found_https_logos_by_exact_key(db_session):
    db_session.add_all([
        CompanyLogo(company_key="stripe", status="found", source="ashby", logo_url="https://cdn.example/stripe.png"),
        CompanyLogo(company_key="acme", status="none"),
        CompanyLogo(company_key="insecure", status="found", logo_url="http://cdn.example/x.png"),
        CompanyLogo(company_key="metabase", status="found", logo_url="https://cdn.example/metabase.png"),
    ])
    db_session.commit()
    got = logos.logos_for(db_session, ["Stripe, Inc.", "Acme", "Insecure", "Meta", None, ""])
    assert got == {"stripe": "https://cdn.example/stripe.png"}          # "Meta" does not get Metabase's logo
    assert logos.logos_for(db_session, []) == {} and logos.logos_for(db_session, [None]) == {}


def test_logos_for_is_a_single_query(db_session):
    from sqlalchemy import event

    seen = []
    event.listen(db_session.get_bind(), "before_cursor_execute", lambda *a: seen.append(a[2]))
    logos.logos_for(db_session, [f"Company {i}" for i in range(40)])
    assert len(seen) == 1


def test_to_ui_job_carries_the_logo_or_an_empty_string():
    job = _job("Stripe, Inc.")
    assert jj.to_ui_job(job, logos={"stripe": "https://cdn.example/s.png"})["logo"] == "https://cdn.example/s.png"
    assert jj.to_ui_job(job)["logo"] == "" and jj.to_ui_job(job, logos={"other": "https://x.example/o.png"})["logo"] == ""
    assert jj.to_ui_job(job, detail=False, logos={"stripe": "https://cdn.example/s.png"})["logo"] == "https://cdn.example/s.png"


def test_api_list_and_detail_include_the_logo(client, db_session, supabase_auth):
    a, b = _job("Stripe, Inc."), _job("Nologo Co", title="Other")
    db_session.add_all([a, b, CompanyLogo(company_key="stripe", status="found", source="ashby", logo_url="https://cdn.example/stripe.png")])
    db_session.commit()
    h = supabase_auth.headers("user_a", "a@example.com")
    items = {i["company"]: i for i in client.get("/api/jobs", headers=h).json()["items"]}
    assert items["Stripe, Inc."]["logo"] == "https://cdn.example/stripe.png" and items["Nologo Co"]["logo"] == ""
    detail = client.get(f"/api/jobs/{a.id}", headers=h).json()
    assert detail["logo"] == "https://cdn.example/stripe.png"


# --- the offline batch ------------------------------------------------------------------------------

@pytest.fixture
def net(monkeypatch):
    """Replace the two network fetchers; `calls` records (kind, slug)."""
    state = SimpleNamespace(calls=[], ashby={}, lever={}, fail=set())

    async def fake_ashby(client, slug):
        state.calls.append(("ashby", slug))
        if slug in state.fail:
            raise httpx.ConnectError("boom")
        return state.ashby.get(slug)

    async def fake_lever(client, slug):
        state.calls.append(("lever", slug))
        if slug in state.fail:
            raise httpx.ReadTimeout("slow")
        return state.lever.get(slug)

    monkeypatch.setattr(le, "fetch_ashby", fake_ashby)
    monkeypatch.setattr(le, "fetch_lever", fake_lever)
    return state


def _run(db, **kw):
    return le.run_chunk(db, delay=0, concurrency=2, **kw)


def test_dry_run_looks_but_saves_nothing(db_session, net):
    db_session.add(_job("Modal"))
    db_session.commit()
    net.ashby["modal"] = {"logo": "https://cdn.example/modal.png", "website": "https://modal.com/"}
    out = _run(db_session, apply=False)
    assert out["tried"] == 1 and out["found"] == 1 and out["from_ashby"] == 1
    assert db_session.query(CompanyLogo).count() == 0


def test_apply_saves_the_logo_and_the_employer_is_not_looked_at_again(db_session, net):
    db_session.add(_job("Modal"))
    db_session.commit()
    net.ashby["modal"] = {"logo": "https://cdn.example/modal.png", "website": "https://modal.com/"}
    assert _run(db_session, apply=True)["found"] == 1
    row = db_session.query(CompanyLogo).one()
    assert (row.company_key, row.status, row.source, row.logo_url, row.website) == ("modal", "found", "ashby", "https://cdn.example/modal.png", "https://modal.com/")
    assert _run(db_session, apply=True)["tried"] == 0 and net.calls == [("ashby", "modal")]


def test_lever_is_used_for_lever_boards(db_session, net):
    db_session.add(_job("Palantir", url=LEVER))
    db_session.commit()
    net.lever["palantir"] = {"logo": "https://cdn.example/pal.png", "website": ""}
    out = _run(db_session, apply=True)
    assert out["from_lever"] == 1 and db_session.query(CompanyLogo).one().source == "lever" and net.calls == [("lever", "palantir")]


def test_no_logo_found_is_recorded_as_none_and_not_retried_until_old(db_session, net):
    db_session.add(_job("Modal"))
    db_session.commit()
    assert _run(db_session, apply=True, retry_days=30)["none"] == 1
    assert db_session.query(CompanyLogo).one().status == "none"
    assert _run(db_session, apply=True, retry_days=30)["tried"] == 0
    later = datetime.utcnow() + timedelta(days=31)
    assert _run(db_session, apply=True, retry_days=30, now=later)["tried"] == 1


def test_a_network_error_records_nothing_so_the_next_run_tries_again(db_session, net):
    db_session.add_all([_job("Modal"), _job("Palantir", url=LEVER)])
    db_session.commit()
    net.fail = {"modal", "palantir"}
    out = _run(db_session, apply=True)
    assert out["errors"] == 2 and out["none"] == 0 and db_session.query(CompanyLogo).count() == 0
    net.fail = set()
    net.ashby["modal"] = {"logo": "https://cdn.example/modal.png", "website": ""}
    assert _run(db_session, apply=True)["tried"] == 2


def test_an_existing_logo_is_never_replaced_by_none(db_session, net):
    old = datetime.utcnow() - timedelta(days=400)
    db_session.add_all([_job("Modal"), CompanyLogo(company_key="modal", status="found", source="ashby", logo_url="https://cdn.example/keep.png", checked_at=old)])
    db_session.commit()
    out = _run(db_session, apply=True, refresh_days=180)            # due for a refresh, and Ashby has nothing now
    assert out["none"] == 1
    row = db_session.query(CompanyLogo).one()
    assert row.status == "found" and row.logo_url == "https://cdn.example/keep.png" and row.checked_at > old


def test_employers_with_no_board_and_no_founders_logo_get_none_without_any_request(db_session, net):
    db_session.add(_job("Some Corp", url="https://boards.greenhouse.io/some/jobs/1"))
    db_session.commit()
    out = _run(db_session, apply=True)
    assert out["none"] == 1 and net.calls == [] and db_session.query(CompanyLogo).one().status == "none"


def _founder_company(db, name, logo, website="https://example.com"):
    vc = db.query(VCFirm).first() or VCFirm(name="VC", slug="vc")
    db.add(vc)
    db.flush()
    db.add(PortfolioCompany(vc_firm_id=vc.id, name=name, slug=name.lower().replace(" ", "-"), logo_url=logo, website=website))
    db.commit()


def test_a_founders_logo_is_used_only_for_the_same_exact_name_and_needs_no_request(db_session, net):
    db_session.add_all([_job("Stripe, Inc.", url="https://example.org/j/1"), _job("Meta", url="https://example.org/j/2")])
    db_session.commit()
    _founder_company(db_session, "Stripe", "https://cdn.example/stripe.png")
    _founder_company(db_session, "Metabase", "https://cdn.example/metabase.png")
    out = _run(db_session, apply=True)
    assert out["from_founders"] == 1 and net.calls == []
    rows = {r.company_key: r for r in db_session.query(CompanyLogo)}
    assert rows["stripe"].source == "founders" and rows["stripe"].logo_url == "https://cdn.example/stripe.png"
    assert rows["meta"].status == "none"                                  # "Meta" is not "Metabase"


def test_founders_favicon_service_and_insecure_logos_are_not_used(db_session, net):
    db_session.add_all([_job("Acme", url="https://example.org/j/1"), _job("Globex", url="https://example.org/j/2")])
    db_session.commit()
    _founder_company(db_session, "Acme", "https://www.google.com/s2/favicons?domain=acme.com&sz=128")
    _founder_company(db_session, "Globex", "http://cdn.example/globex.png")
    out = _run(db_session, apply=True)
    assert out["from_founders"] == 0 and out["none"] == 2


def test_busiest_employers_come_first_and_the_limit_is_respected(db_session, net):
    db_session.add_all([_job("Small", url="https://jobs.ashbyhq.com/small/1")] +
                       [_job("Big", url=f"https://jobs.ashbyhq.com/big/{i}", title=f"T{i}") for i in range(3)] +
                       [_job("Mid", url=f"https://jobs.ashbyhq.com/mid/{i}", title=f"T{i}") for i in range(2)])
    db_session.commit()
    out = _run(db_session, apply=True, limit=2)
    assert out["tried"] == 2 and [c[1] for c in net.calls] == ["big", "mid"]


def test_spellings_of_one_employer_count_once(db_session, net):
    db_session.add_all([_job("Modal", title="A"), _job("Modal, Inc.", title="B"), _job("MODAL", title="C")])
    db_session.commit()
    net.ashby["modal"] = {"logo": "https://cdn.example/modal.png", "website": ""}
    assert _run(db_session, apply=True)["tried"] == 1 and db_session.query(CompanyLogo).count() == 1


def test_image_check_accepts_only_a_real_small_image():
    def run(handler):
        async def go():
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
                return await le.image_ok(c, "https://cdn.example/l.png")
        return asyncio.run(go())

    png = httpx.Response(200, content=b"\x89PNG....", headers={"content-type": "image/png"})
    assert run(lambda r: png) is True
    assert run(lambda r: httpx.Response(200, content=b"<html>", headers={"content-type": "text/html"})) is False
    assert run(lambda r: httpx.Response(404, headers={"content-type": "image/png"})) is False
    assert run(lambda r: httpx.Response(302, headers={"location": "https://127.0.0.1/x", "content-type": "image/png"})) is False   # redirects are not followed
    assert run(lambda r: httpx.Response(200, content=b"x" * (le.MAX_IMAGE_BYTES + 1), headers={"content-type": "image/png"})) is False
    assert run(lambda r: httpx.Response(200, content=b"", headers={"content-type": "image/png"})) is False
    # hosts that serve every upload as octet-stream (Lever logos on S3): only if the bytes really are a raster image
    octet = {"content-type": "application/octet-stream"}
    assert run(lambda r: httpx.Response(200, content=b"\x89PNG\r\n\x1a\n" + b"x" * 50, headers=octet)) is True
    assert run(lambda r: httpx.Response(200, content=b"\xff\xd8\xff\xe0" + b"x" * 50, headers=octet)) is True
    assert run(lambda r: httpx.Response(200, content=b"GIF89a" + b"x" * 50, headers=octet)) is True
    assert run(lambda r: httpx.Response(200, content=b"RIFF\x00\x00\x00\x00WEBPVP8 ", headers=octet)) is True
    assert run(lambda r: httpx.Response(200, content=b"<html><script>alert(1)</script>", headers=octet)) is False
    assert run(lambda r: httpx.Response(200, content=b"<svg onload=alert(1)>" + b"x" * 40, headers=octet)) is False   # SVG only with an honest image/svg+xml


def test_fetch_ashby_requires_a_working_image(monkeypatch):
    payload = {"data": {"organization": {"publicWebsite": "https://modal.com/", "theme": {"logoSquareImageUrl": "https://cdn.example/sq.png"}}}}

    def handler(request):
        if request.url.host == "jobs.ashbyhq.com":
            return httpx.Response(200, json=payload)
        return httpx.Response(200, content=b"\x89PNG", headers={"content-type": "image/png"})

    async def go(h):
        async with httpx.AsyncClient(transport=httpx.MockTransport(h)) as c:
            return await le.fetch_ashby(c, "modal")

    assert asyncio.run(go(handler)) == {"logo": "https://cdn.example/sq.png", "website": "https://modal.com/"}
    def broken(request):
        return httpx.Response(200, json=payload) if request.url.host == "jobs.ashbyhq.com" else httpx.Response(404)

    assert asyncio.run(go(broken)) is None
    with pytest.raises(httpx.HTTPStatusError):
        asyncio.run(go(lambda r: httpx.Response(503)))


# --- the opt-in scheduled task ----------------------------------------------------------------------

def _scheduled():
    return {e["task"] for e in tasks.app.conf.beat_schedule.values()}


def test_not_scheduled_unless_a_chunk_size_is_configured():
    assert ("src.tasks.enrich_job_logos" in _scheduled()) == (tasks.settings.job_logo_chunk > 0)
    assert tasks.settings.job_logo_chunk == 0                # the shipped default is off


def test_schedule_is_added_when_a_chunk_size_is_set_and_removed_when_off():
    from src.workers import app as worker_app
    name = "jobify-job-logos"
    try:
        worker_app.schedule_job_logos(SimpleNamespace(job_logo_chunk=20, job_logo_hours_utc="4,16"))
        entry = tasks.app.conf.beat_schedule[name]
        assert entry["task"] == "src.tasks.enrich_job_logos" and entry["schedule"].hour == {4, 16} and entry["schedule"].minute == {10}
        worker_app.schedule_job_logos(SimpleNamespace(job_logo_chunk=0, job_logo_hours_utc="4,16"))
        assert name not in tasks.app.conf.beat_schedule
    finally:
        worker_app.schedule_job_logos()


def test_task_runs_one_chunk_returns_counts_and_never_raises(monkeypatch):
    from src.jobify.jobs import logo_enrich

    seen = {}
    monkeypatch.setattr(logo_enrich, "run_chunk", lambda db, **kw: seen.update(kw) or {"tried": 5, "found": 2, "none": 2, "errors": 1,
                                                                                         "from_founders": 1, "from_ashby": 1, "from_lever": 0, "examples": []})
    assert tasks.enrich_job_logos(5) == {"tried": 5, "found": 2, "none": 2, "errors": 1, "from_founders": 1, "from_ashby": 1, "from_lever": 0}
    assert seen["limit"] == 5 and seen["apply"] is True
    assert tasks.enrich_job_logos(0) == {"tried": 0}

    def boom(db, **kw):
        raise RuntimeError("db down")
    monkeypatch.setattr(logo_enrich, "run_chunk", boom)
    assert tasks.enrich_job_logos(5) == {"tried": 0, "failed": 1}


def test_the_api_modules_do_not_import_the_batch_or_its_heavy_dependencies():
    import subprocess
    import sys

    code = ("import sys; import src.jobify.jobs.service, src.jobify.jobs.router, src.jobify.jobs.logos; "
            "bad = [m for m in ('src.jobify.jobs.logo_enrich', 'bs4') if m in sys.modules]; print(bad); sys.exit(1 if bad else 0)")
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
