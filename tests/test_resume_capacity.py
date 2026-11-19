"""Load protection for paid resume runs: admission control (503 BUSY before charging), queue info, queue routing,
and the provider circuit breaker."""
import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.config import settings
from src.jobify.chat import providers as prov
from src.jobify.chat.breaker import CircuitBreaker
from src.jobify.resume import capacity
from src.jobify.resume import studio as rs
from src.jobify.resume.tailoring import llm as llm_mod
from src.models import Base, Job, ResumeTask, User
from src.services import catalog_fetch, task_dispatch


PROFILE = {
    "basics": {"name": "Jane Doe", "headline": "Backend engineer", "city": "Pune", "country": "India", "email": "jane@example.com"},
    "skills": [{"id": "s1", "name": "Python"}],
    "experience": [{"id": "e1", "role": "Backend Engineer", "company": "Northwind", "start": "Jan 2020", "current": True,
                    "bullets": ["Cut API latency by 40%"], "skill_ids": ["s1"]}],
}


def now():
    return datetime.now(UTC).replace(tzinfo=None)


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    s = sessionmaker(bind=engine)()
    yield s
    s.close()
    engine.dispose()


@pytest.fixture
def sent(monkeypatch):
    calls = []
    monkeypatch.setattr(task_dispatch, "send", lambda name, args=(), **kw: calls.append((name, list(args), kw)) or True)
    monkeypatch.setattr(catalog_fetch, "request_fetch", lambda db, **kw: {})
    monkeypatch.setattr(llm_mod, "llm_configured", lambda: True)
    return calls


def make_user(db, credits=100):
    u = User(email=f"u-{uuid.uuid4().hex[:8]}@example.com", hashed_password="x", credits_balance=credits, is_active=True)
    db.add(u)
    db.commit()
    return u


def make_job(db):
    j = Job(job_id=f"j-{uuid.uuid4().hex}", title="Backend Engineer", company="Initech", description="Python", url="https://x")
    db.add(j)
    db.commit()
    return j


def add_task(db, status="queued", age_s=0, run_s=None, kind="tailor", user=None):
    created = now() - timedelta(seconds=age_s)
    t = ResumeTask(user_id=(user or make_user(db)).id, kind=kind, status=status, created_at=created)
    if status in ("running", "done"):
        t.started_at = created
    if status == "done":
        t.finished_at = created + timedelta(seconds=run_s or 60)
    db.add(t)
    db.commit()
    return t


def code_of(exc):
    return exc.value.detail["code"]


# ---- the wait estimate -------------------------------------------------------------------------------------

def test_wait_estimate_with_two_slots():
    assert capacity.wait_seconds(0, 0, 90, slots=2) == 0          # a worker is free
    assert capacity.wait_seconds(0, 1, 90, slots=2) == 0          # one slot still free
    assert capacity.wait_seconds(0, 2, 90, slots=2) == 90         # both busy: wait for one to finish
    assert capacity.wait_seconds(4, 2, 90, slots=2) == 270        # 5th in line over 2 slots = 3 rounds


def test_stale_window_matches_the_studio_reaper():
    assert capacity._STALE == rs.STALE_AFTER


def test_average_uses_measured_runs_once_there_are_enough(db):
    assert capacity.average_seconds(db) == settings.resume_avg_seconds
    for _ in range(6):
        add_task(db, "done", run_s=40)
    assert capacity.average_seconds(db) == 40


# ---- admission --------------------------------------------------------------------------------------------

def test_admits_when_there_is_room(db):
    capacity.admit(db)
    add_task(db, "running")
    capacity.admit(db)                                            # one of two slots free


def test_full_queue_is_refused_as_busy_and_never_charged(db, sent, monkeypatch):
    monkeypatch.setattr(settings, "resume_queue_max", 2)
    u = make_user(db)
    rs.save_profile(db, u, PROFILE)
    for _ in range(2):
        add_task(db, "queued")
    add_task(db, "running")
    with pytest.raises(Exception) as e:
        rs.start_tailor(db, u, make_job(db).id)
    assert e.value.status_code == 503 and e.value.detail["code"] == "BUSY"
    assert e.value.detail["retryAfterSeconds"] >= 30 and e.value.headers["Retry-After"]
    db.refresh(u)
    assert u.credits_balance == 100 and sent == []               # not charged, nothing queued


