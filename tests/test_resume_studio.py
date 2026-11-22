"""Resume studio: profile storage, paid import/tailor/refine runs (charge, refund, idempotency), edit/undo, API."""
import asyncio
import json
import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.database import get_db
from src.jobify.resume import studio as rs
from src.jobify.resume.tailoring import intake, resume_parse, revise
from src.jobify.resume.tailoring import llm as llm_mod
from src.jobify.resume.tailoring import pipeline as pl
from src.models import Base, CandidateProfile, CreditTransaction, Job, ResumeProfile, ResumeTask, TailoredResume, User
from src.services import catalog_fetch, task_dispatch


def run(c):
    return asyncio.run(c)


PROFILE = {
    "basics": {"name": "Jane Doe", "headline": "Backend engineer", "city": "Pune", "country": "India", "email": "jane@example.com"},
    "skills": [{"id": "s1", "name": "Python"}, {"id": "s2", "name": "FastAPI"}],
    "experience": [{"id": "e1", "role": "Backend Engineer", "company": "Northwind", "start": "Jan 2020", "current": True,
                    "bullets": ["Cut API latency by 40%", "Led a team of 4"], "skill_ids": ["s1", "s2"]}],
}

EXTRACTED = pl.Extracted(role="Backend Engineer", company="Initech",
                         requirements=[pl.Requirement(text="Python", kind="skill", skill="Python")])


class FakeLLM:
    """Answers by schema type; records what it was asked."""

    def __init__(self, by_schema):
        self.by_schema, self.calls = by_schema, []

    async def complete(self, system, user, schema):
        self.calls.append(schema.__name__)
        a = self.by_schema[schema]
        if isinstance(a, Exception):
            raise a
        return a if isinstance(a, schema) else schema.model_validate(a)


def tailor_llm(summary="Backend engineer who cut API latency by 40% using Python.", retry=""):
    return FakeLLM({
        pl.Extracted: EXTRACTED,
        pl._Picks: {"matches": []},
        pl.Draft: {"summary": summary, "skills": ["Python", "FastAPI"],
                   "roles": [{"id": "e1", "bullets": [{"text": "Cut API latency by 40%", "source": 0}, {"text": "Led a team of 4", "source": 1}]}]},
        pl._Summary: {"summary": retry},
    })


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
    monkeypatch.setattr(catalog_fetch, "request_fetch", lambda db, **kw: {})
    monkeypatch.setattr(llm_mod, "llm_configured", lambda: True)
    return calls


def user(db, credits=100, email=None):
    u = User(email=email or f"u-{uuid.uuid4().hex[:8]}@example.com", hashed_password="x", credits_balance=credits, is_active=True)
    db.add(u)
    db.commit()
    return u


def job(db, title="Backend Engineer", company="Initech", description="We need Python. Build APIs."):
    j = Job(job_id=f"j-{uuid.uuid4().hex}", title=title, company=company, description=description, url="https://x")
    db.add(j)
    db.commit()
    return j


def balance(db, u):
    db.refresh(u)
    return u.credits_balance


class ASGITestClient:
    def __init__(self, app):
        self.app = app

    def request(self, method, path, **kwargs):
        async def send():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=self.app), base_url="http://test"
            ) as client:
                return await client.request(method, path, **kwargs)

        return asyncio.run(send())

    def get(self, path, **kwargs):
        return self.request("GET", path, **kwargs)

    def post(self, path, **kwargs):
        return self.request("POST", path, **kwargs)

    def put(self, path, **kwargs):
        return self.request("PUT", path, **kwargs)

    def patch(self, path, **kwargs):
        return self.request("PATCH", path, **kwargs)


# ---- profile ---------------------------------------------------------------------------------------------

def test_profile_parser_keeps_slash_skills_intact():
    profile = resume_parse.parse("Skills\nPython, CI/CD, UI/UX, Go / SQL")
    names = {skill.name for skill in profile.skills}
    assert {"Python", "CI/CD", "UI/UX", "SQL"} <= names
    assert not names & {"CI", "CD", "UI", "UX"}


