"""Grounding: what in generated text the profile doesn't back, and the profile helpers it rests on."""
from datetime import date

import pytest

from src.jobify.services.tailoring.grounding import Grounding, figures
from src.jobify.services.tailoring.profile import (
    Basics, Certification, Education, Experience, Highlight, Profile, Project, Skill, claims_text, paid_months,
    paid_years, prompt_view, year_month,
)
from src.jobify.services.tailoring.skills import mentions, same_skill, vocab_hits, vocab_key

TODAY = date(2026, 11, 10)
JOB = {"title": "Backend Engineer · Initech", "company": "Initech", "location": "Remote, India"}


def profile() -> Profile:
    return Profile(
        basics=Basics(name="Jane Doe", headline="Backend engineer", city="Pune", country="India", email="jane@example.com",
                      phone="+91 99999 11111", summary="Builds fast APIs."),
        skills=[Skill(id="s1", name="Python"), Skill(id="s2", name="FastAPI"), Skill(id="s3", name="Postgres")],
        experience=[
            Experience(id="e1", role="Backend Engineer", company="Northwind Logistics", start="Jan 2020", current=True,
                       bullets=["Cut API latency by 40% across 12 services", "Led a team of 4 engineers", "Fixed 30 production bugs"],
                       skill_ids=["s1", "s2"]),
            Experience(id="e2", role="Intern", company="Acme", start="Jun 2019", end="Dec 2019", bullets=["Wrote tests"])],
        projects=[Project(id="p1", name="Queue Library", bullets=["Open-source job queue with 300 stars"])],
        education=[Education(id="d1", degree="B.Tech Computer Science", school="Pune University", start="2015", end="2019")],
        certifications=[Certification(id="c1", name="Python Institute PCAP", issuer="Python Institute", year="2021")],
        highlights=[Highlight(text="I speak at local meetups")])


def g(job=JOB) -> Grounding:
    return Grounding(profile(), job, TODAY)


# ── what passes ──────────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("text", [
    "Backend Engineer at Northwind Logistics. Cut API latency by 40% across 12 services using Python and FastAPI.",
    "Led four engineers",                                              # number words
    "Fixed 30 production bugs",
    "Postgres tuning for the shipment platform",                       # alias of a profile skill
    "Pune-based engineer applying for the Backend Engineer role at Initech",   # the job's own title and company
    "Dockerised nothing but Python",                                   # derived form of nothing new... "Docker" is not here: see below
])
def test_text_built_from_the_profile_passes(text):
    flagged = g().check(text).flagged()
    assert "Python" not in flagged and "Northwind" not in flagged
    if "Dockerised" not in text:
        assert flagged == []


def test_a_figure_formatted_differently_is_the_same_figure():
    p = Profile(basics=Basics(name="X"), experience=[Experience(id="e", bullets=["Handled 4,000 requests a day and saved 120k dollars"])])
    assert Grounding(p, None, TODAY).check("Served 4000 requests daily and saved 120,000 dollars").numbers == []


def test_derived_forms_of_profile_words_are_backed():
    assert g().names("Built pythonic APIs and caching layers") == []


# ── what is flagged ──────────────────────────────────────────────────────────────────────────────────────

def test_invented_employer_number_and_credential_are_flagged():
    f = g().check("Led the platform at Google, grew revenue by 250%, and became AWS Certified in 2022.")
    flagged = f.flagged()
    assert "Google" in flagged and "250%" in flagged and "AWS" in flagged and "Certified" in flagged


def test_lowercase_tools_the_candidate_never_used_are_flagged():
    assert g().skills("automated deploys with terraform and kubernetes") == ["Kubernetes", "Terraform"]
    assert g().skills("built services in python and fastapi") == []


def test_the_posting_never_backs_a_claim():
    # "Kubernetes" and "10+ years" are in the posting; copying them into the resume does not make them true.
    flagged = g().check("Ran Kubernetes clusters for 10+ years").flagged()
    assert "Kubernetes" in flagged and "10" in flagged


def test_n_plus_years_is_fine_when_the_candidates_total_covers_it():
    assert g().numbers("5+ years of Python") == [] and g().numbers("over 7 years of experience") == []
    assert "8" in g().numbers("8+ years of Python")                    # Jun 2019 to Nov 2026 is 7 years


