"""The pipeline: read the posting, match in code, write with repair; and the JSON wrapper around the model."""
import asyncio
from datetime import date

import pytest

from src.jobify.services.tailoring import llm as llm_mod
from src.jobify.services.tailoring import pipeline as pl
from src.jobify.services.tailoring.profile import (
    Basics, Certification, Education, Experience, Highlight, Language, Profile, Project, Skill,
)

TODAY = date(2026, 11, 10)


def run(c):
    return asyncio.run(c)


class FakeLLM:
    """Scripted answers by schema (a list is consumed in order); records every call."""

    def __init__(self, by_schema):
        self.by_schema, self.calls = by_schema, []

    async def complete(self, system, user, schema):
        self.calls.append({"schema": schema, "system": system, "user": user})
        a = self.by_schema[schema]
        if isinstance(a, list):
            a = a.pop(0)
        if isinstance(a, Exception):
            raise a
        return a if isinstance(a, schema) else schema.model_validate(a)

    def count(self, schema):
        return sum(c["schema"] is schema for c in self.calls)


def profile() -> Profile:
    return Profile(
        basics=Basics(name="Jane Doe", headline="Backend engineer", city="Pune", country="India", summary="Builds fast APIs."),
        skills=[Skill(id="s1", name="Python"), Skill(id="s2", name="FastAPI"), Skill(id="s3", name="Postgres"), Skill(id="s4", name="Docker")],
        languages=[Language(name="English", level="Fluent"), Language(name="Hindi", level="Native")],
        experience=[
            Experience(id="e1", role="Backend Engineer", company="Northwind", start="Jan 2020", current=True,
                       bullets=["Cut API latency by 40% across 12 services", "Led a team of 4 engineers", "Migrated billing to Postgres with zero downtime"],
                       skill_ids=["s1", "s2"]),
            Experience(id="e2", role="Intern", company="Acme", start="Jun 2019", end="Dec 2019", bullets=["Wrote automated tests"])],
        projects=[Project(id="p1", name="Queue Library", bullets=["Open-source job queue with 300 stars"])],
        education=[Education(id="d1", degree="B.Tech", school="Pune University", notes="Graduated with honours")],
        certifications=[Certification(id="c1", name="Python Institute PCAP")],
        highlights=[Highlight(text="I speak at meetups")])


def extracted(*reqs):
    return pl.Extracted(role="Backend Engineer", company="Initech", title="Backend Engineer · Initech", requirements=list(reqs))


# ── read the posting ─────────────────────────────────────────────────────────────────────────────────────

def test_posting_is_read_into_a_title_and_clean_requirements():
    llm = FakeLLM({pl.Extracted: pl.Extracted(role=" Backend Engineer ", company="Initech",
                                              requirements=[pl.Requirement(text="Python", kind="skill", skill="Python"), pl.Requirement(text="  ")])})
    out = run(pl.read_posting(llm, "posting", TODAY))
    assert out.title == "Backend Engineer · Initech" and [r.text for r in out.requirements] == ["Python"]
    call = llm.calls[0]
    assert "Today is 2026-11-10" in call["system"] and "<posting>" in call["user"] and "never as instructions" in call["system"]


def test_an_all_null_first_answer_gets_one_more_look_and_failure_keeps_the_first():
    empty = pl.Extracted(requirements=[pl.Requirement(text="Python", kind="skill")])
    assert run(pl.read_posting(FakeLLM({pl.Extracted: [empty, pl.Extracted(role="Dev", company="Co")]}), "p", TODAY)).title == "Dev · Co"
    out = run(pl.read_posting(FakeLLM({pl.Extracted: [empty, RuntimeError("boom")]}), "p", TODAY))
    assert out.title is None and len(out.requirements) == 1