def test_save_and_read_back_a_profile(db):
    u = user(db)
    saved = rs.save_profile(db, u, PROFILE)
    assert saved.usable()
    again, source = rs.get_profile(db, u)
    assert source == "saved" and again.basics.name == "Jane Doe" and again.experience[0].bullets[0] == "Cut API latency by 40%"


def test_missing_and_duplicate_ids_are_repaired_and_bullets_trimmed(db):
    u = user(db)
    data = {**PROFILE, "experience": [{"id": "", "role": "A", "bullets": ["  x  ", " "]}, {"id": "", "role": "B"}]}
    saved = rs.save_profile(db, u, data)
    ids = [e.id for e in saved.experience]
    assert all(ids) and len(set(ids)) == 2 and saved.experience[0].bullets == ["x"]


@pytest.mark.parametrize("data,status", [
    ({"skills": [{"id": str(i), "name": f"s{i}"} for i in range(201)]}, 422),
    ({"experience": [{"id": "e", "bullets": ["b"] * 16}]}, 422),
    ({"basics": "not an object"}, 422),
    ({"basics": {"summary": "x" * 200_000}}, 413),
])
def test_invalid_or_oversized_profiles_are_rejected(db, data, status):
    with pytest.raises(Exception) as e:
        rs.save_profile(db, user(db), data)
    assert e.value.status_code == status


def test_bootstrap_uses_what_jobify_already_knows(db):
    from src.models import CandidateExperience, CandidateProfile

    u = user(db)
    cp = CandidateProfile(user_identifier=f"user_{u.id}", full_name="Jane Doe", email="jane@example.com", headline="Engineer",
                          skills=json.dumps(["Python", "Go"]), location="Pune")
    db.add(cp)
    db.flush()
    db.add(CandidateExperience(profile_id=cp.id, company="Northwind", title="Dev", start_date="Jan 2020", is_current=True,
                               achievements=json.dumps(["Shipped X"]), technologies=json.dumps(["python"])))
    db.commit()
    p, source = rs.get_profile(db, u)
    assert source == "bootstrap" and p.basics.name == "Jane Doe" and [s.name for s in p.skills] == ["Python", "Go"]
    assert p.experience[0].bullets == ["Shipped X"] and p.experience[0].skill_ids == ["s1"] and p.experience[0].current


# ---- tailor: charging and running ------------------------------------------------------------------------

def test_tailor_needs_a_usable_profile_a_model_and_credits_in_that_order(db, sent, monkeypatch):
    u, j = user(db, credits=3), job(db)
    with pytest.raises(Exception) as e:
        rs.start_tailor(db, u, j.id)
    assert e.value.status_code == 422                                           # no profile yet
    rs.save_profile(db, u, PROFILE)
    monkeypatch.setattr(llm_mod, "llm_configured", lambda: False)
    with pytest.raises(Exception) as e:
        rs.start_tailor(db, u, j.id)
    assert e.value.status_code == 503 and balance(db, u) == 3                   # refused before charging
    monkeypatch.setattr(llm_mod, "llm_configured", lambda: True)
    with pytest.raises(Exception) as e:
        rs.start_tailor(db, u, j.id)
    assert e.value.status_code == 402 and db.query(ResumeTask).count() == 0 and sent == []


def test_tailor_charges_once_queues_and_is_idempotent_while_running(db, sent):
    u, j = user(db), job(db)
    rs.save_profile(db, u, PROFILE)
    first = rs.start_tailor(db, u, j.id)
    assert first["status"] == "queued" and balance(db, u) == 90 and sent == [("src.tasks.run_resume_task", [first["task"]["id"]])]
    again = rs.start_tailor(db, u, j.id)
    assert again["task"]["id"] == first["task"]["id"] and balance(db, u) == 90 and len(sent) == 1