def test_a_long_estimated_wait_is_refused(db, monkeypatch):
    monkeypatch.setattr(settings, "resume_queue_max", 1000)
    monkeypatch.setattr(settings, "resume_max_wait_s", 100)
    monkeypatch.setattr(settings, "resume_avg_seconds", 90)
    for _ in range(2):
        add_task(db, "running")
    for _ in range(4):
        add_task(db, "queued")                                    # 5th in line = 3 rounds x 90 s
    with pytest.raises(Exception) as e:
        capacity.admit(db)
    assert e.value.detail["code"] == "BUSY"


def test_a_run_already_paid_for_is_not_blocked_by_a_full_queue(db, sent, monkeypatch):
    u = make_user(db)
    rs.save_profile(db, u, PROFILE)
    j = make_job(db)
    first = rs.start_tailor(db, u, j.id)
    monkeypatch.setattr(settings, "resume_queue_max", 0)         # now the system is "full"
    again = rs.start_tailor(db, u, j.id)                          # same run: returns the one already queued
    assert again["task"]["id"] == first["task"]["id"]


def test_a_queue_with_nothing_running_for_too_long_means_the_worker_is_down(db):
    add_task(db, "queued", age_s=settings.resume_stuck_after_s + 30)
    with pytest.raises(Exception) as e:
        capacity.admit(db)
    assert e.value.detail["code"] == "BUSY" and "unavailable" in e.value.detail["message"]


def test_a_fresh_queued_run_with_nothing_running_is_normal(db):
    add_task(db, "queued", age_s=5)
    capacity.admit(db)


def test_runs_older_than_the_stale_window_do_not_count_as_backlog(db, monkeypatch):
    monkeypatch.setattr(settings, "resume_queue_max", 1)
    for _ in range(5):
        add_task(db, "queued", age_s=3600)                        # the reaper fails these; they aren't waiting any more
    assert capacity.snapshot(db)["queued"] == 0
    capacity.admit(db)


# ---- queue info and routing ---------------------------------------------------------------------------------

def test_queue_info_reports_the_place_in_line(db):
    add_task(db, "running")
    first, second = add_task(db, "queued", age_s=20), add_task(db, "queued", age_s=10)
    assert capacity.queue_info(db, first)["position"] == 1
    info = capacity.queue_info(db, second)
    assert info["position"] == 2 and info["etaSeconds"] > 0
    assert capacity.queue_info(db, add_task(db, "done")) is None


def test_polling_a_queued_task_includes_the_queue(db):
    u = make_user(db)
    t = add_task(db, "queued", age_s=5, user=u)
    assert rs.get_task(db, u, t.id)["queue"]["position"] == 1


def test_runs_go_to_the_configured_queue(db, sent, monkeypatch):
    monkeypatch.setattr(settings, "resume_queue", "resume")
    u = make_user(db)
    rs.save_profile(db, u, PROFILE)
    rs.start_tailor(db, u, make_job(db).id)
    assert sent[0][0] == "src.tasks.run_resume_task" and sent[0][2]["queue"] == "resume"


# ---- circuit breaker ----------------------------------------------------------------------------------------

def test_breaker_opens_after_repeated_failures_and_probes_after_the_cooldown():
    t = [0.0]
    b = CircuitBreaker(failures=3, cooldown_s=60, clock=lambda: t[0])
    for _ in range(2):
        b.failure("a")
    assert b.allow("a")                                           # not yet
    b.failure("a")
    assert not b.allow("a")                                       # open
    t[0] = 61
    assert b.allow("a")                                           # probe allowed after the cooldown
    b.failure("a")
    assert not b.allow("a")                                       # one failure re-opens it at once
    t[0] = 200
    b.success("a")
    b.failure("a")
    assert b.allow("a")                                           # a success resets the count


class Stub:
    def __init__(self, name, fail=False):
        self.name, self.fail, self.calls = name, fail, 0

    async def stream(self, messages, *, mode):
        self.calls += 1
        if self.fail:
            raise prov.ChatProviderError("down")
        yield "ok"


def collect(provider):
    async def go():
        return "".join([c async for c in provider.stream([], mode="ask")])
    return asyncio.run(go())


@pytest.fixture
def fresh_breaker(monkeypatch):
    b = CircuitBreaker(failures=2, cooldown_s=60)
    monkeypatch.setattr(prov, "breaker", b)
    return b


