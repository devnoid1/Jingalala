"""Interview Coach: the prep pack (proof by code, honest gaps), the answer rubric, checked feedback, credits and isolation."""
import asyncio
import json
import uuid

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.database import get_db
from src.jobify.interview import coach, service
from src.jobify.resume import studio as rs
from src.jobify.resume.tailoring import llm as llm_mod
from src.jobify.resume.tailoring import pipeline as pl
from src.jobify.resume.tailoring.llm import LLMBadOutputError, LLMUnavailableError
from src.jobify.resume.tailoring.profile import Profile
from src.models import Application, Base, CreditTransaction, InterviewAnswer, InterviewPrep, Job, ResumeTask, User
from src.services import task_dispatch

PROFILE = {
    "basics": {"name": "Riya Nair", "headline": "Customer support specialist"},
    "skills": [{"id": "s1", "name": "Salesforce"}, {"id": "s2", "name": "Zendesk"}],
    "experience": [{"id": "e1", "role": "Customer Support Associate", "company": "Brightline Telecom", "start": "Jan 2022",
                    "current": True, "skill_ids": ["s2"],
                    "bullets": ["Handled about 60 customer calls and chats a day for broadband plans",
                                "Kept a 4.7 out of 5 customer satisfaction score over 2024",
                                "Trained 5 new joiners on the billing dispute process"]}],
}
EXTRACTED = pl.Extracted(title="Customer Success Manager", company="Northwind", requirements=[
    pl.Requirement(text="Experience handling customer calls and chats"),
    pl.Requirement(text="Experience with Salesforce or HubSpot"),
    pl.Requirement(text="Comfortable presenting to senior stakeholders"),
])
PLAN = {
    "questions": [
        {"text": "How do you handle a high volume of customer calls and chats?", "kind": "role", "requirement": 0,
         "checks": "Volume handling", "tip": "Give a number."},
        {"text": "How do you handle a high volume of customer calls and chats?", "kind": "role", "requirement": 0},   # duplicate
        {"text": "Tell me about a time you calmed an unhappy customer.", "kind": "behavioral", "checks": "Empathy"},
        {"text": "Why do you want this role?", "kind": "motivation"},
        {"text": "short", "kind": "role"},                                                                       # too short
    ],
    "gaps": [{"requirement": 2, "answer": "I have presented to the board of Acme Corp many times."}],               # invented
    "ask_them": ["What does success look like in the first 90 days?", "no"],
}
RECALL = {"stories": [{"line": 0, "prompts": ["What was the busiest day like?", "Not a question", "How did you prioritise?"]}]}


def run(c):
    return asyncio.run(c)


class FakeLLM:
    def __init__(self, by_schema):
        self.by_schema, self.calls = by_schema, []

    async def complete(self, system, user, schema):
        self.calls.append(schema.__name__)
        a = self.by_schema[schema]
        if isinstance(a, list):
            a = a.pop(0)
        if isinstance(a, Exception):
            raise a
        return a if isinstance(a, schema) else schema.model_validate(a)


def pack_llm():
    return FakeLLM({pl.Extracted: EXTRACTED, coach._Plan: PLAN, coach._Recalls: RECALL})


def profile():
    return Profile.model_validate(PROFILE)


# ── the prep pack ─────────────────────────────────────────────────────────────────────────────────────────

def test_the_pack_uses_the_candidates_own_lines_as_proof_and_counts_listed_skills():
    pack = run(coach.build_pack(pack_llm(), profile(), EXTRACTED, job_title="Customer Success Manager", company="Northwind", embed=None))
    reqs = {r["text"]: r for r in pack["requirements"]}
    assert reqs["Experience handling customer calls and chats"]["shown"] is True
    assert reqs["Experience with Salesforce or HubSpot"]["shown"] is True and reqs["Experience with Salesforce or HubSpot"]["skill"] == "Salesforce"
    assert reqs["Comfortable presenting to senior stakeholders"]["shown"] is False
    first = pack["questions"][0]
    assert first["id"] == "q1" and first["proof"][0]["text"] == "Handled about 60 customer calls and chats a day for broadband plans"
    lines = {ln for ln in PROFILE["experience"][0]["bullets"]}
    assert all(p["text"] in lines for q in pack["questions"] for p in q["proof"] if p["line"] is not None)   # quoted, never paraphrased