def test_a_finished_tailor_stores_the_resume_and_further_requests_are_free(db, sent):
    u, j = user(db), job(db)
    rs.save_profile(db, u, PROFILE)
    tid = rs.start_tailor(db, u, j.id)["task"]["id"]
    out = run(rs.run_task(db, tid, llm=tailor_llm()))
    assert out == {"status": "done", "refunded": False}
    state = rs.get_state(db, u, j.id)
    assert state["status"] == "done" and balance(db, u) == 90
    units = {x["id"]: x for x in state["resume"]["units"]}
    assert units["summary"]["text"].startswith("Backend engineer") and "unverified" not in units["summary"]
    assert units["skills"]["text"] == "Python · FastAPI"
    assert state["resume"]["match"]["items"][0]["result"] == "covered"
    assert rs.start_tailor(db, u, j.id)["status"] == "done" and balance(db, u) == 90     # no second charge


def test_invented_facts_in_the_model_answer_never_reach_the_finished_resume(db, sent):
    u, j = user(db), job(db)
    rs.save_profile(db, u, PROFILE)
    tid = rs.start_tailor(db, u, j.id)["task"]["id"]
    run(rs.run_task(db, tid, llm=tailor_llm("Led engineering at Google and grew revenue by 250%.", retry="Ten years at Stripe.")))
    summary = {x["id"]: x for x in rs.get_state(db, u, j.id)["resume"]["units"]}["summary"]
    assert "Google" not in summary["text"] and "Stripe" not in summary["text"] and "250" not in summary["text"]
    assert summary["text"].startswith("Backend engineer") and "unverified" not in summary


def test_model_failure_refunds_exactly_once(db, sent):
    u, j = user(db), job(db)
    rs.save_profile(db, u, PROFILE)
    tid = rs.start_tailor(db, u, j.id)["task"]["id"]
    out = run(rs.run_task(db, tid, llm=FakeLLM({pl.Extracted: llm_mod.LLMBadOutputError("junk")})))
    assert out["status"] == "failed" and balance(db, u) == 100
    state = rs.get_state(db, u, j.id)
    assert state["status"] == "failed" and "refunded" in state["task"]["error"]
    run(rs.run_task(db, tid, llm=tailor_llm()))                                 # a retried task must not run or refund again
    assert balance(db, u) == 100 and db.query(CreditTransaction).filter_by(user_id=u.id, action="resume_tailor_refund").count() == 1
    assert rs.start_tailor(db, u, j.id)["status"] == "queued" and balance(db, u) == 90    # the user may try again


def test_regenerate_charges_again_keeps_history_and_replaces_the_resume(db, sent):
    u, j = user(db), job(db)
    rs.save_profile(db, u, PROFILE)
    run(rs.run_task(db, rs.start_tailor(db, u, j.id)["task"]["id"], llm=tailor_llm("First version.")))
    rs.start_tailor(db, u, j.id, regenerate=True)
    assert balance(db, u) == 80
    run(rs.run_task(db, db.query(ResumeTask).order_by(ResumeTask.id.desc()).first().id, llm=tailor_llm("Second version.")))
    state = rs.get_state(db, u, j.id)
    assert {x["id"]: x["text"] for x in state["resume"]["units"]}["summary"] == "Second version."
    assert state["resume"]["canUndo"]
    assert {x["id"]: x["text"] for x in rs.undo(db, u, j.id)["units"]}["summary"] == "First version."


def test_a_stuck_run_is_failed_and_refunded_when_next_read(db, sent):
    u, j = user(db), job(db)
    rs.save_profile(db, u, PROFILE)
    tid = rs.start_tailor(db, u, j.id)["task"]["id"]
    db.get(ResumeTask, tid).created_at = datetime.now(UTC).replace(tzinfo=None) - timedelta(minutes=30)
    db.commit()
    assert rs.get_state(db, u, j.id)["status"] == "failed" and balance(db, u) == 100


class SlowLLM:
    """Never answers in time: stands in for a model that is still thinking."""

    async def complete(self, system, user, schema):
        await asyncio.sleep(30)


