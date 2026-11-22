"""ATS pointers: the free deterministic check, the line-by-line review, its fact checks, billing and isolation."""
import asyncio
import json
import re
import time
import uuid

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.jobify.resume import studio as rs
from src.jobify.resume.tailoring import ats, ats_review, exemplars
from src.jobify.resume.tailoring import llm as llm_mod
from src.jobify.resume.tailoring.grounding import Grounding
from src.jobify.resume.tailoring.profile import Profile
from src.jobify.resume.tailoring.skills import vocab_hits
from src.models import Base, CreditTransaction, Job, ResumeReview, ResumeTask, User
from src.services import task_dispatch


def run(c):
    return asyncio.run(c)


PROFILE = {
    "basics": {"name": "Jane Doe", "headline": "Software engineer", "summary": "Builds web services.", "email": "jane@example.com"},
    "skills": [{"id": "s1", "name": "Python"}, {"id": "s2", "name": "FastAPI"}, {"id": "s3", "name": "Docker"},
               {"id": "s4", "name": "PostgreSQL"}],
    "experience": [
        {"id": "e1", "role": "Software Engineer", "company": "Northwind", "start": "Jan 2021", "current": True,
         "skill_ids": ["s1", "s2", "s3"],
         "bullets": ["Responsible for the payments API used by the checkout team",
                     "Cut API latency by 40% across 12 services with Redis caching",
                     "Worked on CI pipelines and code reviews for the backend team",
                     "Mentored 2 junior engineers"]},
        {"id": "e2", "role": "Developer", "company": "Initrode", "start": "2018", "end": "2020",
         "bullets": ["I built internal dashboards in Python for the ops team"]},
    ],
}
TITLE = "Senior Backend Engineer"
POSTING = """Senior Backend Engineer
Acme Pay
Remote

About the role
You'll own our payments platform.

Requirements
- 5+ years building backend services in Python
- Experience with FastAPI or Django and PostgreSQL
- Docker and Kubernetes in production
- Strong code review and mentoring habits
- Experience with distributed systems and observability

Nice to have
- Kafka
"""


def profile() -> Profile:
    return Profile.model_validate(PROFILE)


class ScriptedLLM:
    """Answers each call with the next scripted reply (a dict, or an exception to raise); records the prompts."""

    def __init__(self, replies):
        self.replies, self.prompts = list(replies), []

    async def complete(self, system, user, schema):
        self.prompts.append(user)
        r = self.replies.pop(0) if self.replies else {"rewrite": "", "why": ""}
        if isinstance(r, Exception):
            raise r
        return schema.model_validate(r)


# ── the free deterministic check ─────────────────────────────────────────────────────────────────────────

def test_keyword_status_reads_only_the_profile():
    a = ats.analyse(profile(), TITLE, POSTING)
    status = {k["term"]: k["status"] for k in a["keywordsOut"]}
    assert status["Python"] == "present"                       # a line says it
    assert status["FastAPI"] == "skills" and status["Docker"] == "skills"   # only in the Skills list
    assert status["Kubernetes"] == "missing" and status["Distributed systems"] == "missing"
    assert status["Mentoring"] == "present"                    # "Mentored 2 junior engineers"
    assert "Django" not in status                              # "FastAPI or Django": FastAPI meets that line
    assert 0 <= a["score"]["total"] <= 100 and {p["id"] for p in a["score"]["parts"]} == {"keywords", "title", "impact", "verbs", "length"}


def test_lint_codes():
    assert ats.lint("Responsible for the payments API") == ["weak_start", "no_metric", "short"]
    assert "weak_start" not in ats.lint("Shipped the payments API to 3 markets in 2022")
    assert "no_metric" in ats.lint("Shipped the new billing flow in 2022 for the finance team")     # a year is not a result
    assert ats.has_number("Cut costs by 30%") and ats.has_number("Grew revenue 2x") and not ats.has_number("Joined in 2021")
    assert "first_person" in ats.lint("I built internal dashboards in Python for the ops team")


