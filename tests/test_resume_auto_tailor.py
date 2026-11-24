"""One-click tailored resume built by rules (src/jobify/resume/tailoring/auto.py): every rule, the no-invention
guarantee, the saved version, and the API (free, instant, per user)."""
import uuid
from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.database import get_db
from src.jobify.resume import studio as rs
from src.jobify.resume.tailoring import auto
from src.jobify.resume.tailoring.grounding import Grounding
from src.jobify.resume.tailoring.profile import Basics, Experience, Profile, Project, Skill
from src.models import Base, Job, TailoredResume, User

TODAY = date(2026, 11, 24)
POSTING = """Senior Backend Engineer (Payments)
Requirements:
- 3+ years building backend services in Python and FastAPI
- Experience with PostgreSQL and data modeling
- Kubernetes in production
- Payments or fintech experience
"""
TITLE = "Senior Backend Engineer (Payments)"


def profile() -> Profile:
    return Profile(
        basics=Basics(name="Jane Doe", headline="Backend engineer",
                      summary="Results-driven engineer. I build reliable payment APIs for fintech teams."),
        skills=[Skill(id="s1", name="Python"), Skill(id="s2", name="FastAPI"), Skill(id="s3", name="Postgres"),
                Skill(id="s4", name="Docker")],
        experience=[
            Experience(id="e1", role="Backend Engineer", company="Northwind", start="Jan 2020", current=True, skill_ids=["s1", "s2"],
                       bullets=["Responsible for developing the payments API in python", "Worked on building internal dashboards",
                                "Helped to migrate the postgres database with zero downtime", "I wrote onboarding docs for new hires",
                                "Cut API latency by 40% across 12 services", "Organised team lunches"]),
            Experience(id="e2", role="Software Engineer Intern", company="Acme", start="Jun 2019", end="Dec 2019",
                       bullets=["Responsible for the test suite", "Fixed bugs in the React frontend"]),
        ],
        projects=[Project(id=f"p{i}", name=f"Project {i}", bullets=[text]) for i, text in enumerate(
            ["Built a double-entry ledger with Docker", "Painted a mural", "Wrote a payments reconciliation tool in Python",
             "Knitted a scarf"])],
    )


def tailored():
    return auto.tailor(profile(), TITLE, "Initech", POSTING, today=TODAY)


def unit(units, uid):
    return next(u for u in units if u["id"] == uid)


# ── rules ────────────────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("line, expected", [
    ("Responsible for developing the payments API", "Developed the payments API"),
    ("Worked on building internal dashboards", "Built internal dashboards"),
    ("Was responsible for managing a team of 4", "Managed a team of 4"),
    ("Involved in planning the roadmap", "Planned the roadmap"),
    ("Responsible for the test suite", "Owned the test suite"),
    ("Helped to migrate the database", "Helped migrate the database"),
    ("I wrote onboarding docs", "Wrote onboarding docs"),
    ("Worked on the billing team", "Worked on the billing team"),          # no action to name: unchanged
    ("Responsible for quality", "Responsible for quality"),
    ("Cut latency by 40%", "Cut latency by 40%"),
])
def test_strengthen_only_rewrites_what_it_can_name(line, expected):
    assert auto.strengthen(line)[0] == expected


def test_past_tense_forms():
    assert [auto.past_tense(v) for v in ("build", "create", "ship", "deploy", "apply", "lead", "design")] == \
        ["built", "created", "shipped", "deployed", "applied", "led", "designed"]


def test_respell_uses_the_standard_name_only_for_listed_skills_and_never_touches_prose():
    assert auto.respell("Migrated the postgres cluster", ["PostgreSQL"], ["Postgres"])[0] == "Migrated the PostgreSQL cluster"
    assert auto.respell("Built services in python", ["Python"], ["Python"])[0] == "Built services in Python"
    assert auto.respell("Migrated the postgres cluster", ["PostgreSQL"], [])[0] == "Migrated the postgres cluster"   # not listed
    assert auto.respell("Learned to react to incidents", ["React"], ["React"])[0] == "Learned to react to incidents"


def test_add_skills_joins_naturally():
    assert auto.add_skills("Built the billing API", ["FastAPI"]) == "Built the billing API using FastAPI"
    assert auto.add_skills("Built the billing API using Python", ["FastAPI"]) == "Built the billing API using Python and FastAPI"
    assert auto.add_skills("Built it using Python and Go", ["FastAPI"]) == "Built it using Python, Go and FastAPI"


def test_third_person_summary_sentences():
    assert auto.third_person("I build reliable APIs.") == "Builds reliable APIs"
    assert auto.third_person("I love cats.") is None
    assert auto.third_person("My goal is growth.") is None
    assert auto.third_person("Ships fast.") == "Ships fast."


def test_bm25_ranks_the_matching_doc_first():
    docs = [auto.tokens("Organised team lunches"), auto.tokens("Built Python services for payments")]
    scores = auto.bm25_scores(docs, auto.tokens("Python payments backend"))
    assert scores[1] > scores[0] == 0.0


# ── the whole resume ─────────────────────────────────────────────────────────────────────────────────────