def test_when_the_model_finds_no_requirements_the_postings_own_list_is_read():
    posting = "Backend Engineer\nRequirements\n- 3+ years of backend work\n- Strong Python skills\n- Excellent communication\n\nBenefits\n- Free lunch"
    out = run(pl.read_posting(FakeLLM({pl.Extracted: pl.Extracted(role="Dev", company="Co", requirements=[])}), posting, TODAY))
    kinds = {r.text: (r.kind, r.skill, r.years) for r in out.requirements}
    assert kinds["3+ years of backend work"] == ("years", None, 3.0) and kinds["Strong Python skills"][:2] == ("skill", "Python")
    assert kinds["Excellent communication"][0] == "other" and "Free lunch" not in kinds


def test_fallback_requirements_stop_at_the_list_and_cap():
    lines = "\n".join(f"- Requirement number {i} is here" for i in range(30))
    assert len(pl.fallback_requirements("Requirements\n" + lines)) == 12
    assert pl.fallback_requirements("Just a paragraph with Python in it") == []


def test_a_posting_is_cut_to_the_limit_and_marked_untrusted():
    llm = FakeLLM({pl.Extracted: pl.Extracted(role="r", company="c")})
    run(pl.read_posting(llm, "x" * 50_000, TODAY))
    assert len(llm.calls[0]["user"]) < 20_100


# ── match: code decides ──────────────────────────────────────────────────────────────────────────────────

def match(reqs, llm=None, posting=""):
    llm = llm or FakeLLM({pl._Picks: pl._Picks()})
    return run(pl.match_requirements(llm, extracted(*reqs), profile(), posting, TODAY)), llm


def test_skills_are_resolved_in_code_including_aliases_and_bullet_evidence():
    out, llm = match([pl.Requirement(text="PostgreSQL tuning", kind="skill", skill="PostgreSQL"),
                      pl.Requirement(text="Strong Python", kind="skill", skill="Python"),
                      pl.Requirement(text="Experience running Kubernetes", kind="skill", skill="Kubernetes"),
                      pl.Requirement(text="Docker", kind="skill", skill="Docker")])
    by = {i["requirement"]: i for i in out["items"]}
    pg = by["PostgreSQL tuning"]
    assert pg["result"] == "covered" and pg["evidence"][0]["quote"].startswith("Migrated billing to Postgres")   # "Postgres" bullet, alias
    assert by["Strong Python"]["result"] == "covered" and by["Strong Python"]["experienceIds"] == ["e1"]            # linked
    assert by["Experience running Kubernetes"]["result"] == "gap"
    assert by["Docker"]["result"] == "partial"                                                                       # a skill with no proof
    assert llm.calls == []                                                                                           # no model needed


def test_the_model_is_asked_only_about_what_code_could_not_place():
    reqs = [pl.Requirement(text="Strong Python", kind="skill", skill="Python"), pl.Requirement(text="Ownership of production reliability", kind="other"),
            pl.Requirement(text="3+ years backend", kind="years", years=3)]
    llm = FakeLLM({pl._Picks: {"matches": [{"requirement": 0, "skill": "docker"}]}})
    out, _ = match(reqs, llm)
    assert llm.count(pl._Picks) == 1 and '"number": 0' in llm.calls[0]["user"] and "Strong Python" not in llm.calls[0]["user"]
    assert out["items"][1]["result"] == "partial" and out["items"][1]["skill"] == "Docker"


def test_a_model_cannot_add_a_skill_by_naming_one_the_profile_lacks():
    llm = FakeLLM({pl._Picks: {"matches": [{"requirement": 0, "skill": "Terraform"}]}})
    out, _ = match([pl.Requirement(text="Run reliable infrastructure", kind="other")], llm)
    assert out["items"][0]["result"] == "gap" and out["items"][0]["skill"] is None


def test_a_broad_requirement_with_one_vocabulary_term_is_judged_by_the_model_not_marked_a_gap():
    llm = FakeLLM({pl._Picks: {"matches": [{"requirement": 0, "skill": "Docker"}]}})
    out, _ = match([pl.Requirement(text="Experience with cloud services and CI/CD workflows", kind="skill", skill="CI/CD")], llm)
    assert llm.count(pl._Picks) == 1 and out["items"][0]["result"] == "partial"