def test_duplicates_and_junk_questions_are_dropped_and_ask_them_is_cleaned():
    pack = run(coach.build_pack(pack_llm(), profile(), EXTRACTED, job_title="CSM", company="Northwind", embed=None))
    texts = [q["text"] for q in pack["questions"]]
    assert len(texts) == len(set(texts)) == 3 and "short" not in texts
    assert pack["askThem"] == ["What does success look like in the first 90 days?"]


def test_a_gap_answer_that_claims_something_the_profile_lacks_is_replaced():
    pack = run(coach.build_pack(pack_llm(), profile(), EXTRACTED, job_title="CSM", company="Northwind", embed=None))
    gap = next(g for g in pack["gaps"] if g["requirement"] == "Comfortable presenting to senior stakeholders")
    assert "Acme" not in gap["answer"] and gap["answer"].startswith("Be direct")


def test_stories_come_from_resume_lines_with_question_only_prompts():
    pack = run(coach.build_pack(pack_llm(), profile(), EXTRACTED, job_title="CSM", company="Northwind", embed=None))
    assert pack["stories"] and all(s["text"] in PROFILE["experience"][0]["bullets"] for s in pack["stories"])
    story = next(s for s in pack["stories"] if s["line"] == 0)
    assert story["prompts"] == ["What was the busiest day like?", "How did you prioritise?"]   # non-questions dropped
    assert all(p.endswith("?") for s in pack["stories"] for p in s["prompts"])


def test_no_usable_questions_is_an_error_so_the_run_is_refunded():
    llm = FakeLLM({pl.Extracted: EXTRACTED, coach._Plan: {"questions": [{"text": "x"}]}, coach._Recalls: RECALL})
    with pytest.raises(LLMBadOutputError):
        run(coach.build_pack(llm, profile(), EXTRACTED, job_title="CSM", company=None, embed=None))


# ── the rubric ────────────────────────────────────────────────────────────────────────────────────────────

BEHAVIORAL = {"text": "Tell me about a time you calmed an unhappy customer.", "kind": "behavioral"}


def test_a_structured_specific_first_person_answer_scores_far_above_a_vague_one():
    vague = coach.rubric(BEHAVIORAL, "Basically we had, like, an angry customer and you know the team sorted it out.")
    strong = coach.rubric(BEHAVIORAL, (
        "At Brightline Telecom a customer called because their bill was wrong for the third month and they wanted to leave. "
        "I needed to fix the bill and keep them as a customer. I listened, checked the last three invoices, found a duplicate "
        "charge of 40 dollars, refunded it and set a reminder to check the next bill. As a result they stayed, and my "
        "satisfaction score that month was 4.8 out of 5. " * 2))
    assert strong["overall"] >= vague["overall"] + 35
    assert vague["missing"] and vague["fillers"] >= 3 and vague["scores"]["ownership"] < 50
    assert strong["star"] == {"situation": True, "task": True, "action": True, "result": True}
    assert coach.rubric(BEHAVIORAL, "x y z") == coach.rubric(BEHAVIORAL, "x y z")              # deterministic


# ── feedback ──────────────────────────────────────────────────────────────────────────────────────────────

ANSWER = "Once a customer was angry about a wrong bill. I listened and fixed it and they stayed with us."