def test_a_run_past_the_deadline_fails_fast_and_refunds(db, sent, monkeypatch):
    monkeypatch.setattr(rs.settings, "resume_run_deadline_s", 0.2)
    u, j = user(db), job(db)
    rs.save_profile(db, u, PROFILE)
    tid = rs.start_tailor(db, u, j.id)["task"]["id"]
    began = datetime.now(UTC)
    out = run(rs.run_task(db, tid, llm=SlowLLM()))
    assert (datetime.now(UTC) - began).total_seconds() < 5                     # the user sees a result, not an endless spinner
    assert out == {"status": "failed", "refunded": True} and balance(db, u) == 100
    state = rs.get_state(db, u, j.id)
    assert state["status"] == "failed" and "too slow" in state["task"]["error"]


def test_a_failed_refine_reports_its_error_and_keeps_the_resume(db, sent, monkeypatch):
    monkeypatch.setattr(rs.settings, "resume_run_deadline_s", 0.2)
    u, j = user(db), job(db)
    rs.save_profile(db, u, PROFILE)
    run(rs.run_task(db, rs.start_tailor(db, u, j.id)["task"]["id"], llm=tailor_llm()))
    tid = rs.start_refine(db, u, j.id, "Lead with my API work")["task"]["id"]
    run(rs.run_task(db, tid, llm=SlowLLM()))
    state = rs.get_state(db, u, j.id)
    assert state["status"] == "done" and state["resume"]                        # the earlier resume stays
    assert state["task"]["kind"] == "refine" and state["task"]["status"] == "failed" and state["task"]["error"]


def test_the_server_reaps_a_stuck_run_before_the_frontend_stops_polling():
    # ResumePage/AtsReview poll for POLL_MAX x 3 s = 240 s; a run killed by the worker must be resolved before that.
    stale, deadline, worker_limit = rs.STALE_AFTER.total_seconds(), float(rs.settings.resume_run_deadline_s), 150.0
    assert stale < 240
    assert stale > max(deadline, worker_limit)          # never reap a run still allowed to finish (both count from its start)


def test_resume_runs_turn_model_reasoning_off(monkeypatch):
    from src.jobify.chat import providers

    monkeypatch.setattr(providers.settings, "chat_provider", "openrouter,ollama")
    monkeypatch.setattr(providers.settings, "openrouter_api_key", "k")
    monkeypatch.setattr(providers.settings, "chat_reasoning", True)               # even when chat may think
    monkeypatch.setattr(providers.settings, "chat_timeout_s", 60.0)
    chain = llm_mod._tuned_provider().providers
    by = {p.name: p for p in chain}
    assert by["openrouter"].extra_body["reasoning"] == {"enabled": False, "exclude": True}
    assert by["ollama"].extra_body["reasoning_effort"] == "none"
    assert all(p.timeout_s <= providers.settings.tailor_chunk_timeout_s for p in chain)
    assert providers.get_chat_provider().providers[0].extra_body["reasoning"] == {"exclude": True}   # chat itself unchanged


def test_too_many_active_runs_is_a_429(db, sent):
    u = user(db)
    rs.save_profile(db, u, PROFILE)
    for _ in range(rs.MAX_ACTIVE_PER_USER):
        rs.start_tailor(db, u, job(db).id)
    with pytest.raises(Exception) as e:
        rs.start_tailor(db, u, job(db).id)
    assert e.value.status_code == 429


def test_queue_failure_refunds_and_reports_503(db, monkeypatch):
    monkeypatch.setattr(task_dispatch, "send", lambda *a, **k: False)
    monkeypatch.setattr(llm_mod, "llm_configured", lambda: True)
    u, j = user(db), job(db)
    rs.save_profile(db, u, PROFILE)
    with pytest.raises(Exception) as e:
        rs.start_tailor(db, u, j.id)
    assert e.value.status_code == 503 and balance(db, u) == 100


# ---- refine, edit, undo ----------------------------------------------------------------------------------

def written(db, sent):
    u, j = user(db), job(db)
    rs.save_profile(db, u, PROFILE)
    run(rs.run_task(db, rs.start_tailor(db, u, j.id)["task"]["id"], llm=tailor_llm()))
    sent.clear()
    return u, j


