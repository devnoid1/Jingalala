"""Role-driven catalog queries and the bounded fresh-jobs trigger for new users (src/services/catalog_fetch.py)."""
import json
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.config import settings
from src.database import get_db
from src.models import Base, CandidateProfile, CatalogRefreshRun
from src.services import catalog_fetch, task_dispatch


class FakeRedis:
    """Just enough of redis-py for SET NX EX, shared by every 'process' in a test."""

    def __init__(self):
        self.keys = {}

    def set(self, key, value, nx=False, ex=None):
        if nx and key in self.keys:
            return None
        self.keys[key] = (value, ex)
        return True


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()
    engine.dispose()


@pytest.fixture
def redis(monkeypatch):
    r = FakeRedis()
    monkeypatch.setattr(catalog_fetch, "_redis", lambda: r)
    return r


@pytest.fixture
def sent(monkeypatch):
    calls = []
    monkeypatch.setattr(task_dispatch, "send", lambda name, args=(), **kw: calls.append((name, list(args))) or True)
    monkeypatch.setattr(settings, "ondemand_fetch_enabled", True)
    monkeypatch.setattr(settings, "ondemand_max_queries", 5)
    return calls


def _profile(db, n, roles):
    db.add(CandidateProfile(user_identifier=f"u{n}", full_name=f"U{n}", email=f"u{n}@example.com",
                            target_roles=roles if isinstance(roles, str) else json.dumps(roles)))
    db.commit()


# ----------------------------------------------------------------------------- role handling

@pytest.mark.parametrize("raw,ok", [
    ("Data Engineer", True), ("C++ Developer", True), ("Node.js Engineer", True), ("UI/UX Designer", True),
    ("  Data   Engineer ", True), ("QA", False), ("a", False), ("x" * 61, False),
    ("<script>alert(1)</script>", False), ("Engineer'; DROP TABLE jobs;--", False), ("12345", False), ("", False), (None, False),
])
def test_clean_role(raw, ok):
    assert (catalog_fetch.clean_role(raw) is not None) is ok


def test_clean_role_collapses_whitespace():
    assert catalog_fetch.clean_role("  Data   Engineer ") == "Data Engineer"


def test_top_profile_roles_ranks_dedupes_and_caps(db):
    _profile(db, 1, ["Data Engineer", "Backend Developer"])
    _profile(db, 2, ["data engineer", "Product Manager"])
    _profile(db, 3, ["Data Engineer", "Data Engineer", "Backend Developer"])   # a repeat inside one profile is one vote
    _profile(db, 4, ["Product Manager"])
    _profile(db, 5, ["DevOps Engineer"])
    top = catalog_fetch.top_profile_roles(db, limit=3)
    assert top == ["Data Engineer", "Backend Developer", "Product Manager"]    # 3 / 2 / 2 votes, ties alphabetical
    assert catalog_fetch.top_profile_roles(db, limit=1) == ["Data Engineer"]
    assert catalog_fetch.top_profile_roles(db, limit=0) == []


def test_top_profile_roles_ignores_junk_and_bad_json(db):
    _profile(db, 1, "not json at all")
    _profile(db, 2, '{"not": "a list"}')
    _profile(db, 3, ["<script>", "x", "Data Engineer", 42])
    assert catalog_fetch.top_profile_roles(db, limit=10) == ["Data Engineer"]


def test_top_profile_roles_uses_the_most_common_spelling(db):
    _profile(db, 1, ["Data engineer"])
    _profile(db, 2, ["Data Engineer"])
    _profile(db, 3, ["Data Engineer"])
    assert catalog_fetch.top_profile_roles(db) == ["Data Engineer"]


def test_merge_queries_keeps_configured_first_dedupes_and_caps():
    merged = catalog_fetch.merge_queries(["Software Engineer", "Data Engineer"], ["data engineer", "QA Engineer", "Designer"], cap=3)
    assert merged == ["Software Engineer", "Data Engineer", "QA Engineer"]


# ----------------------------------------------------------------------------- the trigger

def test_signup_without_roles_seeds_a_never_refreshed_catalog_once(db, redis, sent):
    out = catalog_fetch.request_fetch(db, user_id=1, reason="signup")
    assert out == {"queued": 1, "refresh": True}
    assert sent == [("src.tasks.refresh_job_catalog", [])]

    # the same user again, and another user in the same window: nothing more is queued
    assert catalog_fetch.request_fetch(db, user_id=1, reason="signup")["skipped"] == "user-limited"
    assert catalog_fetch.request_fetch(db, user_id=2, reason="signup")["skipped"] == "catalog-fresh"
    assert len(sent) == 1