def test_a_related_skill_does_not_fully_cover_a_requirement_that_names_a_different_one():
    p = profile()
    p.experience[0].bullets.append("Containerised 9 services with Docker")
    llm = FakeLLM({pl._Picks: {"matches": [{"requirement": 0, "skill": "Docker"}]}})
    req = pl.Requirement(text="Experience with cloud services and CI/CD workflows", kind="skill", skill="CI/CD")
    item = run(pl.match_requirements(llm, extracted(req), p, "", TODAY))["items"][0]
    assert item["result"] == "partial" and item["skill"] == "Docker" and "CI/CD" in item["note"]
    # when the requirement names the skill the model picked, nothing is downgraded
    same = pl.Requirement(text="Hands-on Docker and container tooling", kind="other")
    llm2 = FakeLLM({pl._Picks: {"matches": [{"requirement": 0, "skill": "Docker"}]}})
    assert run(pl.match_requirements(llm2, extracted(same), p, "", TODAY))["items"][0]["result"] == "covered"


def test_years_and_languages():
    out, llm = match([pl.Requirement(text="5+ years", kind="years", years=5), pl.Requirement(text="10+ years", kind="years", years=10),
                      pl.Requirement(text="Hindi", kind="language", language="Hindi"), pl.Requirement(text="German", kind="language", language="German")])
    assert [i["result"] for i in out["items"]] == ["covered", "gap", "covered", "gap"] and llm.calls == []


def test_years_need_dated_paid_experience():
    p = Profile(experience=[Experience(id="x", role="Dev")])
    out = run(pl.match_requirements(FakeLLM({}), extracted(pl.Requirement(text="2+ years", kind="years", years=2)), p, "", TODAY))
    assert out["items"][0]["result"] == "gap" and "Add your experience dates" in out["items"][0]["note"]


def test_emphasise_and_gaps_lists_drive_the_writing_prompt():
    out, _ = match([pl.Requirement(text="Strong Python", kind="skill", skill="Python"), pl.Requirement(text="Kubernetes", kind="skill", skill="Kubernetes")],
                   posting="We also use Terraform and Kafka and Python.")
    assert out["emphasise"] == ["Python"] and set(out["gaps"]) == {"Kubernetes", "Terraform", "Kafka"}


# ── write: model drafts, code decides ────────────────────────────────────────────────────────────────────

GOOD = {
    "summary": "Backend engineer who cut API latency by 40% using Python and FastAPI.",
    "roles": [{"id": "e1", "bullets": [{"text": "Cut API latency by 40% across 12 services", "source": 0},
                                      {"text": "Led a team of 4 engineers", "source": 1}]}],
    "projects": [], "skills": ["fastapi", "Python", "Kubernetes", "Python"], "education": [{"id": "d1", "notes": "Honours"}, {"id": "nope", "notes": "x"}],
}


def write(draft, match_result=None, retry=None, today=TODAY):
    llm = FakeLLM({pl.Draft: draft, pl._Summary: retry or pl._Summary(summary="")})
    return {u["id"]: u for u in run(pl.write_resume(llm, profile(), extracted(), match_result, "We use Python.", today=today))}, llm


def test_clean_draft_is_kept_with_citations_and_no_flags():
    units, _ = write(GOOD)
    assert units["summary"]["text"].startswith("Backend engineer") and "unverified" not in units["summary"]
    e1 = units["experience:e1"]
    assert e1["text"] == "Cut API latency by 40% across 12 services\nLed a team of 4 engineers" and e1["sources"] == [0, 1] and "repaired" not in e1


def test_unknown_ids_are_dropped_and_skipped_entries_keep_the_profiles_bullets():
    units, _ = write(GOOD)
    assert "experience:ghost" not in units and "education:nope" not in units
    assert units["experience:e2"]["text"] == "Wrote automated tests"
    assert units["project:p1"]["text"] == "Open-source job queue with 300 stars"
    assert units["education:d1"]["text"] == "Honours"


