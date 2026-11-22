"""Load test for the paid resume runs: N users press "Tailor" at the same moment.

    python -m scripts.load_test_resume                 # 25 users, stub model, with the posting cache
    python -m scripts.load_test_resume --no-cache      # same, without the shared posting cache
    python -m scripts.load_test_resume --no-lock       # same, with the admission lock off (shows the race it prevents)
    python -m scripts.load_test_resume --real          # real model from .env (CHAT_PROVIDER chain); synthetic resumes only

What is real: the service code (start_task, admission control, credits, refunds), the tailoring pipeline and its
grounding checks, the queue-position numbers, and a worker pool of `--slots` that takes runs one at a time, like the
Celery worker. What is simulated: the model (unless --real), Redis (a dict) and the Celery broker (an in-memory queue),
and time (a model call takes `--call-seconds`, so a run is seconds instead of minutes). The capacity settings are scaled
by the same factor so the ratios match production. It uses a throwaway SQLite database and never touches your data.
Candidates are synthetic: no real resume is ever sent anywhere.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import queue
import statistics
import tempfile
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

os.environ["DATABASE_URL"] = f"sqlite:///{os.path.join(tempfile.mkdtemp(prefix='load-resume-'), 'load.db')}"
os.environ.setdefault("ENV", "development")

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from src.config import settings  # noqa: E402
from src.jobify.resume import capacity  # noqa: E402
from src.jobify.resume import studio as rs  # noqa: E402
from src.jobify.resume.tailoring import llm as llm_mod  # noqa: E402
from src.jobify.resume.tailoring import pipeline as pl  # noqa: E402
from src.jobify.resume.tailoring import posting_cache  # noqa: E402
from src.models import Base, Job, ResumeTask, User  # noqa: E402
from src.services import catalog_fetch, task_dispatch  # noqa: E402

DOMAINS = ["Backend", "Frontend", "Data", "DevOps", "Mobile", "ML", "Security", "QA"]      # 8 job families


class FakeRedis:
    def __init__(self):
        self.data, self.lock = {}, threading.Lock()

    def get(self, key):
        with self.lock:
            return self.data.get(key)

    def set(self, key, value, ex=None):
        with self.lock:
            self.data[key] = value.encode()


class StubLLM:
    """Answers by schema after a delay; counts calls per schema."""

    def __init__(self, call_seconds: float):
        self.delay, self.calls, self.lock = call_seconds, {}, threading.Lock()

    async def complete(self, system, user, schema):
        with self.lock:
            self.calls[schema.__name__] = self.calls.get(schema.__name__, 0) + 1
        await asyncio.sleep(self.delay)
        if schema is pl.Extracted:
            return pl.Extracted(role="Engineer", company="Acme", requirements=[pl.Requirement(text="Python", kind="skill", skill="Python")])
        if schema is pl._Picks:
            return pl._Picks(matches=[])
        if schema is pl.Draft:
            return pl.Draft.model_validate({
                "summary": "Backend engineer who cut API latency by 40% using Python.", "skills": ["Python", "FastAPI"],
                "roles": [{"id": "e1", "bullets": [{"text": "Cut API latency by 40%", "source": 0}, {"text": "Led a team of 4", "source": 1}]}]})
        return pl._Summary(summary="Backend engineer who cut API latency by 40% using Python.")


def profile(i: int) -> dict:
    return {"basics": {"name": f"Test User {i}", "headline": "Backend engineer", "city": "Pune", "country": "India", "email": f"user{i}@example.com"},
            "skills": [{"id": "s1", "name": "Python"}, {"id": "s2", "name": "FastAPI"}],
            "experience": [{"id": "e1", "role": "Backend Engineer", "company": "Northwind", "start": "Jan 2020", "current": True,
                            "bullets": ["Cut API latency by 40%", "Led a team of 4"], "skill_ids": ["s1", "s2"]}]}


def pct(values, p):
    values = sorted(values)
    return values[min(len(values) - 1, int(len(values) * p))] if values else 0.0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--users", type=int, default=25)
    ap.add_argument("--slots", type=int, default=2)
    ap.add_argument("--call-seconds", type=float, default=2.0, help="stub model latency per call")
    ap.add_argument("--no-cache", action="store_true")
    ap.add_argument("--no-lock", action="store_true")
    ap.add_argument("--real", action="store_true")
    ap.add_argument("--patience", type=float, default=90.0, help="seconds a refused user keeps retrying")
    args = ap.parse_args()

    engine = create_engine(os.environ["DATABASE_URL"], connect_args={"check_same_thread": False, "timeout": 60},
                           pool_size=args.users + 10, max_overflow=20)
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)

    # scale the capacity settings the way production has them (avg 90 s, max wait 300 s, stuck 150 s)
    avg = max(3, round(args.call_seconds * 3))
    settings.resume_worker_slots, settings.resume_avg_seconds = args.slots, avg
    settings.resume_max_wait_s, settings.resume_stuck_after_s = round(avg * 10 / 3), avg * 5
    capacity.MIN_SECONDS = 1

    jobs_queue: queue.Queue[int] = queue.Queue()
    task_dispatch.send = lambda name, args=(), **kw: jobs_queue.put(args[0]) or True
    catalog_fetch.request_fetch = lambda db, **kw: {}
    fake_redis = FakeRedis()
    posting_cache._client = (lambda: None) if args.no_cache else (lambda: fake_redis)
    if args.no_lock:
        from contextlib import contextmanager

        @contextmanager
        def racy(db):
            capacity.admit(db)
            yield
        capacity.admission = racy
    if args.real:
        llm, stub = llm_mod.ChatChainLLM(), None
        llm_mod.llm_configured()
    else:
        stub = StubLLM(args.call_seconds)
        llm = stub
        llm_mod.llm_configured = lambda: True

    seed = Session()
    users, jobs = [], []
    for i in range(args.users):
        u = User(email=f"load-{i}-{uuid.uuid4().hex[:6]}@example.com", hashed_password="x", credits_balance=100, is_active=True)
        seed.add(u)
        seed.flush()
        rs.save_profile(seed, u, profile(i))
        users.append(u.id)
    for d, name in enumerate(DOMAINS):
        j = Job(job_id=f"load-{uuid.uuid4().hex}", title=f"{name} Engineer", company="Acme",
                description=f"We need Python. {name} work. Requirements: Python, teamwork.", url="https://example.com")
        seed.add(j)
        jobs.append(j)
    seed.commit()
    job_ids = [j.id for j in jobs]
    seed.close()

    t0 = time.monotonic()
    journey = {uid: {"first_try": None, "admitted": None, "done": None, "tries": 0, "result": None} for uid in users}
    stop = threading.Event()
    barrier = threading.Barrier(args.users)

    def worker():
        while not stop.is_set():
            try:
                task_id = jobs_queue.get(timeout=0.2)
            except queue.Empty:
                continue
            s = Session()
            try:
                asyncio.run(rs.run_task(s, task_id, llm=llm))
                t = s.get(ResumeTask, task_id)
                journey[t.user_id]["done"] = time.monotonic() - t0
                journey[t.user_id]["result"] = t.status
            except Exception as exc:  # noqa: BLE001 - report, never die silently
                print(f"worker error on task {task_id}: {type(exc).__name__}: {exc}")
            finally:
                s.close()

    def user_flow(idx: int):
        uid, job_id = users[idx], job_ids[idx % len(job_ids)]
        barrier.wait()
        j = journey[uid]
        j["first_try"] = time.monotonic() - t0
        while time.monotonic() - t0 - j["first_try"] < args.patience:
            s = Session()
            try:
                j["tries"] += 1
                rs.start_tailor(s, s.get(User, uid), job_id)
                j["admitted"] = time.monotonic() - t0
                return
            except Exception as exc:  # noqa: BLE001
                detail = getattr(exc, "detail", None)
                if not (isinstance(detail, dict) and detail.get("code") == "BUSY"):
                    j["result"] = f"error: {exc}"
                    return
                time.sleep(min(3.0, detail.get("retryAfterSeconds", 3)) if args.call_seconds >= 1 else 0.5)
            finally:
                s.close()
        j["result"] = "gave up"

    workers = [threading.Thread(target=worker, daemon=True) for _ in range(args.slots)]
    for w in workers:
        w.start()
    with ThreadPoolExecutor(args.users) as pool:
        list(pool.map(user_flow, range(args.users)))
    first_wave = sum(1 for j in journey.values() if j["tries"] == 1 and j["admitted"] is not None)
    while time.monotonic() - t0 < 600 and any(j["admitted"] is not None and j["done"] is None for j in journey.values()):
        time.sleep(0.2)
    stop.set()

    check = Session()
    admitted = [j for j in journey.values() if j["admitted"] is not None]
    done = [j for j in admitted if j["result"] == "done"]
    end_to_end = [j["done"] - j["first_try"] for j in done]
    waits = [j["admitted"] - j["first_try"] for j in admitted]
    refunded = check.query(ResumeTask).filter(ResumeTask.credits_refunded.is_(True)).count()
    tasks = check.query(ResumeTask).count()
    spent = sum(100 - u.credits_balance for u in check.query(User).all())
    mode = "real model" if args.real else f"stub model ({args.call_seconds:g}s per call)"
    print(f"\n=== {args.users} users pressing 'Tailor' together | {args.slots} worker slots | {mode} | "
          f"cache {'off' if args.no_cache else 'on'} | lock {'off' if args.no_lock else 'on'} ===")
    print(f"capacity (scaled): avg run {avg}s, max wait {settings.resume_max_wait_s}s, queue max {settings.resume_queue_max}")
    print(f"first attempt:   {first_wave} admitted immediately, {args.users - first_wave} told BUSY (not charged)")
    print(f"eventually:      {len(admitted)} admitted, {len(done)} finished, {args.users - len(admitted)} gave up after {args.patience:g}s")
    print(f"end-to-end:      p50 {pct(end_to_end, .5):.1f}s  p95 {pct(end_to_end, .95):.1f}s  max {max(end_to_end, default=0):.1f}s (submit -> resume ready)")
    print(f"waiting to get in: p50 {pct(waits, .5):.1f}s  max {max(waits, default=0):.1f}s;  retries per user: avg {statistics.mean(j['tries'] for j in journey.values()):.1f}")
    print(f"makespan:        {time.monotonic() - t0:.1f}s")
    print(f"money:           {tasks} runs charged 10 credits each = {spent} credits taken; {refunded} refunded; "
          f"{'OK' if spent == 10 * (tasks - refunded) else 'MISMATCH'}")
    if stub:
        print(f"model calls:     {stub.calls}  (reading the posting: {stub.calls.get('Extracted', 0)} for {len(done)} resumes across {len(DOMAINS)} job families)")
    errors = [j["result"] for j in journey.values() if str(j["result"]).startswith("error")]
    print(f"errors:          {errors[:3] or 'none'}")
    check.close()
    engine.dispose()


if __name__ == "__main__":
    main()