def test_signup_does_not_refresh_a_catalog_that_just_ran(db, redis, sent):
    db.add(CatalogRefreshRun(status="ok", started_at=datetime.utcnow() - timedelta(hours=1), queries="[]"))
    db.commit()
    assert catalog_fetch.request_fetch(db, user_id=7, reason="signup")["skipped"] == "catalog-fresh"
    assert sent == []


def test_new_roles_queue_one_on_demand_search_each(db, redis, sent):
    out = catalog_fetch.request_fetch(db, user_id=1, roles=["Data Engineer", "ML Engineer"], reason="roles")
    assert out["queued"] == 2
    assert sent == [("src.tasks.scrape_catalog_query", ["Data Engineer", True]),
                    ("src.tasks.scrape_catalog_query", ["ML Engineer", True])]       # True = on-demand (free sources only)


def test_a_query_is_searched_once_per_window_no_matter_how_many_users(db, redis, sent):
    for uid in range(1, 51):                                                          # fifty people want "Data Engineer"
        catalog_fetch.request_fetch(db, user_id=uid, roles=["Data Engineer"], reason="roles")
    assert [c for c in sent if c[1][0] == "Data Engineer"] == [("src.tasks.scrape_catalog_query", ["Data Engineer", True])]


def test_the_scheduled_refresh_marks_queries_fresh_so_users_dont_repeat_them(db, redis, sent):
    catalog_fetch.mark_fresh(["Data Engineer"])
    assert catalog_fetch.request_fetch(db, user_id=1, roles=["Data Engineer"], reason="roles")["queued"] == 0
    assert sent == []


def test_one_user_cannot_trigger_repeatedly(db, redis, sent):
    assert catalog_fetch.request_fetch(db, user_id=1, roles=["A Role One"], reason="roles")["queued"] == 1
    again = catalog_fetch.request_fetch(db, user_id=1, roles=["Another Role"], reason="roles")
    assert again["skipped"] == "user-limited" and len(sent) == 1


def test_a_trigger_is_capped_and_junk_roles_are_dropped(db, redis, sent, monkeypatch):
    monkeypatch.setattr(settings, "ondemand_max_queries", 2)
    roles = ["<script>", "Role One", "Role Two", "Role Three", "x"]
    out = catalog_fetch.request_fetch(db, user_id=1, roles=roles, reason="roles")
    assert out["queries"] == ["Role One", "Role Two"] and out["queued"] == 2


def test_disabled_flag_does_nothing(db, redis, sent, monkeypatch):
    monkeypatch.setattr(settings, "ondemand_fetch_enabled", False)
    assert catalog_fetch.request_fetch(db, user_id=1, roles=["Data Engineer"], reason="roles")["skipped"] == "disabled"
    assert sent == [] and redis.keys == {}


def test_redis_down_fails_closed_without_raising(db, sent, monkeypatch):
    def boom():
        raise ConnectionError("redis is down")

    monkeypatch.setattr(catalog_fetch, "_redis", boom)
    out = catalog_fetch.request_fetch(db, user_id=1, roles=["Data Engineer"], reason="roles")
    assert out["queued"] == 0 and sent == []


def test_a_broker_failure_never_breaks_the_caller(db, redis, monkeypatch):
    monkeypatch.setattr(settings, "ondemand_fetch_enabled", True)

    def explode(*a, **k):
        raise RuntimeError("broker unreachable")

    monkeypatch.setattr(task_dispatch, "_producer", explode)
    out = catalog_fetch.request_fetch(db, user_id=1, roles=["Data Engineer"], reason="roles")
    assert out["queued"] == 0                                   # send() swallowed it; no exception reached us


# ----------------------------------------------------------------------------- worker side

def test_scheduled_refresh_adds_role_driven_queries_and_marks_them_fresh(monkeypatch):
    import src.tasks as tasks
    from src.workers import catalog as catalog_worker
    from src.config import settings as _settings

    monkeypatch.setattr(_settings, "catalog_niche_queries_per_run", 0)     # niches: tests/test_job_niches.py

    captured = {}

    class FakeResult:
        id = "r1"

    def fake_chord(sigs):
        captured["sigs"] = [s.args[0] for s in sigs]
        return lambda callback: FakeResult()

    monkeypatch.setattr(catalog_worker, "chord", fake_chord)      # the refresh lives in src/workers/catalog.py
    monkeypatch.setattr(settings, "catalog_queries", "Software Engineer,Data Engineer")
    monkeypatch.setattr(catalog_fetch, "top_profile_roles", lambda db, limit=None: ["data engineer", "Quantum Plumber"])
    fresh = []
    monkeypatch.setattr(catalog_fetch, "mark_fresh", lambda qs: fresh.extend(qs))

    tasks.refresh_job_catalog()
    assert captured["sigs"] == ["Software Engineer", "Data Engineer", "Quantum Plumber"]   # configured first, role dedupe is case-insensitive
    assert fresh == captured["sigs"]