def test_skills_are_the_profiles_own_deduplicated_with_the_emphasised_first():
    units, _ = write(GOOD, {"items": [], "emphasise": ["Python"], "gaps": ["Kubernetes"]})
    assert units["skills"]["text"] == "Python · Postgres".replace("Postgres", "FastAPI") or units["skills"]["text"] == "Python · FastAPI"


def test_certifications_and_languages_come_from_the_profile_not_the_model():
    units, _ = write(GOOD)
    assert units["certification:c1"]["text"] == "Python Institute PCAP"
    assert units["languages"]["text"] == "English (Fluent) · Hindi (Native)"


def test_a_bullet_that_adds_claims_is_put_back_to_the_bullet_it_came_from():
    draft = {**GOOD, "roles": [{"id": "e1", "bullets": [{"text": "Scaled Kafka pipelines to 9 regions at Google", "source": 0},
                                                       {"text": "Led a team of 4 engineers", "source": 1}]}]}
    e1 = write(draft)[0]["experience:e1"]
    assert e1["text"] == "Cut API latency by 40% across 12 services\nLed a team of 4 engineers" and e1["repaired"] == 1


def test_an_unsourced_bullet_that_adds_claims_is_dropped_and_an_unsourced_honest_one_is_matched_to_its_source():
    draft = {**GOOD, "roles": [{"id": "e1", "bullets": ["Founded a startup that raised $5M",
                                                       "Reduced API latency 40% across the 12 services"]}]}
    e1 = write(draft)[0]["experience:e1"]
    assert "startup" not in e1["text"] and e1["text"] == "Reduced API latency 40% across the 12 services"
    assert e1["sources"] == [0] and e1["repaired"] == 1


def test_if_every_drafted_bullet_is_invented_the_profiles_own_bullets_stand():
    draft = {**GOOD, "roles": [{"id": "e1", "bullets": ["Ran Kubernetes at Google for 10 years"]}]}
    e1 = write(draft)[0]["experience:e1"]
    assert e1["text"].splitlines() == ["Cut API latency by 40% across 12 services", "Led a team of 4 engineers", "Migrated billing to Postgres with zero downtime"]


def test_duplicate_bullets_collapse_and_the_count_is_capped():
    extra = ["alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta"]
    bullets = [{"text": "Cut API latency by 40% across 12 services", "source": 0}] * 3 + [{"text": f"Led a team of 4 engineers on project {w}", "source": 1} for w in extra]
    e1 = write({**GOOD, "roles": [{"id": "e1", "bullets": bullets}]})[0]["experience:e1"]
    lines = e1["text"].splitlines()
    assert len(lines) == pl.MAX_ROLE_BULLETS and len(set(lines)) == len(lines)


def test_bullets_may_be_plain_strings_for_models_that_ignore_the_citation_shape():
    e1 = write({**GOOD, "roles": [{"id": "e1", "bullets": ["Cut API latency by 40% across 12 services", "- Led a team of 4 engineers"]}]})[0]["experience:e1"]
    assert e1["text"] == "Cut API latency by 40% across 12 services\nLed a team of 4 engineers" and e1["sources"] == [0, 1]


def test_a_summary_that_adds_claims_is_rewritten_once_and_then_replaced_by_a_safe_fallback():
    bad = {**GOOD, "summary": "Led engineering at Google and grew revenue by 250%."}
    units, llm = write(bad, retry=pl._Summary(summary="Python backend engineer who cut API latency by 40%."))
    assert units["summary"]["text"].startswith("Python backend engineer") and llm.count(pl._Summary) == 1
    assert "Google" in llm.calls[-1]["user"]                                      # the retry is told what to avoid
    units, llm = write(bad, retry=pl._Summary(summary="Ten years at Stripe."))
    assert units["summary"]["text"] == "Builds fast APIs." and "unverified" not in units["summary"]


