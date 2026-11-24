"""NET-12: the referral packet is built from the user's own words, re-checked after every edit, and never sends anything."""

import json

import pytest

from src.core.models import Application, CreditTransaction, Job, ResumeProfile, TailoredResume
from src.jobify.network import packet
from src.jobify.resume.tailoring.profile import Basics, Experience, Profile, Skill
from tests.test_network_directory import PREFIX, app, client, db, seeded  # noqa: F401  (shared fixtures)

URL = f"{PREFIX}/packet"


def make_profile(name="Asha Verma"):
    return Profile(
        basics=Basics(name=name, headline="Backend engineer", email="asha.private@example.test", phone="+10005550123",
                      linkedin="https://www.linkedin.com/in/asha-example", summary="Backend engineer who builds reliable payment services. Enjoys small teams."),
        skills=[Skill(id="s1", name="Python"), Skill(id="s2", name="PostgreSQL")],
        experience=[Experience(id="e1", role="Backend Engineer", company="Northwind Labs", start="2021", end="2024",
                               bullets=["Built a billing service in Python that processed 40% more invoices per hour.", "Moved reports to PostgreSQL."])])


@pytest.fixture
def world(db, seeded):  # noqa: F811
    alice, bob = seeded
    db.add_all([ResumeProfile(user_id=alice.id, data=make_profile().model_dump_json()),
                ResumeProfile(user_id=bob.id, data=make_profile("Bob Stranger").model_dump_json())])
    job = Job(job_id="pk-1", title="Staff Engineer", company="Acme Robotics", url="https://jobs.example.test/pk-1")
    db.add(job)
    db.flush()
    mine = Application(user_id=alice.id, job_id=job.id, company="Acme Robotics", position="Staff Engineer")
    theirs = Application(user_id=bob.id, job_id=job.id, company="Bob Co", position="Secret Role")
    db.add_all([mine, theirs])
    db.commit()
    return alice, bob, job, mine, theirs


def add_tailored(db, user, job, summary="Tailored summary about payment reliability.", bullet="Built a billing service in Python that processed 40% more invoices per hour."):  # noqa: F811
    units = [{"id": "summary", "label": "Summary", "text": summary},
             {"id": "experience:e1", "label": "Northwind Labs role", "text": bullet}, {"id": "skills", "label": "Skills", "text": "Python · PostgreSQL"}]
    db.add(TailoredResume(user_id=user.id, job_id=job.id, extracted="{}", units=json.dumps(units)))
    db.commit()


def post(api, headers, **body):
    return api.post(URL, headers=headers, json=body)


@pytest.mark.asyncio
async def test_the_draft_uses_only_facts_on_file_and_leaves_out_contact_details(app, db, world, supabase_auth):  # noqa: F811
    alice, _, job, mine, _ = world
    headers = supabase_auth.headers("alice", "alice@example.test")
    before = (db.query(CreditTransaction).count(), db.query(TailoredResume).count(), db.query(Application).count())
    async with client(app) as api:
        response = await post(api, headers, applicationId=mine.id)
        assert response.status_code == 200 and response.headers["Cache-Control"] == "no-store"
        data = response.json()
        lines = data["summary"].split("\n")
        assert 1 <= len(lines) <= 3
        assert lines[0] == "Asha Verma is applying for the Staff Engineer role at Acme Robotics."
        assert lines[1] == "Backend engineer who builds reliable payment services. Enjoys small teams."
        assert lines[2].startswith("Recent work: Built a billing service in Python")
        assert data["issues"] == [] and data["ready"] is True
        assert data["message"].endswith("Job: Staff Engineer at Acme Robotics\nLink: https://jobs.example.test/pk-1")
        assert data["resumes"] == {"tailored": False, "profile": True} and data["resume"] == "profile"
        for private in ("asha.private", "+1000555", "linkedin.com", "Bob"):
            assert private not in response.text, private
        heading = next(line for line in data["resumeText"].splitlines() if line.startswith("Backend Engineer, Northwind Labs"))
        assert heading.startswith("Backend Engineer, Northwind Labs (") and heading.endswith("2024)")      # the closing bracket survives
        by_job = (await post(api, headers, jobId=job.id)).json()
        assert by_job["context"]["applicationId"] is None and by_job["summary"] == data["summary"]
    assert before == (db.query(CreditTransaction).count(), db.query(TailoredResume).count(), db.query(Application).count())


