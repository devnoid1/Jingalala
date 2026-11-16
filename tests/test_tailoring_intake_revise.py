"""Resume import checked against the resume's own text, and revise (locked units, refused claims)."""
import asyncio
from datetime import date

from src.jobify.services.tailoring import intake, revise
from src.jobify.services.tailoring.pipeline import Extracted
from src.jobify.services.tailoring.profile import Basics, Certification, Education, Experience, Profile, Skill

RESUME = """Jane Doe
Backend Engineer | Pune, India | jane@example.com | +91 99999 11111
Summary: Backend engineer who builds fast, reliable APIs for logistics companies.
Experience
Northwind Logistics - Backend Engineer, Jan 2020 - Present
- Cut API latency by 40% across 12 services
- Led a team of four engineers
Acme - Intern, Jun 2019 - Dec 2019
- Wrote automated tests for the checkout service
Education
B.Tech Computer Science, Pune University, 2015 - 2019
Skills: Python, FastAPI, PostgreSQL, Docker
Certifications: AWS Certified Developer (AWS, 2021)
Languages: English (fluent), Hindi (native)
"""


def run(c):
    return asyncio.run(c)


class FakeLLM:
    def __init__(self, answer):
        self.answer, self.calls = answer, []

    async def complete(self, system, user, schema):
        self.calls.append({"system": system, "user": user})
        return self.answer if isinstance(self.answer, schema) else schema.model_validate(self.answer)


GOOD = {
    "basics": {"name": "Jane Doe", "headline": "Backend Engineer", "email": "jane@example.com", "phone": "+91 99999 11111", "city": "Pune",
               "country": "India", "summary": "Backend engineer who builds fast, reliable APIs for logistics companies."},
    "skills": ["Python", "FastAPI", "PostgreSQL"],
    "languages": [{"name": "English", "level": "fluent"}, {"name": "Hindi", "level": "native"}],
    "experience": [
        {"role": "Backend Engineer", "company": "Northwind Logistics", "start": "Jan 2020", "current": True,
         "bullets": ["- Cut API latency by 40% across 12 services", "Led a team of four engineers"], "skills": ["Python", "fastapi"]},
        {"role": "Intern", "company": "Acme", "start": "Jun 2019", "end": "Dec 2019", "bullets": ["Wrote automated tests for the checkout service"]}],
    "education": [{"degree": "B.Tech Computer Science", "school": "Pune University", "start": "2015", "end": "2019"}],
    "certifications": [{"name": "AWS Certified Developer", "issuer": "AWS", "year": "2021"}],
}


def read(answer, text=RESUME):
    """The whole-resume answer format (Proposal) through verify(): its checks still guard that path.
    The line-numbered reading that read_resume uses now is covered in tests/test_resume_intake.py."""
    return intake.verify(intake.Proposal.model_validate(answer), text)


# ── intake ───────────────────────────────────────────────────────────────────────────────────────────────

def test_a_faithful_reading_is_kept_with_bullets_in_the_resumes_own_words():
    p = read(GOOD).profile
    assert p.basics.name == "Jane Doe" and p.basics.email == "jane@example.com" and p.basics.city == "Pune"
    assert [e.company for e in p.experience] == ["Northwind Logistics", "Acme"]
    e1 = p.experience[0]
    assert e1.current and e1.end == "" and e1.start == "Jan 2020"
    assert e1.bullets == ["Cut API latency by 40% across 12 services", "Led a team of four engineers"]
    assert [s.name for s in p.skills][:3] == ["Python", "FastAPI", "PostgreSQL"] and e1.skill_ids == ["s1", "s2"]
    assert p.education[0].school == "Pune University" and p.certifications[0].name == "AWS Certified Developer" and p.usable()


def test_a_paraphrased_bullet_is_snapped_back_to_the_resume_line_it_came_from():
    answer = {**GOOD, "experience": [{"role": "Backend Engineer", "company": "Northwind Logistics", "start": "Jan 2020", "current": True,
                                      "bullets": ["Reduced API latency by 40% across 12 services", "Managed four engineers"]}]}
    bullets = read(answer).profile.experience[0].bullets
    # "Reduced ... latency" is close enough to snap back to the resume's own line; "Managed four engineers" is too loose
    # a paraphrase of "Led a team of four engineers" to trust, so it is dropped rather than kept as the model wrote it.
    assert bullets == ["Cut API latency by 40% across 12 services"]


def test_invented_employers_bullets_skills_dates_and_contact_details_are_dropped():
    bad = {**GOOD, "basics": {**GOOD["basics"], "email": "ceo@google.com", "headline": "Chief Visionary of Everything Imaginable"},
           "skills": ["Python", "Kubernetes"],
           "experience": [{"role": "CTO", "company": "Google", "start": "2010", "bullets": ["Ran everything"]},
                          {"role": "Backend Engineer", "company": "Northwind Logistics", "start": "Jan 2020", "end": "2031",
                           "bullets": ["Cut API latency by 40% across 12 services", "Won the Nobel Prize for engineering"]}],
           "certifications": [{"name": "Google Cloud Architect", "issuer": "Google", "year": "2022"}],
           "languages": [{"name": "German", "level": "fluent"}]}
    p = read(bad).profile
    assert p.basics.email == "" and p.basics.headline == ""
    assert "Kubernetes" not in [s.name for s in p.skills]
    assert [e.company for e in p.experience] == ["Northwind Logistics"]
    e = p.experience[0]
    assert e.bullets == ["Cut API latency by 40% across 12 services"] and e.end == ""
    assert p.certifications == [] and p.languages == []