def test_a_complete_resume_with_the_relevant_lines_first_and_trimmed():
    units, report, extracted = tailored()
    lines = unit(units, "experience:e1")["text"].split("\n")
    assert len(lines) == auto.MAX_ROLE_BULLETS and "Organised team lunches" not in lines
    assert lines[0] == "Developed the payments API in Python using FastAPI"        # verb + spelling + linked skill
    assert "Helped migrate the PostgreSQL database with zero downtime" in lines
    assert unit(units, "headline")["text"] == "Backend Engineer"
    assert unit(units, "skills")["text"].startswith("Python · FastAPI · PostgreSQL")
    projects = [u["id"] for u in units if u["id"].startswith("project:")]
    assert projects[0] == "project:p2" and len(projects) == auto.MAX_PROJECTS     # payments + Python project first
    assert "project:p3" not in projects                                          # the scarf is not relevant
    assert report["after"]["total"] > report["before"]["total"]
    assert "Kubernetes" in report["missing"] and extracted.requirements


def test_nothing_in_the_output_is_a_claim_the_profile_does_not_back():
    p = profile()
    units, report, _ = tailored()
    g = Grounding(p, {"title": TITLE, "company": "Initech"}, TODAY)
    for u in units:
        assert g.check(u["text"]).clean(), (u["id"], g.check(u["text"]).flagged())
    text = " ".join(u["text"] for u in units)
    assert "Kubernetes" not in text and "Initech" not in text                   # posting asks; profile doesn't have it


def test_a_rewrite_that_would_add_a_claim_is_put_back(monkeypatch):
    monkeypatch.setattr(auto, "drop_filler", lambda line: auto.tidy(line + " with Kubernetes"))
    units, _, _ = tailored()
    assert all("Kubernetes" not in u["text"] for u in units)


def test_headline_is_kept_when_the_user_never_held_that_title():
    units, report, _ = auto.tailor(profile(), "Staff Data Scientist", "Initech", "Requirements:\n- Python\n", today=TODAY)
    assert unit(units, "headline")["text"] == "Backend engineer"
    assert not any(c["kind"] == "headline" for c in report["changes"])


def test_an_empty_posting_still_returns_the_whole_resume():
    units, report, _ = auto.tailor(profile(), "", None, "", today=TODAY)
    assert unit(units, "experience:e2")["text"] and report["before"] and report["after"]


# ── saved version + API ──────────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    s = sessionmaker(bind=engine)()
    yield s
    s.close()
    engine.dispose()


def make_job(db, title=TITLE):
    j = Job(job_id=f"j-{uuid.uuid4().hex}", title=title, company="Initech", description=POSTING, url="https://x")
    db.add(j)
    db.commit()
    return j


def test_auto_tailor_saves_a_version_free_and_keeps_the_previous_one_for_undo(db):
    u = User(email="a@example.com", hashed_password="x", credits_balance=7, is_active=True)
    db.add(u)
    db.commit()
    rs.save_profile(db, u, profile().model_dump())
    j = make_job(db)
    state = rs.auto_tailor(db, u, j.id)
    assert state["status"] == "done" and state["resume"]["engine"] == "auto" and state["resume"]["report"]["changes"]
    assert db.get(User, u.id).credits_balance == 7                               # free
    again = rs.auto_tailor(db, u, j.id)
    assert again["resume"]["canUndo"] is True
    assert rs.versions(db, u)["items"][0] == {**rs.versions(db, u)["items"][0], "jobId": j.id, "engine": "auto"}


def test_auto_tailor_needs_a_usable_profile(db):
    u = User(email="b@example.com", hashed_password="x", is_active=True)
    db.add(u)
    db.commit()
    with pytest.raises(Exception) as e:
        rs.auto_tailor(db, u, make_job(db).id)
    assert getattr(e.value, "status_code", None) == 422


@pytest.fixture
def client(db, supabase_auth):
    from main import app
    from tests.test_resume_studio import ASGITestClient

    app.dependency_overrides[get_db] = lambda: db
    yield ASGITestClient(app)
    app.dependency_overrides.pop(get_db, None)


def test_api_is_per_user_and_needs_login(client, db, supabase_auth):
    j = make_job(db)
    assert client.post(f"/api/jobs/{j.id}/resume/auto").status_code == 401
    assert client.get("/api/me/resumes").status_code == 401
    a = supabase_auth.headers("user_auto_a", "auto-a@example.com")
    b = supabase_auth.headers("user_auto_b", "auto-b@example.com")
    assert client.post(f"/api/jobs/{j.id}/resume/auto", headers=a).status_code == 422
    client.put("/api/me/resume-profile", headers=a, json=profile().model_dump())
    res = client.post(f"/api/jobs/{j.id}/resume/auto", headers=a)
    assert res.status_code == 200 and res.json()["resume"]["engine"] == "auto"
    assert client.post("/api/jobs/987654/resume/auto", headers=a).status_code == 404
    assert [i["jobId"] for i in client.get("/api/me/resumes", headers=a).json()["items"]] == [j.id]
    assert client.get("/api/me/resumes", headers=b).json()["items"] == []
    assert client.get(f"/api/jobs/{j.id}/resume", headers=b).json()["status"] == "none"
    assert db.query(TailoredResume).count() == 1