@pytest.mark.asyncio
async def test_the_tailored_resume_is_used_only_when_it_is_the_users_own_and_chosen(app, db, world, supabase_auth):  # noqa: F811
    alice, bob, job, mine, _ = world
    add_tailored(db, bob, job, summary="Bob's private tailored summary.")
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        none_yet = await post(api, headers, applicationId=mine.id, resume="tailored")
        assert none_yet.status_code == 409                                        # Bob's version for the same job is not hers
        assert "Bob" not in none_yet.text
        assert (await post(api, headers, applicationId=mine.id)).json()["resumes"]["tailored"] is False
        add_tailored(db, alice, job)
        data = (await post(api, headers, applicationId=mine.id, resume="tailored")).json()
        assert data["resumes"]["tailored"] is True and data["resume"] == "tailored"
        assert data["summary"].split("\n")[1] == "Tailored summary about payment reliability."
        assert "Northwind Labs role" in data["resumeText"] and "- Built a billing service" in data["resumeText"]
        assert "Bob" not in data["resumeText"] and "private" not in data["resumeText"]
        assert (await post(api, headers, applicationId=mine.id)).json()["resume"] == "profile"        # choosing is explicit


@pytest.mark.asyncio
async def test_edits_are_checked_against_the_profile_and_the_job_never_backs_a_claim(app, db, world, supabase_auth):  # noqa: F811
    _, _, job, mine, _ = world
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        async def ask(text):
            return (await post(api, headers, applicationId=mine.id, summary=text)).json()
        fine = await ask("Asha Verma is applying for the Staff Engineer role at Acme Robotics.\nShe builds payment services in Python.")
        assert fine["issues"] == [] and fine["ready"] is True
        for invented in ("She led a team at Globex Corporation.", "Certified Kubernetes administrator with PhD.", "She cut costs by 73%.", "Ten years of Rust."):
            bad = await ask(f"Asha Verma is applying.\n{invented}")
            assert bad["ready"] is False and bad["issues"], invented
            assert all("isn’t in your résumé profile" in issue for issue in bad["issues"])
        assert (await ask(" \n "))["ready"] is False                              # an empty summary is not a packet
        for body in ({"summary": "a\nb\nc\nd"}, {"summary": "x" * 601}, {"summary": "y" * 281}):
            assert (await post(api, headers, applicationId=mine.id, **body)).status_code == 422
        for body in ({}, {"applicationId": mine.id, "jobId": job.id}, {"jobId": 0}, {"jobId": 2**31}, {"applicationId": mine.id, "resume": "other"}):
            assert (await post(api, headers, **body)).status_code == 422, body


@pytest.mark.asyncio
async def test_another_users_application_and_a_missing_profile_and_the_flag(app, db, world, supabase_auth, monkeypatch):  # noqa: F811
    alice, bob, job, mine, theirs = world
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        stranger, missing = await post(api, headers, applicationId=theirs.id), await post(api, headers, applicationId=999_999)
        assert stranger.status_code == missing.status_code == 404
        assert stranger.json()["error"]["message"] == missing.json()["error"]["message"] and "Bob" not in stranger.text
        assert (await api.post(URL, json={"applicationId": mine.id})).status_code == 401
        db.query(ResumeProfile).filter_by(user_id=alice.id).update({"data": Profile().model_dump_json()})
        db.commit()
        assert (await post(api, headers, applicationId=mine.id)).status_code == 422       # nothing to write from
        from src.core.config import settings
        monkeypatch.setattr(settings, "network_enabled", False)
        assert (await post(api, headers, applicationId=mine.id)).status_code == 404


def test_a_long_summary_is_cut_at_a_sentence_and_the_module_has_no_model_or_network_code():
    assert packet._sentences("One short sentence. " + "Two " * 100 + "end.", 40) == "One short sentence."
    assert packet._sentences("x" * 500, 40) == ""
    source = open(packet.__file__, encoding="utf-8").read()
    imports = " ".join(line for line in source.splitlines() if line.startswith(("import ", "from ")))
    for word in ("httpx", "requests", "llm", "credit", "smtp", "mail", "celery", "analytics", "openai"):
        assert word not in imports.lower(), word
    assert "capture(" not in source and "db.add" not in source and "db.commit" not in source