def test_tips_never_tell_the_user_they_have_a_missing_skill():
    a = ats.analyse(profile(), TITLE, POSTING)
    tips = ats.tips(profile(), TITLE, a)
    missing = next(t for t in tips if t["kind"] == "keyword_missing")
    assert "Kubernetes" in missing["keywords"] and "only if" in missing["text"]
    assert all("/" not in t["id"] for t in tips)
    show = {t["keywords"][0] for t in tips if t["kind"] == "keyword_show"}
    assert show <= {"FastAPI", "Docker", "PostgreSQL"}


def test_exemplar_patterns_carry_no_facts():
    for _, pattern in exemplars.PATTERNS:
        bare = re.sub(r"<[^>]*>|\[[^\]]*\]", "", pattern)
        assert not re.search(r"\d", bare), pattern                       # numbers only inside [placeholders]
        assert not vocab_hits(bare), pattern                             # no tool for the model to copy
        assert "<" in pattern or "[" in pattern
    assert exemplars.job_family("Senior Backend Engineer") == "eng" and exemplars.job_family("Data Analyst") == "data"
    assert exemplars.pick(["no_metric"], "eng")


# ── which keywords a line may gain ────────────────────────────────────────────────────────────────────────

def test_a_line_only_gains_keywords_its_own_role_shows():
    a = ats.analyse(profile(), TITLE, POSTING)
    by_text = {ln["text"]: ln for ln in a["lines"]}
    payments = ats_review.allowed_keywords(by_text["Responsible for the payments API used by the checkout team"], a["keywords"])
    assert "FastAPI" in payments and "Docker" in payments           # linked to the Northwind role
    assert "PostgreSQL" not in payments                             # in Skills but not linked to any role
    assert "Kubernetes" not in payments                             # missing: never written in
    initrode = ats_review.allowed_keywords(by_text["I built internal dashboards in Python for the ops team"], a["keywords"])
    assert "FastAPI" not in initrode and "Docker" not in initrode


# ── the fact checks on a rewrite ──────────────────────────────────────────────────────────────────────────

ORIGINAL = "Responsible for the payments API used by the checkout team"


@pytest.mark.parametrize("text,why", [
    ("Built the payments API in FastAPI for the checkout team, serving [N users]", None),
    ("Built the payments API on Kubernetes for the checkout team", "tools"),
    ("Built the payments API for the checkout team, serving 50,000 users", "doesn't show"),
    ("Built the payments API for the checkout team at Acme Pay", "employer"),
    ("Built the payments API for the checkout team, <result>", "slot"),
    ("Built the payments API for the checkout team [citation needed]", "placeholder"),
    ("Built the payments API and mentored the checkout team", "claims"),
    ("Worked on the payments API for the checkout team", "action verb"),
    ("Designed a brand new fraud detection platform with machine learning models for global merchants", "different"),
])
def test_check_rewrite(text, why):
    g = Grounding(profile(), {"title": TITLE, "company": "Acme Pay"})
    problems = ats_review.check_rewrite(g, ORIGINAL, text, ["FastAPI", "Docker"], "Acme Pay")
    if why is None:
        assert problems == []
    else:
        assert any(why in p for p in problems), problems


def test_check_rewrite_keeps_every_figure():
    g = Grounding(profile(), {"title": TITLE})
    original = "Cut API latency by 40% across 12 services with Redis caching"
    assert any("dropped" in p for p in ats_review.check_rewrite(g, original, "Cut API latency by 40% with Redis caching", [], None))
    assert ats_review.check_rewrite(g, original, "Cut API latency by 40% across 12 services by adding Redis caching", [], None) == []


# ── the review ───────────────────────────────────────────────────────────────────────────────────────────

GOOD_FOR = {
    "Responsible for the payments API used by the checkout team":
        "Built the payments API in FastAPI for the checkout team, serving [N users]",
    "Worked on CI pipelines and code reviews for the backend team":
        "Ran CI pipelines and code reviews for the backend team, cutting review time by [X%]",
    "I built internal dashboards in Python for the ops team":
        "Built internal dashboards in Python for the ops team, used by [N people] daily",
    "Mentored 2 junior engineers": "Mentored 2 junior engineers on the backend team",
}
BAD = {"rewrite": "Built the payments API on Kubernetes for 1 million users", "why": "x"}