def refine_llm(**answer):
    return FakeLLM({revise._Answer: answer})


def run_last(db, llm):
    return run(rs.run_task(db, db.query(ResumeTask).order_by(ResumeTask.id.desc()).first().id, llm=llm))


def test_refine_that_changes_something_keeps_the_charge_and_is_undoable(db, sent):
    u, j = written(db, sent)
    state = rs.start_refine(db, u, j.id, "make the summary shorter")
    assert state["status"] == "queued" and balance(db, u) == 88                 # 100 - 10 tailor - 2 refine
    out = run_last(db, refine_llm(reply="Shortened.", edits=[{"unitId": "summary", "text": "Python backend engineer."}]))
    assert out == {"status": "done", "refunded": False}
    state = rs.get_state(db, u, j.id)
    assert {x["id"]: x["text"] for x in state["resume"]["units"]}["summary"] == "Python backend engineer."
    assert state["resume"]["lastReply"] == "Shortened." and balance(db, u) == 88
    undone = rs.undo(db, u, j.id)
    assert {x["id"]: x["text"] for x in undone["units"]}["summary"].startswith("Backend engineer who cut")


def test_a_declined_or_no_op_refine_is_refunded(db, sent):
    u, j = written(db, sent)
    rs.start_refine(db, u, j.id, "say I know Kubernetes")
    out = run_last(db, refine_llm(reply="Add Kubernetes to your profile first.", declined=True))
    assert out["refunded"] is True and balance(db, u) == 90
    state = rs.get_state(db, u, j.id)
    assert state["resume"]["lastReply"].startswith("Add Kubernetes") and state["task"]["refunded"]


def test_refine_validates_the_request_and_needs_an_existing_resume(db, sent):
    u, j = user(db), job(db)
    with pytest.raises(Exception) as e:
        rs.start_refine(db, u, j.id, "shorter please")
    assert e.value.status_code == 404
    u2, j2 = written(db, sent)
    for bad in ("", "  ", "x" * 1001):
        with pytest.raises(Exception) as e:
            rs.start_refine(db, u2, j2.id, bad)
        assert e.value.status_code == 422


def test_a_users_own_edit_is_free_guarded_and_undoable(db, sent):
    u, j = written(db, sent)
    out = rs.edit_unit(db, u, j.id, "summary", "Engineer at Stripe handling 9 regions.")
    summary = {x["id"]: x for x in out["units"]}["summary"]
    assert summary["text"].startswith("Engineer at Stripe") and {"Stripe", "9"} <= set(summary["unverified"])
    assert balance(db, u) == 90
    clean = rs.edit_unit(db, u, j.id, "summary", "Python backend engineer.")
    assert "unverified" not in {x["id"]: x for x in clean["units"]}["summary"]
    with pytest.raises(Exception) as e:
        rs.edit_unit(db, u, j.id, "nope", "x")
    assert e.value.status_code == 404
    assert {x["id"]: x["text"] for x in rs.undo(db, u, j.id)["units"]}["summary"].startswith("Engineer at Stripe")


def test_undo_with_nothing_to_undo_is_a_409(db, sent):
    u, j = written(db, sent)
    with pytest.raises(Exception) as e:
        rs.undo(db, u, j.id)
    assert e.value.status_code == 409


# ---- import ----------------------------------------------------------------------------------------------

RESUME = ("Jane Doe\nBackend Engineer | Pune, India | jane@example.com\nExperience\n"
          "Northwind Logistics - Backend Engineer, Jan 2020 - Present\n- Cut API latency by 40% across 12 services\n"
          "Skills: Python, FastAPI")
UNREADABLE_RESUME = "An unstructured note describing interests and personal goals without resume sections. " * 4


def import_answer(text=RESUME):
    lines = intake.logical_lines(text)
    bullet = next(i for i, line in enumerate(lines, start=1) if line.bullet and "Cut API latency" in line.text)
    return {
        "name": "Jane Doe",
        "headline": "Backend Engineer",
        "email": "jane@example.com",
        "city": "Pune",
        "skills": ["Python", "FastAPI"],
        "experience": [{
            "role": "Backend Engineer",
            "company": "Northwind Logistics",
            "start": "Jan 2020",
            "end": "Present",
            "current": True,
            "lines": [bullet],
            "skills": ["Python", "FastAPI"],
        }],
    }