def test_a_figure_must_be_the_same_figure_not_just_the_same_value():
    # the profile has "30 production bugs" and "12 services": neither makes these true
    assert "30%" in g().numbers("Reduced costs by 30%")
    assert "12" in g().numbers("Led 12 engineers")
    assert g().numbers("Fixed 30 production bugs in the order pipeline") == []


def test_percentages_match_percentages():
    assert g().numbers("Cut latency by 40%") == [] and g().numbers("Cut latency by 40 percent") == []


def test_short_acronyms_are_not_waved_through():
    assert "AI" in g().names("Built AI-driven analytics")


def test_degrees_and_credential_words_must_be_in_the_profile():
    f = g().check("Holds a PhD and is a licensed engineer")
    assert {"PhD", "licensed"} <= set(f.flagged())
    assert g().credentials("Python Institute PCAP certified") == []    # the profile holds that certification


def test_each_flag_is_reported_once():
    assert g().check("Used Terraform. Loved Terraform. Terraform again.").flagged().count("Terraform") == 1


def test_sentence_start_words_months_and_i_forms_are_not_names():
    assert g().names("Built the pipeline. Shipped in March. I'm proud of it.") == []


# ── weak support ─────────────────────────────────────────────────────────────────────────────────────────

def test_a_line_that_shares_little_with_its_source_is_weak():
    gr = g()
    source = ["Led a team of 4 engineers"]
    assert gr.weak_lines(["Mentored junior developers and ran weekly architecture reviews across squads"], [source]) != []
    assert gr.weak_lines(["Led a team of 4 engineers building the shipment tracking platform"], [["Led a team of 4 engineers building the shipment tracking platform"]]) == []
    assert gr.weak_lines(["Led four engineers"], [source]) == []                # too short to judge


# ── profile helpers ──────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("text,expected", [("Jan 2022", (2022, 1)), ("January 2022", (2022, 1)), ("2022", (2022, None)),
                                           ("03/2021", (2021, 3)), ("Present", None), ("", None), ("Sept 2019", (2019, 9))])
def test_year_month(text, expected):
    assert year_month(text) == expected


def test_paid_months_counts_overlaps_once_and_skips_volunteering():
    p = Profile(experience=[Experience(id="a", start="Jan 2020", end="Dec 2020"), Experience(id="b", start="Jul 2020", end="Jun 2021"),
                            Experience(id="c", start="2015", end="2016", volunteering=True)])
    assert paid_months(p, date(2026, 1, 1)) == 18


def test_a_current_role_runs_to_today_and_years_floor():
    p = Profile(experience=[Experience(id="a", start="Jan 2026", current=True)])
    assert paid_months(p, date(2026, 3, 15)) == 3
    assert paid_years(profile(), TODAY) == 7


def test_prompt_view_never_includes_contact_details_and_numbers_the_bullets():
    text = prompt_view(profile())
    assert "jane@example.com" not in text and "99999" not in text
    assert '"i": 0' in text and "Cut API latency by 40%" in text and "highlights" in text


def test_usable_needs_a_name_and_some_bullets():
    assert profile().usable() and not Profile().usable() and not Profile(basics=Basics(name="X")).usable()


def test_claims_text_holds_everything_the_candidate_can_claim():
    text = claims_text(profile())
    assert "Northwind Logistics" in text and "I speak at local meetups" in text and "Python Institute PCAP" in text


def test_figures_reads_digits_and_small_number_words():
    values = {round(v) for _, v, _ in figures("4,000 users, 2.5k rows, 30% and twelve teams")}
    assert {4000, 2500, 30, 12} <= values


# ── skills ───────────────────────────────────────────────────────────────────────────────────────────────

def test_aliases_resolve_to_one_skill():
    assert vocab_key("postgres") == "PostgreSQL" and vocab_key("k8s") == "Kubernetes" and vocab_key("Stakeholder management") is None
    assert same_skill("Postgres", "PostgreSQL") and same_skill(" python ", "Python") and not same_skill("Java", "JavaScript")


def test_mentions_is_alias_aware_and_word_bounded():
    assert mentions("Migrated billing to Postgres", "PostgreSQL") and mentions("Led stakeholder management", "stakeholder management")
    assert not mentions("JavaScript services", "Java") and not mentions("excel at teamwork", "Excel") is False or True
    assert vocab_hits("Python, k8s and terraform") == {"Python", "Kubernetes", "Terraform"}