def test_feedback_keeps_a_rewrite_with_placeholders_and_withholds_one_that_invents_a_number():
    good = {"strengths": ["Ownership"], "fixes": ["a", "b", "c"],
            "improved": "A customer called upset about a wrong bill. I listened, checked [what you checked] and fixed it, and they stayed."}
    out = run(coach.feedback(FakeLLM({coach._Feedback: good}), profile(), BEHAVIORAL, ANSWER, job_title="CSM", company="Northwind"))
    assert out["improved"] and out["placeholders"] == ["[what you checked]"] and not out["improvedWithheld"]
    bad = {"strengths": [], "fixes": ["a"], "improved": "I fixed the bill and saved the company 90,000 dollars in churn that year."}
    llm = FakeLLM({coach._Feedback: [bad, bad]})
    out = run(coach.feedback(llm, profile(), BEHAVIORAL, ANSWER, job_title="CSM", company="Northwind"))
    assert out["improved"] == "" and out["improvedWithheld"] and llm.calls == ["_Feedback", "_Feedback"]   # retried once
    assert out["overall"] == coach.rubric(BEHAVIORAL, ANSWER)["overall"]                     # the score is the code's


# ── service: runs, credits, isolation ─────────────────────────────────────────────────────────────────────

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
    monkeypatch.setattr(task_dispatch, "send", lambda name, args=(), **kw: calls.append((name, list(args))) or True)
    monkeypatch.setattr(llm_mod, "llm_configured", lambda: True)
    return calls


def user(db, credits=100):
    u = User(email=f"u-{uuid.uuid4().hex[:8]}@example.com", hashed_password="x", credits_balance=credits, is_active=True)
    db.add(u)
    db.commit()
    return u


def job(db):
    j = Job(job_id=f"j-{uuid.uuid4().hex}", title="Customer Success Manager", company="Northwind",
            description="Own customer accounts. Experience with Salesforce. Present to senior stakeholders.", url="https://x")
    db.add(j)
    db.commit()
    return j


def balance(db, u):
    db.refresh(u)
    return u.credits_balance


def prepared(db, sent, monkeypatch):
    u, j = user(db), job(db)
    rs.save_profile(db, u, PROFILE)
    monkeypatch.setattr("src.jobify.resume.tailoring.posting_cache.read", lambda llm, posting, today=None: llm.complete("", "", pl.Extracted))
    tid = service.start(db, u, j.id)["task"]["id"]
    run(rs.run_task(db, tid, llm=pack_llm()))
    return u, j


def test_the_prep_pack_is_a_paid_queued_run_built_once(db, sent, monkeypatch):
    u, j = user(db), job(db)
    with pytest.raises(Exception) as e:
        service.start(db, u, j.id)
    assert e.value.status_code == 422                                            # no resume yet
    u, j = prepared(db, sent, monkeypatch)
    assert balance(db, u) == 100 - service.costs()["prep"] and sent[-1][0] == "src.tasks.run_resume_task"
    st = service.state(db, u, j.id)
    assert st["status"] == "done" and len(st["pack"]["questions"]) == 3 and st["readiness"] == 0
    assert service.start(db, u, j.id)["status"] == "done" and balance(db, u) == 90   # asking again is free


def test_a_failed_prep_run_restores_the_credits(db, sent, monkeypatch):
    u, j = user(db), job(db)
    rs.save_profile(db, u, PROFILE)
    monkeypatch.setattr("src.jobify.resume.tailoring.posting_cache.read", lambda llm, posting, today=None: llm.complete("", "", pl.Extracted))
    tid = service.start(db, u, j.id)["task"]["id"]
    run(rs.run_task(db, tid, llm=FakeLLM({pl.Extracted: LLMUnavailableError("down")})))
    assert balance(db, u) == 100 and service.state(db, u, j.id)["status"] == "failed"


def test_practice_charges_scores_and_tracks_readiness(db, sent, monkeypatch):
    u, j = prepared(db, sent, monkeypatch)
    fb = {"strengths": ["Clear"], "fixes": ["a", "b", "c"], "improved": "I listened and fixed the bill, and they stayed with us."}
    out = run(service.practice(db, u, j.id, "q2", ANSWER, llm=FakeLLM({coach._Feedback: fb})))
    assert out["creditsCharged"] == 2 and not out["restored"] and out["feedback"]["fixes"] == ["a", "b", "c"]
    assert balance(db, u) == 88 and out["attempts"]["q2"][0]["score"] == out["feedback"]["overall"]
    assert out["readiness"] == round(out["feedback"]["overall"] / 3)
    rec = db.query(InterviewAnswer).one()
    assert rec.answer == ANSWER and service.answer_detail(db, u, j.id, rec.id)["feedback"]["overall"] == rec.score


