"""RAG load protection: the concurrency gate (503 BUSY instead of a pile-up on one CPU model) and the answer cache for
catalog-only questions. User data is never cached."""
import hashlib
import json
import math
import re
import threading
import time

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.config import settings
from src.jobify.rag import answer, gate, indexer
from src.jobify.rag import embeddings as emb
from src.models import Base, Job, ResumeProfile, User

DIM = 2048


def vec(text):
    v = [0.0] * DIM
    for w in re.findall(r"[a-z0-9]+", text.lower()):
        v[int(hashlib.md5(w.encode()).hexdigest(), 16) % DIM] += 1.0
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


class FakeRedis:
    """Just the commands the gate and the cache use, with expiry ignored except through scores."""

    def __init__(self):
        self.zsets, self.kv = {}, {}

    def zremrangebyscore(self, key, lo, hi):
        z = self.zsets.get(key, {})
        for m in [m for m, s in z.items() if lo <= s <= hi]:
            del z[m]

    def zadd(self, key, mapping):
        self.zsets.setdefault(key, {}).update(mapping)

    def expire(self, key, seconds):
        pass

    def zcard(self, key):
        return len(self.zsets.get(key, {}))

    def zrem(self, key, member):
        self.zsets.get(key, {}).pop(member, None)

    def get(self, key):
        return self.kv.get(key)

    def set(self, key, value, ex=None):
        self.kv[key] = value


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(emb, "embed_documents", lambda texts: [vec(t) for t in texts])
    monkeypatch.setattr(emb, "embed_query", vec)
    monkeypatch.setattr(settings, "rag_min_score", 0.1)
    monkeypatch.setattr(settings, "rag_max_concurrent", 2)
    gate._state["down_until"] = 0.0
    gate._local["count"] = 0


@pytest.fixture
def fake(monkeypatch):
    r = FakeRedis()
    monkeypatch.setattr(gate, "_client", lambda: r)
    return r


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    s = sessionmaker(bind=engine)()
    yield s
    s.close()
    engine.dispose()


def make_user(db, n=1):
    u = User(email=f"u{n}@example.com", hashed_password="x", credits_balance=50, is_active=True)
    db.add(u)
    db.commit()
    return u


def seed_catalog(db):
    db.add(Job(job_id="j1", title="Rust Engineer", company="Orbit", description="Build rust services for orbit fleets"))
    db.commit()
    indexer.index_catalog(db, jobs=10, companies=0)


# ---- the gate ----------------------------------------------------------------------------------------------

def test_only_the_allowed_number_of_answers_run_at_once(fake):
    with gate.slot(), gate.slot():
        with pytest.raises(Exception) as e:
            with gate.slot():
                pass
        assert e.value.status_code == 503 and e.value.detail["code"] == "BUSY"
        assert e.value.headers["Retry-After"] == str(settings.rag_gate_retry_s)
    with gate.slot():                                              # both released: room again
        pass
    assert fake.zcard(gate._KEY) == 0


def test_a_slot_is_released_when_the_answer_fails(fake):
    with pytest.raises(RuntimeError):
        with gate.slot():
            raise RuntimeError("model down")
    assert fake.zcard(gate._KEY) == 0


def test_a_crashed_functions_slots_expire_instead_of_closing_the_gate(fake):
    old = time.time() - (settings.rag_timeout_s + 60)
    fake.zadd(gate._KEY, {"dead-1": old, "dead-2": old})           # two slots never released
    with gate.slot():
        pass


def test_without_redis_it_limits_per_process(monkeypatch):
    monkeypatch.setattr(gate, "_client", lambda: None)
    with gate.slot(), gate.slot():
        with pytest.raises(Exception) as e:
            with gate.slot():
                pass
        assert e.value.detail["code"] == "BUSY"
    with gate.slot():
        pass


def test_a_redis_error_falls_back_to_the_process_limit(monkeypatch):
    class Broken:
        def zremrangebyscore(self, *a, **k):
            raise ConnectionError("down")

    monkeypatch.setattr(gate, "_client", lambda: Broken())
    with gate.slot():
        pass                                                       # the assistant stays up when the gate's store is down


def test_threads_never_exceed_the_limit(fake):
    inside, peak, lock, refused = [0], [0], threading.Lock(), [0]

    def go():
        try:
            with gate.slot():
                with lock:
                    inside[0] += 1
                    peak[0] = max(peak[0], inside[0])
                time.sleep(0.05)
                with lock:
                    inside[0] -= 1
        except Exception:
            with lock:
                refused[0] += 1

    threads = [threading.Thread(target=go) for _ in range(20)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert peak[0] <= 2 and refused[0] >= 1 and fake.zcard(gate._KEY) == 0


def test_a_busy_question_never_reaches_the_model(db, fake):
    u = make_user(db)
    seed_catalog(db)
    calls = []
    with gate.slot(), gate.slot():
        with pytest.raises(Exception) as e:
            answer.ask(db, u, "rust orbit", "catalog", complete=lambda m: calls.append(m) or "x [1]",
                       embed_query=lambda q: calls.append(q) or vec(q))
    assert e.value.detail["code"] == "BUSY" and calls == []        # nothing was embedded or sent to the model


# ---- the answer cache ----------------------------------------------------------------------------------------

def test_a_catalog_answer_is_reused_for_the_next_user(db, fake):
    a, b = make_user(db, 1), make_user(db, 2)
    seed_catalog(db)
    asked = []

    def model(messages):
        asked.append(1)
        return "Orbit is hiring a Rust Engineer [1]."

    first = answer.ask(db, a, "who is hiring rust at orbit", "catalog", complete=model)
    second = answer.ask(db, b, "Who  is hiring RUST at orbit", "catalog", complete=lambda m: pytest.fail("model called"))
    assert first["answered"] and second == first and len(asked) == 1


def test_answers_that_may_include_a_users_data_are_never_cached(db, fake):
    u = make_user(db)
    db.add(ResumeProfile(user_id=u.id, data=json.dumps({"basics": {"name": "N", "summary": "led the zebra migration"},
                                                        "skills": [{"id": "s1", "name": "Python"}],
                                                        "experience": [{"id": "e1", "role": "Eng", "company": "Quartz", "bullets": ["led the zebra migration"]}]})))
    db.commit()
    seed_catalog(db)
    for scope in ("me", "all"):
        answer.ask(db, u, "what did I lead zebra migration", scope, complete=lambda m: "You led the zebra migration [1].")
    assert fake.kv == {}


def test_unanswered_questions_and_a_zero_ttl_are_not_cached(db, fake, monkeypatch):
    u = make_user(db)
    seed_catalog(db)
    answer.ask(db, u, "rust orbit", "catalog", complete=lambda m: "I don't know.")          # uncited -> not answered
    assert fake.kv == {}
    monkeypatch.setattr(settings, "rag_answer_cache_seconds", 0)
    answer.ask(db, u, "rust orbit", "catalog", complete=lambda m: "Orbit [1].")
    assert fake.kv == {}


def test_a_cache_hit_still_counts_against_the_rate_limit(db, fake, monkeypatch):
    u = make_user(db)
    seed_catalog(db)
    monkeypatch.setattr(settings, "rag_rate_per_minute", 2)
    for _ in range(2):
        answer.ask(db, u, "rust orbit", "catalog", complete=lambda m: "Orbit [1].")
    with pytest.raises(Exception) as e:
        answer.ask(db, u, "rust orbit", "catalog", complete=lambda m: "Orbit [1].")
    assert e.value.status_code == 429