def test_a_failing_provider_is_skipped_once_its_breaker_is_open(fresh_breaker):
    bad, good = Stub("primary", fail=True), Stub("backup")
    chain = prov.FallbackProvider([bad, good])
    assert collect(chain) == "ok" and collect(chain) == "ok"      # two failures open the breaker (each falls back)
    assert bad.calls == 2
    assert collect(chain) == "ok"
    assert bad.calls == 2 and good.calls == 3                     # primary no longer tried: no timeout wait


def test_when_every_breaker_is_open_the_chain_is_still_tried(fresh_breaker):
    a, b = Stub("a", fail=True), Stub("b", fail=True)
    chain = prov.FallbackProvider([a, b])
    for _ in range(2):
        with pytest.raises(prov.ChatProviderError):
            collect(chain)
    with pytest.raises(prov.ChatProviderError):
        collect(chain)                                            # no "all open, refuse": it tries and reports the error
    assert a.calls == 3 and b.calls == 3


def test_a_recovering_provider_closes_its_breaker(fresh_breaker):
    flaky, good = Stub("primary", fail=True), Stub("backup")
    chain = prov.FallbackProvider([flaky, good])
    collect(chain)
    flaky.fail = False
    assert collect(chain) == "ok"
    assert fresh_breaker.allow(chain._key(flaky))


# ---- the shared posting cache --------------------------------------------------------------------------------

class FakeRedis:
    def __init__(self):
        self.data, self.sets = {}, []

    def get(self, key):
        return self.data.get(key)

    def set(self, key, value, ex=None):
        self.data[key] = value.encode() if isinstance(value, str) else value
        self.sets.append((key, ex))


class CountingLLM:
    def __init__(self, answer):
        self.answer, self.calls = answer, 0

    async def complete(self, system, user, schema):
        self.calls += 1
        return self.answer.model_copy(deep=True)


def _extracted(**kw):
    from src.jobify.resume.tailoring import pipeline as pl
    base = dict(role="Backend Engineer", company="Initech", requirements=[pl.Requirement(text="Python", kind="skill", skill="Python")])
    return pl.Extracted(**{**base, **kw})


def test_a_posting_is_read_by_the_model_once_for_every_user(monkeypatch):
    from src.jobify.resume.tailoring import posting_cache as pc
    fake = FakeRedis()
    monkeypatch.setattr(pc, "_client", lambda: fake)
    llm = CountingLLM(_extracted())
    first = asyncio.run(pc.read(llm, "Backend Engineer at Initech. We need Python."))
    second = asyncio.run(pc.read(llm, "Backend  Engineer at Initech.\nWe need Python."))   # same text, different whitespace
    assert llm.calls == 1 and first.role == second.role == "Backend Engineer"
    assert second.requirements[0].skill == "Python"
    assert fake.sets[0][1] == settings.resume_posting_cache_seconds


def test_different_postings_and_different_days_do_not_share_an_answer(monkeypatch):
    from datetime import date

    from src.jobify.resume.tailoring import posting_cache as pc
    fake = FakeRedis()
    monkeypatch.setattr(pc, "_client", lambda: fake)
    llm = CountingLLM(_extracted())
    asyncio.run(pc.read(llm, "Posting A", date(2026, 11, 18)))
    asyncio.run(pc.read(llm, "Posting B", date(2026, 11, 18)))
    asyncio.run(pc.read(llm, "Posting A", date(2026, 11, 19)))     # the prompt states today's date
    assert llm.calls == 3


def test_a_degraded_answer_is_never_cached(monkeypatch):
    from src.jobify.resume.tailoring import posting_cache as pc
    fake = FakeRedis()
    monkeypatch.setattr(pc, "_client", lambda: fake)
    llm = CountingLLM(_extracted(role=None, company=None, title=None))        # the model found no identity
    asyncio.run(pc.read(llm, "Some posting"))
    assert fake.data == {}


def test_redis_trouble_falls_back_to_the_model(monkeypatch):
    from src.jobify.resume.tailoring import posting_cache as pc

    class Broken:
        def get(self, key):
            raise ConnectionError("down")

        def set(self, *a, **k):
            raise ConnectionError("down")

    monkeypatch.setattr(pc, "_client", lambda: Broken())
    llm = CountingLLM(_extracted())
    assert asyncio.run(pc.read(llm, "Any posting")).role == "Backend Engineer" and llm.calls == 1