class LineLLM(ScriptedLLM):
    """Rewrites whichever line it is asked about with that line's good answer (or replays a script first)."""

    def __init__(self, script=()):
        super().__init__(script)

    async def complete(self, system, user, schema):
        if self.replies:
            return await super().complete(system, user, schema)
        self.prompts.append(user)
        line = json.loads(user.split("\n\nYour previous answer")[0])["line"]
        return schema.model_validate({"rewrite": GOOD_FOR.get(line, ""), "why": "Leads with the work."})


def test_review_keeps_checked_rewrites_and_projects_the_score():
    llm = LineLLM()
    out = run(ats_review.review(llm, profile(), TITLE, "Acme Pay", POSTING, embed=None, max_lines=3))
    rewrites = [p for p in out["pointers"] if p["kind"] == "rewrite"]
    assert rewrites and out["stats"]["rewritten"] == len(rewrites) and out["stats"]["retrieval"] == "lexical"
    for r in rewrites:
        assert r["status"] == "open" and r["original"] in GOOD_FOR and r["suggestion"] == GOOD_FOR[r["original"]]
        assert r["placeholders"] and all(ats_review.PLACEHOLDER.fullmatch(p) for p in r["placeholders"])
    payments = next(r for r in rewrites if r["original"].startswith("Responsible"))
    assert payments["keywords"] == ["FastAPI"]
    assert out["projected"]["total"] >= out["score"]["total"]
    assert '"keywords_you_may_add"' in llm.prompts[0] and "Kubernetes" not in llm.prompts[0].split("keywords_you_may_add")[1].split("]")[0]


def test_a_rejected_rewrite_is_retried_once_then_replaced_by_a_rule_based_pointer():
    retry = run(ats_review.review(LineLLM([BAD]), profile(), TITLE, "Acme Pay", POSTING, embed=None, max_lines=1))
    assert retry["stats"]["rewritten"] == 1
    llm = ScriptedLLM([BAD, BAD])
    out = run(ats_review.review(llm, profile(), TITLE, "Acme Pay", POSTING, embed=None, max_lines=1))
    assert out["stats"]["rewritten"] == 0 and "rejected because" in llm.prompts[1]
    tip = next(p for p in out["pointers"] if p["kind"] == "line")
    assert tip["text"] and "suggestion" not in tip and "Kubernetes" not in json.dumps(out["pointers"][:1])


def test_retrieval_uses_embeddings_and_falls_back_when_they_fail():
    def embed(queries, docs):                     # every requirement "matches" the first line best
        return [[1.0, 0.0]] * len(queries), [[1.0, 0.0]] + [[0.0, 1.0]] * (len(docs) - 1)

    out = run(ats_review.review(LineLLM(), profile(), TITLE, "Acme Pay", POSTING, embed=embed, max_lines=1))
    assert out["stats"]["retrieval"] == "embeddings"
    assert all(r["quote"] == PROFILE["experience"][0]["bullets"][0] for r in out["requirements"])

    def broken(queries, docs):
        raise RuntimeError("embedding server down")

    assert run(ats_review.review(LineLLM(), profile(), TITLE, None, POSTING, embed=broken, max_lines=1))["stats"]["retrieval"] == "lexical"


def test_a_model_that_never_answers_raises_so_the_caller_refunds():
    with pytest.raises(llm_mod.LLMUnavailableError):
        run(ats_review.review(ScriptedLLM([llm_mod.LLMUnavailableError("down")] * 6), profile(), TITLE, None, POSTING, embed=None))


def test_the_time_budget_stops_new_rewrites():
    ticks = iter([0.0, 0.0, 999.0, 999.0, 999.0, 999.0, 999.0])
    out = run(ats_review.review(LineLLM(), profile(), TITLE, None, POSTING, embed=None, max_lines=3,
                                budget_s=10, clock=lambda: next(ticks)))
    assert out["stats"]["rewritten"] == 1 and sum(p["kind"] == "line" for p in out["pointers"]) == 2