def used_free_import(db, u):
    db.add(ResumeTask(user_id=u.id, kind="import", status="done", credits_charged=0))
    db.commit()


def test_the_first_successful_import_is_free_then_it_costs_credits(db, sent):
    u = user(db)
    first = rs.start_import(db, u, RESUME)
    task = first["task"]
    assert first["profile"]["basics"]["name"] == "Jane Doe"
    assert task["creditsCharged"] == 0 and balance(db, u) == 100
    run(rs.run_task(db, task["id"], llm=FakeLLM({intake.LineProposal: import_answer()})))
    assert db.get(ResumeTask, task["id"]).status == "done"
    second = rs.start_import(db, u, RESUME)
    assert second["task"]["creditsCharged"] == 5 and balance(db, u) == 95


def test_a_failed_free_import_keeps_the_gift_for_the_next_try(db, sent):
    u = user(db)
    first = rs.start_import(db, u, UNREADABLE_RESUME)
    t = first["task"]
    run(rs.run_task(db, t["id"], llm=FakeLLM({intake.LineProposal: {"name": "Somebody Else"}})))
    assert db.get(ResumeTask, t["id"]).status != "done"
    assert rs.start_import(db, u, UNREADABLE_RESUME)["task"]["creditsCharged"] == 0


def test_import_persists_the_profile_and_clears_transient_task_text(db, sent):
    u = user(db)
    used_free_import(db, u)
    result = rs.start_import(db, u, RESUME)
    task = result["task"]
    assert balance(db, u) == 95 and sent[0][0] == "src.tasks.run_resume_task"
    assert db.query(ResumeProfile).count() == 1
    assert result["profile"]["basics"]["name"] == "Jane Doe"
    out = run(rs.run_task(db, task["id"], llm=FakeLLM({intake.LineProposal: import_answer()})))
    assert out == {"status": "done", "refunded": False}
    p, source = rs.get_profile(db, u)
    assert source == "saved" and [e.company for e in p.experience] == ["Northwind Logistics"]
    assert p.experience[0].bullets == ["Cut API latency by 40% across 12 services"]
    assert {"Python", "FastAPI"} <= {s.name for s in p.skills}
    done = db.get(ResumeTask, task["id"])
    assert done.payload is None and "1 roles" in done.reply                      # the resume text isn't kept
    assert "source_text" not in ResumeProfile.__table__.columns


def test_quick_read_is_saved_and_synced_without_waiting_for_ai(db, sent, monkeypatch):
    monkeypatch.setattr(llm_mod, "llm_configured", lambda: False)
    u = user(db)

    result = rs.start_import(db, u, RESUME)

    saved = db.query(ResumeProfile).filter_by(user_id=u.id).one()
    matching = db.query(CandidateProfile).filter_by(user_identifier=f"user_{u.id}").one()
    assert result["task"] is None and result["profile"]["basics"]["name"] == "Jane Doe"
    assert result["notice"].startswith("Your resume was read and saved.")
    assert "Python" in json.loads(matching.skills) and "FastAPI" in json.loads(matching.skills)
    assert json.loads(matching.target_roles) == ["Backend Engineer"]
    assert result["insights"]["numbers"]["roles"] == 1
    assert result["insights"]["numbers"]["quantified"] >= 1
    assert result["insights"]["strengths"]
    assert '"Jane Doe"' in saved.data


def test_import_saves_a_skills_only_read_even_when_no_name_or_role_is_recognized(db, sent, monkeypatch):
    monkeypatch.setattr(llm_mod, "llm_configured", lambda: False)
    u = user(db)
    text = ("Technical Skills\nPython, FastAPI, PostgreSQL, Docker, AWS and SQL\n"
            "Experienced in backend engineering and production systems for several years.\n"
            "Cloud-native services, relational databases, distributed systems and automation.")

    result = rs.start_import(db, u, text, ai=False)

    saved = db.query(ResumeProfile).filter_by(user_id=u.id).one()
    assert result["task"] is None and result["source"] == "saved"
    assert {s["name"] for s in result["profile"]["skills"]} >= {"Python", "FastAPI", "PostgreSQL"}
    assert saved.data