def test_caching_is_off_when_the_ttl_is_zero(monkeypatch):
    from src.jobify.resume.tailoring import posting_cache as pc
    monkeypatch.setattr(settings, "resume_posting_cache_seconds", 0)
    assert pc._client() is None


# ---- optional hosted providers and the Postgres lock ----------------------------------------------------------

def test_groq_and_gemini_join_the_chain_only_when_configured(monkeypatch):
    monkeypatch.setattr(settings, "chat_provider", "custom,groq,gemini")
    monkeypatch.setattr(settings, "chat_custom_base_url", "https://llm.example/v1")
    monkeypatch.setattr(settings, "chat_custom_model", "small")
    monkeypatch.setattr(settings, "groq_api_key", None)
    monkeypatch.setattr(settings, "gemini_api_key", None)
    assert prov.get_chat_provider().name == "custom"                          # a single provider, not a chain
    monkeypatch.setattr(settings, "groq_api_key", "k1")
    monkeypatch.setattr(settings, "gemini_api_key", "k2")
    chain = prov.get_chat_provider()
    assert [p.name for p in chain.providers] == ["custom", "groq", "gemini"]
    assert chain.providers[1].base_url.startswith("https://api.groq.com/") and chain.providers[2].base_url.startswith("https://generativelanguage.")


def test_postgres_admission_takes_the_advisory_lock_before_counting(db, monkeypatch):
    class Dialect:
        name = "postgresql"

    class Bind:
        dialect = Dialect()

    executed = []
    monkeypatch.setattr(db, "get_bind", lambda *a, **k: Bind())
    monkeypatch.setattr(db, "execute", lambda stmt, params=None: executed.append((str(stmt), params)))
    monkeypatch.setattr(capacity, "admit", lambda d: executed.append(("admit", None)))
    with capacity.admission(db):
        pass
    assert "pg_advisory_xact_lock" in executed[0][0] and executed[1][0] == "admit"


def test_a_burst_cannot_all_pass_the_check(db, sent, monkeypatch):
    """25 users at the same instant: only as many as the queue allows get in (the race the load test found)."""
    from concurrent.futures import ThreadPoolExecutor
    import tempfile
    import os
    path = os.path.join(tempfile.mkdtemp(prefix="burst-"), "t.db")
    engine = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False, "timeout": 30})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    seed = Session()
    users = [make_user(seed) for _ in range(25)]
    for u in users:
        rs.save_profile(seed, u, PROFILE)
    jobs = [make_job(seed) for _ in range(25)]
    ids = [(u.id, j.id) for u, j in zip(users, jobs)]
    seed.close()
    monkeypatch.setattr(settings, "resume_queue_max", 6)

    def go(pair):
        s = Session()
        try:
            rs.start_tailor(s, s.get(User, pair[0]), pair[1])
            return "ok"
        except Exception as exc:
            return getattr(exc, "detail", {}).get("code", "error") if isinstance(getattr(exc, "detail", None), dict) else "error"
        finally:
            s.close()

    with ThreadPoolExecutor(25) as pool:
        results = list(pool.map(go, ids))
    check = Session()
    assert results.count("ok") == check.query(ResumeTask).count() <= 6
    assert results.count("BUSY") == 25 - results.count("ok")
    charged = sum(100 - u.credits_balance for u in check.query(User).all())
    assert charged == 10 * results.count("ok")                                   # the refused users paid nothing
    check.close()
    engine.dispose()


def test_busy_reaches_the_client_with_its_retry_delay():
    """The Resume page reads error.retryAfterSeconds (or the Retry-After header) to show its countdown."""
    import json

    from starlette.requests import Request

    from src.api import contract

    req = Request({"type": "http", "method": "POST", "path": "/api/jobs/1/resume", "headers": [], "query_string": b""})
    res = asyncio.run(contract.http_exception_handler(req, capacity._busy("Very busy. You weren't charged.", 90)))
    body = json.loads(res.body)
    assert res.status_code == 503 and res.headers["retry-after"] == "90"
    assert body["error"]["code"] == "BUSY" and body["error"]["retryAfterSeconds"] == 90
    assert body["error"]["message"] == "Very busy. You weren't charged."