def test_when_the_ai_feedback_fails_the_credits_come_back_and_the_score_is_still_shown(db, sent, monkeypatch):
    u, j = prepared(db, sent, monkeypatch)
    out = run(service.practice(db, u, j.id, "q2", ANSWER, llm=FakeLLM({coach._Feedback: LLMUnavailableError("busy")})))
    assert out["restored"] and out["creditsCharged"] == 0 and out["error"] and out["feedback"]["overall"] >= 0
    assert balance(db, u) == 90
    assert db.query(CreditTransaction).filter_by(user_id=u.id, action="interview_answer_refund").count() == 1


def test_practice_validates_the_question_the_answer_and_credits(db, sent, monkeypatch):
    u, j = prepared(db, sent, monkeypatch)
    for qid, answer, code in (("q99", ANSWER, 404), ("q1", "too short", 422)):
        with pytest.raises(Exception) as e:
            run(service.practice(db, u, j.id, qid, answer, llm=FakeLLM({})))
        assert e.value.status_code == code
    u.credits_balance = 1
    db.commit()
    with pytest.raises(Exception) as e:
        run(service.practice(db, u, j.id, "q1", ANSWER, llm=FakeLLM({})))
    assert e.value.status_code == 402 and balance(db, u) == 1


def test_one_users_pack_and_answers_are_invisible_to_another(db, sent, monkeypatch):
    u, j = prepared(db, sent, monkeypatch)
    other = user(db)
    st = service.state(db, other, j.id)
    assert st["status"] == "none" and "pack" not in st and st["attempts"] == {}
    rec = InterviewAnswer(user_id=u.id, job_id=j.id, question_id="q1", answer=ANSWER, result="{}", score=50)
    db.add(rec)
    db.commit()
    with pytest.raises(Exception) as e:
        service.answer_detail(db, other, j.id, rec.id)
    assert e.value.status_code == 404
    with pytest.raises(Exception) as e:
        run(service.practice(db, other, j.id, "q1", ANSWER, llm=FakeLLM({})))
    assert e.value.status_code == 404


def test_the_overview_lists_interview_stage_applications_and_prepped_jobs(db, sent, monkeypatch):
    u, j = prepared(db, sent, monkeypatch)
    j2 = job(db)
    db.add(Application(user_id=u.id, job_id=j2.id, kanban_stage="interview", company="Northwind", position="CSM"))
    db.add(Application(user_id=u.id, job_id=job(db).id, kanban_stage="applied", company="X", position="Y"))
    db.commit()
    items = {i["jobId"]: i for i in service.overview(db, u)["items"]}
    assert set(items) == {j.id, j2.id}
    assert items[j2.id]["interviewStage"] and not items[j2.id]["prepared"]
    assert items[j.id]["prepared"] and items[j.id]["questions"] == 3


def test_the_prep_run_uses_the_resume_queue_kind_interview(db, sent, monkeypatch):
    u, j = prepared(db, sent, monkeypatch)
    t = db.query(ResumeTask).one()
    assert (t.kind, t.status, t.credits_charged) == ("interview", "done", service.costs()["prep"]) and "likely questions" in t.reply
    assert json.loads(db.query(InterviewPrep).one().pack)["version"] == 1


# ── API ───────────────────────────────────────────────────────────────────────────────────────────────────

def test_every_route_needs_a_login(supabase_auth):
    from src.api.customer_app import app

    async def go(method, path, **kw):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
            return await c.request(method, path, **kw)
    for method, path, kw in (("GET", "/api/me/interviews", {}), ("GET", "/api/jobs/1/interview", {}),
                             ("POST", "/api/jobs/1/interview", {}),
                             ("POST", "/api/jobs/1/interview/answers", {"json": {"questionId": "q1", "answer": ANSWER}}),
                             ("GET", "/api/jobs/1/interview/answers/1", {})):
        assert asyncio.run(go(method, path, **kw)).status_code == 401, path
    assert get_db                                                                 # imported for parity with other API tests
