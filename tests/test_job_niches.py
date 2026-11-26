"""Job niches beyond software engineering: what the catalog searches, how it rotates, and that paid sources are skipped."""
import asyncio
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src import tasks
from src.config import settings
from src.database import get_db
from src.job_sources import niches
from src.models import Base, CatalogRefreshRun, User
from src.workers import catalog as catalog_worker


@pytest.fixture(autouse=True)
def run_db(monkeypatch):
    import src.database

    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr(src.database, "SessionLocal", factory)
    yield factory
    engine.dispose()


class FakeChord:
    def __init__(self):
        self.header, self.callback = [], None

    def __call__(self, header):
        self.header = list(header)

        def run(callback):
            self.callback = callback
            return type("R", (), {"id": "chord-id"})()
        return run


# ── the list ──────────────────────────────────────────────────────────────────────────────────────────────

def test_the_niches_cover_what_was_asked_for():
    titles = {t.lower() for t in niches.all_queries()}
    for wanted in ("product owner", "product manager", "vice president", "ai engineer", "ui ux designer", "account executive",
                   "marketing manager", "operations manager", "customer support specialist", "call center representative",
                   "cybersecurity engineer", "devops engineer", "llmops engineer", "mlops engineer",
                   "forward deployed engineer", "solutions architect", "registered nurse", "medical assistant",
                   "teacher", "school administrator", "store manager", "restaurant manager", "warehouse associate",
                   "supply chain manager", "executive assistant", "payroll specialist", "real estate agent",
                   "paralegal", "maintenance technician"):
        assert wanted in titles, wanted
    assert len(titles) == len(niches.all_queries())                    # no duplicates
    assert all(0 < len(t) <= 40 for t in niches.all_queries())       # short job-board titles


def test_the_rotation_covers_every_title_within_a_few_windows_and_is_deterministic():
    count, everything = 24, set(niches.all_queries())
    start = datetime(2026, 11, 20, 2, 30, tzinfo=UTC)
    seen = set()
    windows = -(-len(everything) // count)                            # ceil
    for i in range(windows):
        part = niches.rotating_slice(count, start + timedelta(hours=12 * i))
        assert len(part) == count and len(set(part)) == count
        seen |= set(part)
    assert seen == everything
    assert niches.rotating_slice(count, start) == niches.rotating_slice(count, start + timedelta(hours=1))   # same window
    assert niches.rotating_slice(0, start) == [] and niches.rotating_slice(10_000, start) == niches.all_queries()


# ── the scheduled refresh ─────────────────────────────────────────────────────────────────────────────────

def test_the_refresh_adds_a_niche_slice_that_skips_paid_sources(monkeypatch, run_db):
    monkeypatch.setattr(settings, "catalog_queries", "Senior Python Engineer,Product Manager")
    monkeypatch.setattr(settings, "catalog_niche_queries_per_run", 24)
    monkeypatch.setattr(catalog_worker, "_niche_slice", lambda already: [q for q in ["Product Manager", "Telecaller", "SOC Analyst"]
                                                                           if q.lower() not in {a.lower() for a in already}])
    fake = FakeChord()
    monkeypatch.setattr(catalog_worker, "chord", fake)
    assert tasks.refresh_job_catalog() == "chord-id"
    calls = [(s.args[0], s.args[1] if len(s.args) > 1 else False) for s in fake.header]
    assert calls[:2] == [("Senior Python Engineer", False), ("Product Manager", False)]   # configured: every source
    assert calls[2:] == [("Telecaller", True), ("SOC Analyst", True)]                     # niches: free sources only, no repeat
    with run_db() as db:
        assert db.query(CatalogRefreshRun).one().queries == 4


def test_the_real_slice_never_repeats_a_configured_query(monkeypatch):
    monkeypatch.setattr(settings, "catalog_niche_queries_per_run", 200)
    out = catalog_worker._niche_slice(["product manager", "AI Engineer"])
    assert "Product Manager" not in out and "AI Engineer" not in out and len(out) == len(niches.all_queries()) - 2


def test_niches_can_be_switched_off(monkeypatch):
    monkeypatch.setattr(settings, "catalog_niche_queries_per_run", 0)
    assert catalog_worker._niche_slice([]) == []


def test_a_niche_search_skips_the_pay_per_use_sources(monkeypatch):
    used = {}

    async def fake_fetch_and_store(db, query, sources):
        used["names"] = {s.name for s in sources}
        return 0, None

    monkeypatch.setattr("src.job_sources.fetch_and_store", fake_fetch_and_store)
    assert catalog_worker.scrape_catalog_query("Telecaller", True)["error"] is None
    paid = {n.strip() for n in settings.ondemand_exclude_sources.split(",")}
    assert used["names"] and not (used["names"] & paid)


def test_the_backfill_searches_every_niche_once_with_free_sources(monkeypatch, run_db):
    fake = FakeChord()
    monkeypatch.setattr(catalog_worker, "chord", fake)
    assert tasks.backfill_catalog_niches() == "chord-id"
    assert [s.args for s in fake.header] == [(q, True) for q in niches.all_queries()]
    assert fake.callback.task == "src.tasks.catalog_refresh_done"
    with run_db() as db:
        assert db.query(CatalogRefreshRun).one().queries == len(niches.all_queries())


# ── the admin trigger ─────────────────────────────────────────────────────────────────────────────────────

def call(app, method, path, **kw):
    async def go():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
            return await c.request(method, path, **kw)
    return asyncio.run(go())


def test_only_an_admin_can_queue_the_backfill(monkeypatch, run_db, supabase_auth):
    from src.api.customer_app import app
    from src.services import task_dispatch

    sent = []
    monkeypatch.setattr(task_dispatch, "send", lambda name, args=(), **kw: sent.append(name) or True)
    db = run_db()
    app.dependency_overrides[get_db] = lambda: db
    try:
        assert call(app, "POST", "/api/admin/catalog-niches").status_code == 401
        h = supabase_auth.headers("user_niche", "niche@example.com")
        assert call(app, "POST", "/api/admin/catalog-niches", headers=h).status_code == 403
        db.query(User).filter(User.email == "niche@example.com").update({"is_superuser": True})
        db.commit()
        r = call(app, "POST", "/api/admin/catalog-niches", headers=h)
        assert r.status_code == 200 and r.json() == {"queued": True, "queries": len(niches.all_queries())}
        assert sent == ["src.tasks.backfill_catalog_niches"]
        monkeypatch.setattr(task_dispatch, "send", lambda *a, **k: False)
        assert call(app, "POST", "/api/admin/catalog-niches", headers=h).status_code == 503
    finally:
        app.dependency_overrides.pop(get_db, None)
        db.close()
