"""Dropdown answers matched by meaning: notice periods and other durations, and degrees. One option or none."""

import pytest

from src.jobify.apply.forms.fields import FormField
from src.jobify.apply.forms.mapping import Candidate, choose, match_option
from src.jobify.apply.forms.options import degree_level, duration, highest_degree

NOTICE = ["Immediately", "Less than 15 days", "15-30 days", "30-60 days", "More than 60 days"]
MONTHS = ["Immediate joiner", "1 month", "2 months", "3 months"]
DEGREES = ["High School", "Associate's Degree", "Bachelor's Degree", "Master's Degree", "Doctorate", "Other"]
YEARS = ["0-2 years", "3-5 years", "6+ years"]


@pytest.mark.parametrize("text, days", [
    ("30 days", (30, 30)), ("1 month", (30, 30)), ("2 weeks", (14, 14)), ("Immediately", (0, 0)),
    ("0-15 days", (0, 15)), ("15 to 30 days", (15, 30)), ("1–2 months", (30, 60)), ("Less than 2 months", (0, 60)),
    ("Up to 30 days", (0, 30)), ("90+ days", (90, float("inf"))), ("More than 60 days", (60, float("inf"))),
    ("Bengaluru", None), ("", None),
])
def test_durations_are_read_in_days(text, days):
    assert duration(text) == days


@pytest.mark.parametrize("value, options, want", [
    ("30 days", MONTHS, "1 month"),
    ("90 days", MONTHS, "3 months"),
    ("0 days", MONTHS, "Immediate joiner"),
    ("10 days", NOTICE, "Less than 15 days"),
    ("45 days", NOTICE, "30-60 days"),
    ("3 months", NOTICE, "More than 60 days"),
    ("Immediately", NOTICE, "Immediately"),
    ("4", YEARS, "3-5 years"),                       # a bare number takes the options' unit
    ("B.Tech", DEGREES, "Bachelor's Degree"),
    ("B.Tech in Computer Science", DEGREES, "Bachelor's Degree"),
    ("BE", DEGREES, "Bachelor's Degree"),
    ("MCA", DEGREES, "Master's Degree"),
    ("M.Sc.", DEGREES, "Master's Degree"),
    ("Ph.D", DEGREES, "Doctorate"),
    ("Class 12", DEGREES, "High School"),
    ("MBA", ["Bachelor's", "Master's", "MBA"], "MBA"),
])
def test_one_option_by_meaning(value, options, want):
    assert match_option(value, options) == want


@pytest.mark.parametrize("value, options", [
    ("30 days", NOTICE),                              # in both "15-30 days" and "30-60 days": ask
    ("45 days", MONTHS),                              # between two points: ask
    ("M.Tech", ["Bachelor's", "Master's", "MBA"]),    # two master's options: ask
    ("Diploma in Mechanical", DEGREES),               # no diploma option
    ("1 month", ["11 months", "12 months"]),          # "1 month" is not inside "11 months"
    ("5", ["3-5 years", "5+ years"]),                 # both contain 5
])
def test_ambiguous_or_missing_is_asked(value, options):
    assert match_option(value, options) is None


def test_two_letter_abbreviations_count_only_as_the_first_word():
    assert degree_level("BE in CS") == "bachelor" and degree_level("MS") == "master"
    assert degree_level("Currently pursuing, to be completed") is None
    assert degree_level("Bachelor of Science") == "bachelor" and degree_level("Master of Business Administration") == "master"


def test_highest_degree_and_the_education_rule():
    assert highest_degree(["B.Tech", "M.Tech", "Class 12"]) == "M.Tech"
    assert highest_degree(["Certificate in cooking", ""]) == ""
    cand = Candidate(first_name="Asha", degree="B.Tech", notice_days=30)
    edu = choose(FormField("r1", "Highest level of education", "select", True, DEGREES), cand)
    assert edu.value == "Bachelor's Degree" and edu.source == "profile:degree"
    notice = choose(FormField("r2", "What is your notice period?", "select", True, MONTHS), cand)
    assert notice.value == "1 month" and notice.source == "profile:notice"
    unsure = choose(FormField("r3", "Notice period", "select", True, NOTICE), cand)
    assert unsure.value is None and "not one of the options" in unsure.reason
    assert choose(FormField("r4", "Highest level of education", "select", True, DEGREES), Candidate()).value is None


def test_candidate_degree_comes_from_their_resume(monkeypatch):
    from types import SimpleNamespace

    from src.jobify.apply import candidate as candidate_mod

    resume = {"basics": {"name": "Asha Rao"}, "education": [{"degree": "B.Tech"}, {"degree": "MBA"}, "junk"]}
    monkeypatch.setattr(candidate_mod, "resume_data", lambda _db, _user: resume)
    monkeypatch.setattr(candidate_mod, "scoped", lambda *_: SimpleNamespace(scalar=lambda: None, filter=lambda *_: []))
    db = SimpleNamespace(query=lambda *_: None)
    assert candidate_mod.build(db, SimpleNamespace(id=1, email="candidate@example.com")).degree == "MBA"