class SlowLineLLM(LineLLM):
    """Answers each line after `delay` seconds, and records how many lines were in flight at once."""

    def __init__(self, delay):
        super().__init__()
        self.delay, self.active, self.peak = delay, 0, 0

    async def complete(self, system, user, schema):
        self.active += 1
        self.peak = max(self.peak, self.active)
        try:
            await asyncio.sleep(self.delay)
            return await super().complete(system, user, schema)
        finally:
            self.active -= 1


def test_lines_are_rewritten_in_parallel(monkeypatch):
    monkeypatch.setattr(ats_review.settings, "ats_review_concurrency", 3)
    llm = SlowLineLLM(0.3)
    began = time.monotonic()
    out = run(ats_review.review(llm, profile(), TITLE, None, POSTING, embed=None, max_lines=3, budget_s=10))
    assert llm.peak == 3 and time.monotonic() - began < 0.8                # three lines in about the time of one
    assert out["stats"]["rewritten"] >= 1


def test_a_slow_model_cannot_stall_the_review_past_its_deadline():
    began = time.monotonic()
    out = run(ats_review.review(SlowLineLLM(30), profile(), TITLE, None, POSTING, embed=None, max_lines=3, budget_s=0.3))
    assert time.monotonic() - began < 3
    assert out["stats"]["rewritten"] == 0 and sum(p["kind"] == "line" for p in out["pointers"]) == 3   # free pointers instead


# ── the small-model client ───────────────────────────────────────────────────────────────────────────────

def test_small_model_client_asks_for_json_and_retries_bad_output():
    sent = []
    replies = iter(["not json at all", '<think>hmm</think>{"rewrite": "Shipped it", "why": "ok"}'])

    async def post(body):
        sent.append(body)
        return next(replies)

    client = llm_mod.SmallModelLLM(base_url="http://x/v1", model="qwen3:4b", headers={}, timeout=5, max_tokens=100,
                                   temperature=0.3, post=post)
    out = run(client.complete("sys", "user", ats_review._Rewrite))
    assert out.rewrite == "Shipped it" and len(sent) == 2
    assert sent[0]["response_format"] == {"type": "json_object"} and sent[0]["model"] == "qwen3:4b"


def test_review_model_choice(monkeypatch):
    monkeypatch.setattr(llm_mod, "small_model_configured", lambda: True)
    monkeypatch.setattr(llm_mod, "llm_configured", lambda: True)
    monkeypatch.setattr(llm_mod.settings, "ats_review_model", "auto")
    assert llm_mod.review_llm()[1] == "chain"            # the hosted chain is fast; the CPU small model takes 30-55 s a line
    monkeypatch.setattr(llm_mod.settings, "ats_review_model", "small")
    assert llm_mod.review_llm()[1] == "small"
    monkeypatch.setattr(llm_mod.settings, "ats_review_model", "auto")
    monkeypatch.setattr(llm_mod, "llm_configured", lambda: False)
    assert llm_mod.review_llm()[1] == "small"
    monkeypatch.setattr(llm_mod, "small_model_configured", lambda: False)
    monkeypatch.setattr(llm_mod, "llm_configured", lambda: False)
    assert not llm_mod.review_llm_configured()


# ── billing, storage and isolation ───────────────────────────────────────────────────────────────────────

@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    s = sessionmaker(bind=engine)()
    yield s
    s.close()
    engine.dispose()


@pytest.fixture
def queued(monkeypatch):
    calls = []
    monkeypatch.setattr(task_dispatch, "send", lambda name, args=(), **kw: calls.append((name, list(args))) or True)
    monkeypatch.setattr(llm_mod, "review_llm_configured", lambda: True)
    monkeypatch.setattr(ats_review, "default_embedder", lambda: None)
    return calls


def make_user(db, credits=100):
    u = User(email=f"u-{uuid.uuid4().hex[:8]}@example.com", hashed_password="x", credits_balance=credits, is_active=True)
    db.add(u)
    db.commit()
    return u


def make_job(db):
    j = Job(job_id=f"j-{uuid.uuid4().hex}", title=TITLE, company="Acme Pay", description=POSTING, url="https://x")
    db.add(j)
    db.commit()
    return j


def balance(db, u):
    db.refresh(u)
    return u.credits_balance