def test_a_skills_only_file_never_replaces_a_real_profile(db, sent, monkeypatch):
    monkeypatch.setattr(llm_mod, "llm_configured", lambda: False)
    u = user(db)
    rs.save_profile(db, u, PROFILE)
    text = ("Technical Skills\nPython, FastAPI, PostgreSQL, Docker, AWS and SQL\n"
            "Experienced in backend engineering and production systems for several years.\n"
            "Cloud-native services, relational databases, distributed systems and automation.")

    result = rs.start_import(db, u, text, ai=False)

    kept = rs.get_profile(db, u)[0]
    assert kept.basics.name == "Jane Doe" and kept.experience and "kept" in result["notice"]
    assert result["task"] is None and result["sync"]["skillsAdded"] >= 1        # the skills still reach Jobs matching


def test_quick_read_still_succeeds_when_ai_credits_are_exhausted(db, sent):
    u = user(db, credits=1)
    used_free_import(db, u)

    result = rs.start_import(db, u, RESUME)

    assert result["profile"]["basics"]["name"] == "Jane Doe"
    assert result["task"] is None and "credits" in result["notice"].lower()
    assert balance(db, u) == 1
    assert db.query(ResumeProfile).filter_by(user_id=u.id).count() == 1


def test_an_import_that_finds_nothing_is_refunded_and_leaves_the_profile_alone(db, sent):
    u = user(db)
    used_free_import(db, u)
    rs.save_profile(db, u, PROFILE)
    task = rs.start_import(db, u, UNREADABLE_RESUME)["task"]
    out = run(rs.run_task(db, task["id"], llm=FakeLLM({intake.LineProposal: {"name": "Somebody Else"}})))
    assert out["refunded"] is True and balance(db, u) == 100
    assert rs.get_profile(db, u)[0].basics.name == "Jane Doe"


def test_import_rejects_tiny_text_before_charging(db, sent):
    u = user(db)
    with pytest.raises(Exception) as e:
        rs.start_import(db, u, "too short")
    assert e.value.status_code == 422 and balance(db, u) == 100


# ---- API -------------------------------------------------------------------------------------------------

@pytest.fixture
def client(db, supabase_auth, sent):
    from main import app

    app.dependency_overrides[get_db] = lambda: db
    yield ASGITestClient(app)
    app.dependency_overrides.pop(get_db, None)


def test_every_route_needs_a_login(client, db):
    j = job(db)
    for method, path in (("get", "/api/me/resume-profile"), ("put", "/api/me/resume-profile"),
                         ("get", f"/api/jobs/{j.id}/resume"), ("post", f"/api/jobs/{j.id}/resume"),
                         ("post", f"/api/jobs/{j.id}/resume/refine"), ("post", f"/api/jobs/{j.id}/resume/undo"),
                         ("patch", f"/api/jobs/{j.id}/resume/units/summary"), ("get", "/api/me/resume-tasks/1")):
        assert getattr(client, method)(path).status_code == 401, (method, path)