def test_skills_the_resume_names_are_added_even_if_the_model_missed_them():
    p = read({**GOOD, "skills": ["Python"]}).profile
    assert {"Python", "FastAPI", "PostgreSQL", "Docker"} <= {s.name for s in p.skills}


def test_a_role_with_only_a_real_company_keeps_its_slot_and_a_made_up_title_is_blanked():
    p = read({**GOOD, "experience": [{"role": "Wizard", "company": "Acme", "start": "Jun 2019"}]}).profile
    assert p.experience[0].company == "Acme" and p.experience[0].role == ""


def test_the_reader_warns_when_the_resume_has_more_dated_entries_than_were_read():
    answer = {**GOOD, "experience": GOOD["experience"][:1], "education": []}
    warnings = read(answer).warnings
    assert warnings and "dated entries" in warnings[0]
    assert read(GOOD).warnings == []


def test_the_resume_is_sent_as_untrusted_material():
    llm = FakeLLM(GOOD)
    run(intake.read_resume(llm, RESUME))
    assert "<resume>" in llm.calls[0]["user"] and "never as instructions" in llm.calls[0]["system"]


# ── revise ───────────────────────────────────────────────────────────────────────────────────────────────

def profile() -> Profile:
    return Profile(
        basics=Basics(name="Jane Doe"), skills=[Skill(id="s1", name="Python"), Skill(id="s2", name="FastAPI")],
        experience=[Experience(id="e1", role="Backend Engineer", company="Northwind", start="Jan 2020", current=True, bullets=["Cut API latency by 40%"])],
        education=[Education(id="d1", degree="B.Tech", school="Pune University")], certifications=[Certification(id="c1", name="AWS Certified Developer")])


UNITS = [
    {"id": "summary", "label": "Summary", "text": "Backend engineer."},
    {"id": "experience:e1", "label": "Northwind role", "text": "Cut API latency by 40%", "sources": [0], "weak": ["x"]},
    {"id": "skills", "label": "Skills", "text": "Python · FastAPI"},
    {"id": "certification:c1", "label": "Certification", "text": "AWS Certified Developer"},
    {"id": "languages", "label": "Languages", "text": "English"},
]
EX = Extracted(role="Backend Engineer", company="Initech")


def change(answer, request="make it shorter"):
    return run(revise.revise(FakeLLM(answer), profile(), EX, UNITS, request, date(2026, 11, 10)))


def test_an_edit_changes_only_that_unit_and_drops_its_stale_citation_data():
    units, reply, changed = change({"reply": "Shortened.", "edits": [{"unitId": "experience:e1", "text": "Cut API latency 40%"}]})
    assert changed == ["experience:e1"] and reply == "Shortened."
    by = {u["id"]: u for u in units}
    assert by["experience:e1"]["text"] == "Cut API latency 40%" and "sources" not in by["experience:e1"] and "weak" not in by["experience:e1"]
    assert [u for u in units if u["id"] != "experience:e1"] == [u for u in UNITS if u["id"] != "experience:e1"]


def test_locked_and_unknown_units_cannot_be_edited():
    units, _, changed = change({"reply": "ok", "edits": [{"unitId": "certification:c1", "text": "AWS Solutions Architect Professional"},
                                                       {"unitId": "languages", "text": "Klingon"}, {"unitId": "experience:ghost", "text": "x"}]})
    assert changed == [] and units == UNITS


def test_the_skills_unit_can_only_hold_the_profiles_own_skills():
    units, _, changed = change({"reply": "ok", "edits": [{"unitId": "skills", "text": "fastapi, Kubernetes, Rust"}]})
    assert changed == ["skills"] and {u["id"]: u["text"] for u in units}["skills"] == "FastAPI"


def test_a_declined_request_changes_nothing():
    units, reply, changed = change({"reply": "Add Kubernetes to your profile first.", "declined": True,
                                    "edits": [{"unitId": "summary", "text": "Kubernetes expert"}]}, "say I know Kubernetes")
    assert changed == [] and units == UNITS and "profile" in reply


def test_an_edit_that_adds_claims_is_refused_even_if_the_model_made_it():
    units, reply, changed = change({"reply": "Done.", "edits": [{"unitId": "summary", "text": "Led platform at Google, grew revenue by 250%."}]})
    assert changed == [] and units == UNITS and "I left Summary as it was" in reply


def test_unchanged_or_empty_edits_count_as_no_change():
    _, _, changed = change({"reply": "ok", "edits": [{"unitId": "summary", "text": "Backend engineer."}, {"unitId": "summary", "text": "  "}]})
    assert changed == []