def test_the_preview_is_free_and_needs_a_resume(db):
    u, j = make_user(db), make_job(db)
    assert rs.ats_preview(db, u, j.id)["usable"] is False
    rs.save_profile(db, u, PROFILE)
    out = rs.ats_preview(db, u, j.id)
    assert out["usable"] and out["score"]["total"] > 0 and len(out["tips"]) <= 3
    assert balance(db, u) == 100 and db.query(CreditTransaction).count() == 0


def test_review_charges_queues_stores_and_keeps_credits_when_lines_were_rewritten(db, queued):
    u, j = make_user(db), make_job(db)
    rs.save_profile(db, u, PROFILE)
    state = rs.start_review(db, u, j.id)
    assert state["status"] == "queued" and queued[0][0] == "src.tasks.run_resume_task" and balance(db, u) == 95
    assert rs.start_review(db, u, j.id)["status"] == "queued" and balance(db, u) == 95      # idempotent while running
    task_id = queued[0][1][0]
    assert run(rs.run_task(db, task_id, llm=LineLLM()))["status"] == "done"
    state = rs.review_state(db, u, j.id)
    assert state["status"] == "done" and state["review"]["stats"]["rewritten"] >= 1 and balance(db, u) == 95
    assert rs.start_review(db, u, j.id)["status"] == "done" and balance(db, u) == 95        # already reviewed: free


def test_no_safe_rewrite_refunds_but_keeps_the_free_pointers(db, queued):
    u, j = make_user(db), make_job(db)
    rs.save_profile(db, u, PROFILE)
    rs.start_review(db, u, j.id)
    run(rs.run_task(db, queued[0][1][0], llm=ScriptedLLM([BAD] * 20)))
    state = rs.review_state(db, u, j.id)
    assert balance(db, u) == 100 and state["task"]["refunded"] and state["review"]["pointers"]
    assert db.query(ResumeTask).one().reply.startswith("Your lines already read well")


def test_model_outage_fails_and_refunds(db, queued):
    u, j = make_user(db), make_job(db)
    rs.save_profile(db, u, PROFILE)
    rs.start_review(db, u, j.id)
    out = run(rs.run_task(db, queued[0][1][0], llm=ScriptedLLM([llm_mod.LLMUnavailableError("down")] * 10)))
    assert out == {"status": "failed", "refunded": True} and balance(db, u) == 100
    assert db.query(ResumeReview).count() == 0


def test_guards_before_charging(db, queued, monkeypatch):
    u, j = make_user(db), make_job(db)
    with pytest.raises(Exception) as e:
        rs.start_review(db, u, j.id)
    assert e.value.status_code == 422 and balance(db, u) == 100
    rs.save_profile(db, u, PROFILE)
    monkeypatch.setattr(llm_mod, "review_llm_configured", lambda: False)
    with pytest.raises(Exception) as e:
        rs.start_review(db, u, j.id)
    assert e.value.status_code == 503 and balance(db, u) == 100
    poor = make_user(db, credits=2)
    rs.save_profile(db, poor, PROFILE)
    monkeypatch.setattr(llm_mod, "review_llm_configured", lambda: True)
    with pytest.raises(Exception) as e:
        rs.start_review(db, poor, j.id)
    assert e.value.status_code == 402


def test_pointer_verdicts_and_isolation(db, queued):
    a, b, j = make_user(db), make_user(db), make_job(db)
    rs.save_profile(db, a, PROFILE)
    rs.start_review(db, a, j.id)
    run(rs.run_task(db, queued[0][1][0], llm=LineLLM()))
    pid = rs.review_state(db, a, j.id)["review"]["pointers"][0]["id"]
    assert rs.mark_pointer(db, a, j.id, pid, "applied")["pointers"][0]["status"] == "applied"
    with pytest.raises(Exception) as e:
        rs.mark_pointer(db, a, j.id, pid, "loved")
    assert e.value.status_code == 422
    assert rs.review_state(db, b, j.id)["status"] == "none" and "review" not in rs.review_state(db, b, j.id)
    with pytest.raises(Exception) as e:
        rs.mark_pointer(db, b, j.id, pid, "dismissed")
    assert e.value.status_code == 404