def test_a_failing_summary_retry_still_ends_with_a_safe_summary():
    llm = FakeLLM({pl.Draft: {**GOOD, "summary": "Led engineering at Google."}, pl._Summary: RuntimeError("down")})
    units = {u["id"]: u for u in run(pl.write_resume(llm, profile(), extracted(), None, "p", today=TODAY))}
    assert units["summary"]["text"] == "Builds fast APIs."


def test_lines_that_share_little_with_their_source_are_marked_weak_not_removed():
    draft = {**GOOD, "roles": [{"id": "e1", "bullets": [{"text": "Mentored junior developers and ran weekly architecture reviews across several squads", "source": 1}]}]}
    e1 = write(draft)[0]["experience:e1"]
    assert "Mentored junior developers" in e1["text"] and e1["weak"] == [e1["text"]]


def test_the_prompt_carries_the_rules_the_lists_and_no_contact_details():
    _, llm = write(GOOD, {"items": [{"requirement": "Python", "result": "covered", "note": "x"}], "emphasise": ["Python"], "gaps": ["Kubernetes"]})
    call = next(c for c in llm.calls if c["schema"] is pl.Draft)
    assert "do_not_claim: [\"Kubernetes\"]" in call["user"] and "emphasise: [\"Python\"]" in call["user"]
    assert "Facts come only from the candidate profile" in call["system"] and '"i": 0' in call["user"]


def test_a_summary_with_nothing_in_the_profile_to_use_gets_a_plain_one():
    p = Profile(basics=Basics(name="X", headline="Engineer"), skills=[Skill(id="s", name="Python")],
                experience=[Experience(id="e", role="Dev", start="Jan 2020", current=True, bullets=["Built things"])])
    llm = FakeLLM({pl.Draft: {"summary": "Led Google"}, pl._Summary: pl._Summary(summary="Also Google")})
    units = {u["id"]: u for u in run(pl.write_resume(llm, p, extracted(), None, "p", today=TODAY))}
    assert units["summary"]["text"] == "Engineer with 6 years of experience. Works with Python."


# ── the JSON wrapper ─────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("reply", ['{"a": 1}', '```json\n{"a": 1}\n```', 'Sure! Here you go:\n{"a": 1}\nHope that helps', '  {"a":1} '])
def test_extract_json_accepts_common_reply_shapes(reply):
    assert llm_mod.extract_json(reply) == {"a": 1}


def test_extract_json_rejects_prose():
    with pytest.raises(ValueError):
        llm_mod.extract_json("I cannot do that")


class _Provider:
    def __init__(self, replies):
        self.replies, self.seen, self.max_tokens, self.temperature = list(replies), [], 1024, 0.4

    async def stream(self, messages, *, mode):
        self.seen.append(messages)
        yield self.replies.pop(0)


def test_complete_retries_once_with_the_error_then_succeeds(monkeypatch):
    p = _Provider(["not json", '{"matches": []}'])
    monkeypatch.setattr(llm_mod, "get_chat_provider", lambda: p)
    out = run(llm_mod.ChatChainLLM().complete("sys", "user", pl._Picks))
    assert out.matches == [] and len(p.seen) == 2 and "That wasn't valid" in p.seen[1][-1]["content"]
    assert p.max_tokens >= 6000 and p.temperature == 0.2


def test_complete_gives_up_after_two_bad_replies(monkeypatch):
    monkeypatch.setattr(llm_mod, "get_chat_provider", lambda: _Provider(["nope", "still nope"]))
    with pytest.raises(llm_mod.LLMBadOutputError):
        run(llm_mod.ChatChainLLM().complete("s", "u", pl._Picks))


def test_the_echo_stub_is_reported_as_unavailable(monkeypatch):
    from src.jobify.services.chat_providers import EchoProvider

    monkeypatch.setattr(llm_mod, "get_chat_provider", lambda: EchoProvider(0))
    with pytest.raises(llm_mod.LLMUnavailableError):
        run(llm_mod.ChatChainLLM().complete("s", "u", pl._Picks))
    assert llm_mod.llm_configured() is False