def test_on_demand_search_skips_pay_per_use_sources(monkeypatch):
    import src.job_sources as job_sources
    import src.job_sources.registry as registry
    import src.tasks as tasks

    class Src:
        def __init__(self, name):
            self.name = name

    monkeypatch.setattr(registry, "enabled_sources", lambda *a, **k: [Src("adzuna"), Src("theirstack"), Src("jsearch"), Src("greenhouse")])
    seen = {}

    async def fake_fetch_and_store(db, query, sources=None):
        seen["sources"] = None if sources is None else [s.name for s in sources]
        return 0, None

    monkeypatch.setattr(job_sources, "fetch_and_store", fake_fetch_and_store)

    tasks._scrape("Data Engineer", ondemand=True)
    assert seen["sources"] == ["adzuna", "greenhouse"]          # theirstack/jsearch are billed per use: scheduled refresh only
    tasks._scrape("Data Engineer")
    assert seen["sources"] is None                              # scheduled refresh = every enabled source


# ----------------------------------------------------------------------------- API hooks

@pytest.fixture
def client(db, supabase_auth):
    from main import app

    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.pop(get_db, None)


def test_profile_save_triggers_only_for_newly_added_roles(client, supabase_auth, monkeypatch):
    calls = []
    monkeypatch.setattr(catalog_fetch, "request_fetch", lambda db, **kw: calls.append(kw) or {})
    h = supabase_auth.headers("user_roles", "roles@example.com")
    role_calls = lambda: [c["roles"] for c in calls if c["reason"] == "roles"]   # the first request also records a "signup" call

    client.put("/api/me/profile", headers=h, json={"skills": ["python"], "targetRoles": ["Data Engineer"]})
    assert role_calls() == [["Data Engineer"]]

    client.put("/api/me/profile", headers=h, json={"skills": ["python", "sql"], "targetRoles": ["data engineer"]})
    assert role_calls() == [["Data Engineer"]]                   # same role (case-insensitive): no new fetch

    client.put("/api/me/profile", headers=h, json={"skills": ["python"], "targetRoles": ["Data Engineer", "ML Engineer"]})
    assert role_calls()[-1] == ["ML Engineer"]                   # only the new one
    client.put("/api/me/profile", headers=h, json={"skills": ["python"], "targetRoles": []})
    assert len(role_calls()) == 2                                # clearing roles never fetches


def test_a_failing_trigger_does_not_fail_the_profile_save(client, supabase_auth, monkeypatch):
    # request_fetch itself never raises; even if the module import path breaks, saving must still work.
    monkeypatch.setattr(catalog_fetch, "request_fetch", lambda db, **kw: {"queued": 0, "error": "X"})
    res = client.put("/api/me/profile", headers=supabase_auth.headers("user_ok", "ok@example.com"),
                     json={"skills": ["python"], "targetRoles": ["Data Engineer"]})
    assert res.status_code == 200 and res.json()["targetRoles"] == ["Data Engineer"]


def test_first_request_of_a_new_user_triggers_the_signup_fetch_exactly_once(client, supabase_auth, monkeypatch):
    calls = []
    monkeypatch.setattr(catalog_fetch, "request_fetch", lambda db, **kw: calls.append(kw) or {})
    h = supabase_auth.headers("user_brand_new", "brandnew@example.com")
    assert client.get("/api/me", headers=h).status_code == 200
    assert client.get("/api/me", headers=h).status_code == 200
    assert [c["reason"] for c in calls] == ["signup"]            # provisioned once, not on every request


@pytest.mark.parametrize("raw,ok", [
    ("jnhvm", False), ("vjmhbj", False), ("vjhkhb", False), ("jhbm", False),       # keyboard mash saved as roles in production
    ("SRE", True), ("HTML Developer", True), ("Rhythm Analyst", True), ("CTO", True), ("C++ Developer", True),
])
def test_clean_role_drops_keyboard_mash_but_keeps_acronyms(raw, ok):
    assert (catalog_fetch.clean_role(raw) is not None) is ok
