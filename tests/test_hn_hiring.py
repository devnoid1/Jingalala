"""Hacker News "Who is hiring?" sweep (src/job_sources/hn_hiring.py): header parsing, one job per listed role, filled posts
skipped, monthly reposts kept once, and the sync (store new, expire gone, change nothing on a glitch)."""

from datetime import datetime

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src import tasks
from src.job_sources import hn_hiring as hn
from src.models import Base, Job

NOW = datetime(2026, 11, 25, 3, 20)


@pytest.mark.parametrize(("header", "company", "title", "location", "mode", "site"), [
    ("Simple Analytics | DevOps Engineer | REMOTE (worldwide) | Full-time | €5,000/month | https://simpleanalytics.com",
     "Simple Analytics", "DevOps Engineer", "REMOTE (worldwide)", "remote", "https://simpleanalytics.com"),
    ("MixRank (YC S11) | Software Engineers | 100% Remote (Global) | Full-Time", "MixRank", "Software Engineers",
     "100% Remote (Global)", "remote", None),
    ("CoVar | Durham, NC and McLean, VA | https://covar.com/ | Full-time | HYBRID (3 days in office per week)",
     "CoVar", "Open roles", "Durham, NC and McLean, VA", "hybrid", "https://covar.com/"),
    ("Kraus Hamdani Aerospace | Software Engineer | REMOTE (US) or ONSITE in Reno, NV", "Kraus Hamdani Aerospace",
     "Software Engineer", "REMOTE (US) or ONSITE in Reno, NV", "hybrid", None),
    ("Don't Use This Code: https://dutc.io | Senior Tech Lead | Fully Remote (US-only)", "Don't Use This Code",
     "Senior Tech Lead", "Fully Remote (US-only)", "remote", None),
    ("Starbridge | Senior Product Engineer | NYC | Full-time | starbridge.ai", "Starbridge", "Senior Product Engineer",
     "NYC", None, "https://starbridge.ai"),
])
def test_header_fields_in_any_order(header, company, title, location, mode, site):
    h = hn.parse_header(header)
    assert (h["company"], h["title"], h["location"], h["mode"], h["website"]) == (company, title, location, mode, site)


@pytest.mark.parametrize("header", ["just text, no fields", "UPDATE | we are done", "We are hiring | engineers"])
def test_not_a_job_header(header):
    assert hn.parse_header(header) is None


@pytest.mark.parametrize(("raw", "clean"), [
    ("Director of Partnerships, $160", "Director of Partnerships"),
    ("Forward Deployed Engineer ($148K", "Forward Deployed Engineer"),
    ("++ iOS Engineer [Tech Stack", "iOS Engineer"),
    ("Staff Full-Stack Engineer (Next.js, Medusa), €140k", "Staff Full-Stack Engineer (Next.js, Medusa)"),
])
def test_tidy_role(raw, clean):
    assert hn.tidy_role(raw) == clean


def post(cid, text, created="2026-11-02T16:00:00Z"):
    return {"id": cid, "created_at": created, "text": text}


MULTI = """Fly.io | REMOTE (multiple countries) | Full time | $190k USD + equity

Hey folks, Fly.io is a developer-focused public cloud. We are currently hiring:
- Networking Engineer: Proxy and Corrosion - https://fly.io/jobs/networking
- Infrastructure Operations Engineer - https://fly.io/jobs/infra-ops
- All open roles: https://fly.io/jobs
Email jobs@fly.io"""


def test_one_job_per_role_listed_in_the_body():
    rows = hn.parse_post(post(7, ""), MULTI, "Ask HN: Who is hiring? (November 2026)")
    assert [r["title"] for r in rows] == ["Networking Engineer", "Infrastructure Operations Engineer"]
    assert [r["job_id"] for r in rows] == ["hn_whoishiring:7:0", "hn_whoishiring:7:1"]
    assert all(r["company"] == "Fly.io" and r["work_mode"] == "remote" and r["url"].endswith("item?id=7") for r in rows)
    assert rows[0]["tags"] == ["Who is hiring? (November 2026)"]


def test_a_post_whose_roles_are_filled_is_skipped():
    assert hn.parse_post(post(8, ""), "Acme | Engineer | Remote\nUPDATE: we're no longer taking applications.") == []
    assert hn.parse_post(post(9, ""), "") == []


def test_a_monthly_repost_is_kept_once_newest_first():
    rows = (hn.parse_post(post(20, ""), "Acme | Backend Engineer | Remote")
            + hn.parse_post(post(10, "", "2026-10-01T16:00:00Z"), "Acme | Backend Engineer | Remote"))
    assert [r.job_id for r in hn.records(rows)] == ["hn_whoishiring:20"]


# ── the sweep ────────────────────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()
    engine.dispose()


def fetched(n, ok=True, start=0):
    rows = [r for i in range(start, start + n) for r in hn.parse_post(post(i, ""), f"Co{i} | Engineer | Remote")]
    return lambda coro: (coro.close(), (ok, rows, 3))[1]


def open_ids(db):
    return {j.job_id for j in db.query(Job).filter(Job.expired_at.is_(None))}


def test_sweep_stores_expires_and_reopens(db, monkeypatch):
    monkeypatch.setattr(hn, "EXPIRE_FLOOR", 3)
    first = hn.sweep(db, now=NOW, runner=fetched(5))
    assert (first["posts"], first["new"], first["expired"]) == (5, 5, 0)
    second = hn.sweep(db, now=NOW, runner=fetched(4, start=1))         # post 0 deleted / aged out
    assert (second["new"], second["expired"]) == (0, 1) and "hn_whoishiring:0" not in open_ids(db)
    third = hn.sweep(db, now=NOW, runner=fetched(5))
    assert third["reopened"] == 1 and "hn_whoishiring:0" in open_ids(db)


def test_a_thin_or_failed_answer_expires_nothing(db, monkeypatch):
    monkeypatch.setattr(hn, "EXPIRE_FLOOR", 3)
    hn.sweep(db, now=NOW, runner=fetched(5))
    assert hn.sweep(db, now=NOW, runner=fetched(2))["guarded"] == 1      # below the floor
    assert hn.sweep(db, now=NOW, runner=fetched(5, ok=False, start=10))["expired"] == 0   # a thread failed
    assert len(open_ids(db)) == 10


def test_dry_run_writes_nothing(db, monkeypatch):
    monkeypatch.setattr(hn, "EXPIRE_FLOOR", 3)
    assert hn.sweep(db, apply=False, now=NOW, runner=fetched(5))["new"] == 5
    assert db.query(Job).count() == 0


def test_only_hn_rows_are_expired(db, monkeypatch):
    monkeypatch.setattr(hn, "EXPIRE_FLOOR", 1)
    db.add(Job(job_id="greenhouse:x", title="Engineer", company="Other", source="greenhouse", url="https://x"))
    db.commit()
    hn.sweep(db, now=NOW, runner=fetched(2))
    assert "greenhouse:x" in open_ids(db)


def test_the_task_is_registered_and_scheduled():
    from src.workers.app import app

    assert "src.tasks.sweep_hn_hiring" in app.tasks
    assert app.conf.beat_schedule["jobify-hn-hiring-sweep"]["task"] == "src.tasks.sweep_hn_hiring"
    assert tasks.sweep_hn_hiring.name == "src.tasks.sweep_hn_hiring"
