"""Daily employer-board sweep (src/job_sources/ats_sweep.py): store every listed role, expire what a board stopped listing,
reopen what it lists again, and change nothing for a board that failed or answered suspiciously empty."""

from datetime import datetime

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src import tasks
from src.job_sources import ats_sweep
from src.models import Base, Job

NOW = datetime(2026, 11, 23, 1, 0)


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()
    engine.dispose()


def _row(title, company="Acme", n=1):
    return {"title": title, "company": company, "location": "Bengaluru, India", "url": f"https://boards.example/{company}/{n}",
            "description": "Build things.", "posted_date": "2026-11-20", "source": "greenhouse"}


def _boards(monkeypatch, answers):
    """answers: slug -> (ok, rows) for the greenhouse platform only."""
    monkeypatch.setattr(ats_sweep, "companies", lambda p: {s: s.title() for s in answers} if p == "greenhouse" else {})

    async def fake(platform, slug, name):
        return answers[slug]
    monkeypatch.setattr(ats_sweep, "fetch_board", fake)


def _open(db, company):
    return sorted(j.title for j in db.query(Job).filter(Job.company == company, Job.expired_at.is_(None)))


def test_stores_every_listed_role_then_expires_and_reopens(db, monkeypatch):
    _boards(monkeypatch, {"acme": (True, [_row("Engineer", n=1), _row("Recruiter", n=2), _row("Sales Lead", n=3)])})
    first = ats_sweep.sweep(db, ["greenhouse"], now=NOW)["greenhouse"]
    assert (first["answered"], first["listed"], first["new"], first["expired"]) == (1, 3, 3, 0)
    assert _open(db, "Acme") == ["Engineer", "Recruiter", "Sales Lead"]          # every role, not only searched titles

    _boards(monkeypatch, {"acme": (True, [_row("Engineer", n=1)])})              # two roles closed
    second = ats_sweep.sweep(db, ["greenhouse"], now=NOW)["greenhouse"]
    assert (second["new"], second["expired"]) == (0, 2)
    assert _open(db, "Acme") == ["Engineer"]
    assert db.query(Job).filter(Job.expired_at == NOW).count() == 2

    _boards(monkeypatch, {"acme": (True, [_row("Engineer", n=1), _row("Recruiter", n=2)])})   # one listed again
    third = ats_sweep.sweep(db, ["greenhouse"], now=NOW)["greenhouse"]
    assert (third["new"], third["reopened"]) == (0, 1)
    assert _open(db, "Acme") == ["Engineer", "Recruiter"]


def test_a_failed_board_and_other_companies_and_sources_are_untouched(db, monkeypatch):
    _boards(monkeypatch, {"acme": (True, [_row("Engineer", n=1)]), "globex": (True, [_row("Analyst", "Globex", 1)])})
    ats_sweep.sweep(db, ["greenhouse"], now=NOW)
    db.add(Job(job_id="jooble:1", title="Engineer", company="Acme", source="jooble", url="https://x.example/1"))
    db.commit()
    _boards(monkeypatch, {"acme": (False, []), "globex": (True, [])})             # acme failed; globex now empty
    out = ats_sweep.sweep(db, ["greenhouse"], now=NOW)["greenhouse"]
    assert (out["failed"], out["answered"], out["expired"]) == (1, 1, 1)
    assert _open(db, "Acme") == ["Engineer", "Engineer"]                        # its board failed: nothing changed
    assert _open(db, "Globex") == []                                            # an answered empty board: role closed
    assert db.query(Job).filter_by(job_id="jooble:1").one().expired_at is None   # other sources are never touched


def test_an_empty_answer_from_a_big_board_is_ignored_as_a_glitch(db, monkeypatch):
    rows = [_row(f"Role {i}", n=i) for i in range(ats_sweep.EMPTY_GUARD)]
    _boards(monkeypatch, {"acme": (True, rows)})
    ats_sweep.sweep(db, ["greenhouse"], now=NOW)
    _boards(monkeypatch, {"acme": (True, [])})
    out = ats_sweep.sweep(db, ["greenhouse"], now=NOW)["greenhouse"]
    assert (out["guarded"], out["expired"]) == (1, 0)
    assert len(_open(db, "Acme")) == ats_sweep.EMPTY_GUARD


def test_a_dry_run_reports_without_writing(db, monkeypatch):
    _boards(monkeypatch, {"acme": (True, [_row("Engineer", n=1), _row("Recruiter", n=2)])})
    ats_sweep.sweep(db, ["greenhouse"], now=NOW)
    _boards(monkeypatch, {"acme": (True, [_row("Engineer", n=1), _row("Designer", n=4)])})
    out = ats_sweep.sweep(db, ["greenhouse"], apply=False, now=NOW)["greenhouse"]
    assert (out["new"], out["expired"]) == (1, 1)
    assert _open(db, "Acme") == ["Engineer", "Recruiter"]                       # nothing written


def test_the_sweep_is_scheduled_daily_and_can_be_switched_off(monkeypatch):
    from types import SimpleNamespace

    from src.workers import app as worker_app

    entry = tasks.app.conf.beat_schedule.get("jobify-ats-board-sweep")
    assert entry and entry["task"] == "src.tasks.sweep_ats_boards"
    worker_app.schedule_ats_sweep(SimpleNamespace(ats_sweep_hours_utc=""))
    assert "jobify-ats-board-sweep" not in tasks.app.conf.beat_schedule
    worker_app.schedule_ats_sweep(SimpleNamespace(ats_sweep_hours_utc="1"))      # restore for other tests
    assert "jobify-ats-board-sweep" in tasks.app.conf.beat_schedule


def test_every_configured_board_slug_is_unique_per_platform():
    for platform in ats_sweep.PLATFORMS:
        slugs = list(ats_sweep.companies(platform))
        assert slugs and len(slugs) == len({s.lower() for s in slugs}), platform


@pytest.mark.asyncio
async def test_incomplete_greenhouse_response_cannot_expire_stored_roles(monkeypatch):
    import httpx

    from src.job_sources.sources import _http

    def response(_request):
        return httpx.Response(200, json={
            "jobs": [{"title": "Nurse", "location": {"name": "Mumbai, India"}}],
            "meta": {"total": 3},
        })

    monkeypatch.setattr(_http, "TRANSPORT", httpx.MockTransport(response))
    complete, rows = await ats_sweep.fetch_board("greenhouse", "example", "Example")
    assert not complete
    assert len(rows) == 1