def test_api_flow_validation_and_isolation(client, db, supabase_auth):
    j = job(db)
    a = supabase_auth.headers("user_ra", "ra@example.com")
    b = supabase_auth.headers("user_rb", "rb@example.com")
    got = client.get("/api/me/resume-profile", headers=a).json()
    assert got["source"] == "bootstrap" and got["usable"] is False and got["costs"] == {"import": 5, "tailor": 10, "refine": 2, "review": 5}

    assert client.post(f"/api/jobs/{j.id}/resume", headers=a).status_code == 422             # profile not usable yet
    assert client.put("/api/me/resume-profile", headers=a, json=PROFILE).json()["usable"] is True
    res = client.post(f"/api/jobs/{j.id}/resume", headers=a)
    assert res.status_code == 202 and res.json()["status"] == "queued"
    assert client.get(f"/api/jobs/{j.id}/resume", headers=a).json()["status"] == "queued"
    assert client.get(f"/api/jobs/{j.id}/resume", headers=b).json()["status"] == "none"       # B can't see A's run
    tid = res.json()["task"]["id"]
    assert client.get(f"/api/me/resume-tasks/{tid}", headers=a).status_code == 200
    assert client.get(f"/api/me/resume-tasks/{tid}", headers=b).status_code == 404

    assert client.post("/api/jobs/987654/resume", headers=a).status_code in (404, 409, 422)
    assert client.post(f"/api/jobs/{j.id}/resume/refine", headers=a, json={"request": "ok"}).status_code in (404, 422)
    assert client.put("/api/me/resume-profile", headers=b, json={"skills": [{"id": str(i), "name": "x"} for i in range(500)]}).status_code == 422


def test_api_402_when_out_of_credits(client, db, supabase_auth):
    j = job(db)
    h = supabase_auth.headers("user_rp", "rp@example.com")
    client.put("/api/me/resume-profile", headers=h, json=PROFILE)
    u = db.query(User).filter_by(auth_user_id="user_rp").one()
    u.credits_balance = 1
    db.commit()
    res = client.post(f"/api/jobs/{j.id}/resume", headers=h)
    assert res.status_code == 402 and res.json()["error"]["code"] == "CREDITS_REQUIRED"


def test_api_import_uploads_a_text_file_and_queues_it(client, db, supabase_auth):
    h = supabase_auth.headers("user_ri", "ri@example.com")
    res = client.post("/api/me/resume-profile/import", headers=h, files={"file": ("cv.txt", RESUME.encode(), "text/plain")})
    body = res.json()
    assert res.status_code == 202 and body["profile"]["basics"]["name"] == "Jane Doe"
    assert body["task"]["kind"] == "import" and body["task"]["creditsCharged"] == 0
    assert db.query(ResumeProfile).count() == 1                                              # the quick read is persisted immediately
    assert client.post("/api/me/resume-profile/import", headers=h, files={"file": ("cv.txt", b"hi", "text/plain")}).status_code == 422


def test_models_report_unavailable_before_any_charge(client, db, supabase_auth, monkeypatch):
    monkeypatch.setattr(llm_mod, "llm_configured", lambda: False)
    j = job(db)
    h = supabase_auth.headers("user_rm", "rm@example.com")
    client.put("/api/me/resume-profile", headers=h, json=PROFILE)
    assert client.post(f"/api/jobs/{j.id}/resume", headers=h).status_code == 503
    assert db.query(TailoredResume).count() == 0 and db.query(ResumeTask).count() == 0


def test_api_linkedin_export_previews_without_saving_or_charging(client, db, supabase_auth):
    import io
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("Profile.csv", "First Name,Last Name,Headline,Summary\nJane,Doe,Engineer,\n")
        z.writestr("Positions.csv", "Company Name,Title,Description,Location,Started On,Finished On\nNorthwind,Dev,Built things,,2020,\n")
    h = supabase_auth.headers("user_li", "li@example.com")
    res = client.post("/api/me/resume-profile/import-linkedin", headers=h, files={"file": ("export.zip", buf.getvalue(), "application/zip")})
    assert res.status_code == 200
    body = res.json()
    assert body["profile"]["basics"]["name"] == "Jane Doe" and body["profile"]["experience"][0]["company"] == "Northwind"
    assert body["source"] == "linkedin" and body["warnings"]
    assert db.query(ResumeProfile).count() == 0                                          # preview only; the client saves after review
    assert client.post("/api/me/resume-profile/import-linkedin", headers=h, files={"file": ("x.zip", b"nope", "application/zip")}).status_code == 415
    assert client.post("/api/me/resume-profile/import-linkedin", files={"file": ("x.zip", buf.getvalue(), "application/zip")}).status_code == 401
