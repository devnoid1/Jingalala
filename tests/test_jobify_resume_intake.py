import asyncio

from src.jobify.services.tailoring import intake, resume_parse
from src.jobify.services.tailoring.profile import Experience, Profile


RESUME = """Jane Doe
Senior Backend Engineer
jane@example.com | +91 98765 43210 | Bengaluru, India | linkedin.com/in/jane-doe

SUMMARY
Backend engineer with 7 years of experience building payment and logistics platforms.

EXPERIENCE
Senior Backend Engineer, Northwind Payments, Bengaluru
Mar 2021 - Present
• Led a team of 6 engineers to rebuild the payment reconciliation service in Go, cutting settlement errors by 42%
  and saving 120 support hours every month
• Designed an event-driven ledger on Kafka and PostgreSQL that processes 3 million transactions a day

Backend Engineer, Northwind Payments, Bengaluru
Jul 2018 - Feb 2021
• Built the shipment tracking API in Django and FastAPI used by 40,000 merchants

PROJECTS
OpenLedger (github.com/jane-doe/openledger)
• Open-source double-entry ledger library in Go with 1,200 GitHub stars

SKILLS
Python, Go, FastAPI, Django, PostgreSQL, Kafka, AWS

EDUCATION
B.Tech in Computer Science
National Institute of Technology
2014 - 2018
CGPA 8.7/10

CERTIFICATIONS
AWS Certified Solutions Architect - Associate, Amazon Web Services, 2022

LANGUAGES
English (Fluent)
Tamil (Native)
"""


class FakeLLM:
    def __init__(self, answer):
        self.answer = answer
        self.calls = []

    async def complete(self, system, user, schema):
        self.calls.append({"system": system, "user": user})
        return schema.model_validate(self.answer)


def test_local_read_preserves_wrapped_bullets_and_extracts_profile_sections():
    profile = resume_parse.parse(RESUME)

    assert profile.basics.name == "Jane Doe"
    assert profile.basics.headline == "Senior Backend Engineer"
    assert profile.basics.email == "jane@example.com"
    assert profile.basics.phone == "+91 98765 43210"
    assert profile.basics.city == "Bengaluru, India"
    assert len(profile.experience) == 2
    assert profile.experience[0].company == profile.experience[1].company == "Northwind Payments"
    assert profile.experience[0].bullets[0].endswith("120 support hours every month")
    assert len(profile.projects) == 1 and profile.projects[0].link == "github.com/jane-doe/openledger"
    assert {"Python", "Go", "FastAPI", "Django", "PostgreSQL", "Kafka", "AWS"} <= {s.name for s in profile.skills}
    assert profile.education[0].degree == "B.Tech in Computer Science"
    assert profile.certifications[0].name == "AWS Certified Solutions Architect - Associate"
    assert [(x.name, x.level) for x in profile.languages] == [("English", "Fluent"), ("Tamil", "Native")]


def test_dates_in_the_header_are_used_when_the_resume_has_no_experience_heading():
    text = """Priya Sharma
Bengaluru, India | priya@example.com
Senior Backend Engineer, Acme Corp
2021 - Present
Built REST APIs with Python, FastAPI and PostgreSQL; deployed on AWS using Docker and Kubernetes.
Software Engineer, Beta Labs, 2018 - 2021
Worked with Django, Redis and Kafka.
Skills: Python, SQL, Git, Go
"""

    profile = resume_parse.parse(text)

    assert profile.basics.name == "Priya Sharma"
    assert [e.company for e in profile.experience] == ["Acme Corp", "Beta Labs"]
    assert profile.experience[0].bullets == [
        "Built REST APIs with Python, FastAPI and PostgreSQL; deployed on AWS using Docker and Kubernetes."
    ]


def test_model_line_numbers_are_one_based_and_copy_the_selected_bullet_verbatim():
    lines = intake.logical_lines(RESUME)
    bullet_number = next(i for i, line in enumerate(lines, start=1) if line.bullet and line.text.startswith("Led a team"))
    llm = FakeLLM({
        "name": "Jane Doe",
        "headline": "Senior Backend Engineer",
        "email": "jane@example.com",
        "experience": [{
            "role": "Senior Backend Engineer",
            "company": "Northwind Payments",
            "start": "Mar 2021",
            "end": "Present",
            "current": True,
            "lines": [bullet_number],
        }],
    })

    reading = asyncio.run(intake.read_resume(llm, RESUME))

    assert "L1: Jane Doe" in llm.calls[0]["user"]
    assert reading.ai_used is True
    assert reading.profile.experience[0].bullets[0] == lines[bullet_number - 1].text


def test_an_entrys_own_header_line_is_never_taken_as_a_bullet():
    lines = intake.logical_lines(RESUME)
    header = next(i for i, line in enumerate(lines, start=1) if line.text.startswith("OpenLedger ("))
    bullet = next(i for i, line in enumerate(lines, start=1) if line.text.startswith("Open-source double-entry"))
    llm = FakeLLM({"name": "Jane Doe", "projects": [{"name": "OpenLedger", "lines": [header, bullet]}]})

    project = asyncio.run(intake.read_resume(llm, RESUME)).profile.projects[0]

    assert project.bullets == ["Open-source double-entry ledger library in Go with 1,200 GitHub stars"]


def test_merging_does_not_collapse_promotions_at_the_same_employer():
    parsed = resume_parse.parse(RESUME)
    model = Profile(experience=[Experience(
        id="e1", role="Senior Backend Engineer", company="Northwind Payments", start="Mar 2021",
        current=True, bullets=["Led a team of 6 engineers to rebuild the payment reconciliation service in Go, "
                               "cutting settlement errors by 42% and saving 120 support hours every month"],
    )])

    merged = intake.merge(model, parsed)

    assert len(merged.experience) == 2
    assert {e.start for e in merged.experience} == {"Mar 2021", "Jul 2018"}
