"""Read a posting, match it against the profile, write the resume. The model drafts; code decides.

  read_posting        model reads the posting into requirements; if it finds none, a plain-text fallback does
  match_requirements  requirements resolved in code wherever possible (aliases, evidence in the candidate's own
                      bullets); the model is asked only about what code could not place. Results carry quotes
                      from the profile as evidence.
  write_resume        the model rewrites profile bullets, citing the bullet each one came from. Output is then
                      checked line by line against the profile (grounding.py): a line that adds a claim is put
                      back to the bullet it came from; a summary that adds one is rewritten once, then replaced
                      by a safe fallback. Nothing the profile doesn't back reaches the finished resume.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import UTC, date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from . import prompts
from .grounding import Grounding
from .llm import JsonLLM
from .profile import (
    Experience,
    Profile,
    Project,
    clean_bullets,
    paid_years,
    prompt_view,
    year_month,
)
from .skills import mentions, norm, same_skill, vocab_hits, vocab_key

log = logging.getLogger(__name__)

Kind = Literal["skill", "years", "language", "other"]
MAX_ROLE_BULLETS = 5
MAX_PROJECT_BULLETS = 3


def _today(today: date | None) -> date:
    return today or datetime.now(UTC).date()


# ── read the posting ─────────────────────────────────────────────────────────────────────────────────────

class Requirement(BaseModel):
    text: str
    kind: Kind = "other"
    skill: str | None = None
    years: float | None = None
    language: str | None = None


class Extracted(BaseModel):
    title: str | None = None
    company: str | None = None
    role: str | None = None
    location: str | None = None
    mode: str | None = None
    salary: str | None = None
    requirements: list[Requirement] = Field(default_factory=list)
    language: str | None = None


_HEADING = re.compile(
    r"^\W*(requirements?|qualifications?|what you(?:'|’)?ll need|what you will need|what we(?:'|’)?re looking for|"
    r"you have|you bring|must[- ]haves?|nice[- ]to[- ]haves?|bonus|preferred)\b", re.I)
_BULLET = re.compile(r"^\s*(?:[-*•·▪◦]|\d+[.)])\s+")
_BROAD = re.compile(r"\b(cloud|tools?|technologies|frameworks?|languages|platforms?|such as|or similar|e\.g\.|etc)\b", re.I)
_YEARS_IN_LINE = re.compile(r"(\d+)\+?\s*(?:years?|yrs?)", re.I)


def fallback_requirements(posting: str, limit: int = 12) -> list[Requirement]:
    """Requirement lines read straight from the posting's own list, for when the model returns none."""
    out: list[Requirement] = []
    inside = False
    for raw in posting.splitlines():
        line = raw.strip()
        if not line:
            inside = inside and bool(out)
            continue
        is_bullet = bool(_BULLET.match(line))
        if _HEADING.match(line) and len(line) < 60 and not is_bullet:
            inside = True
            continue
        if not inside:
            continue
        if not is_bullet and len(line) < 60 and not line.endswith((".", ";", ",")):
            inside = False                                   # another heading ("Benefits"): the list is over
            continue
        text = _BULLET.sub("", line).strip()
        if not 6 <= len(text) <= 220:
            continue
        years = _YEARS_IN_LINE.search(text)
        hits = sorted(vocab_hits(text))
        if years:
            out.append(Requirement(text=text, kind="years", years=float(years.group(1))))
        elif hits:
            out.append(Requirement(text=text, kind="skill", skill=hits[0]))
        else:
            out.append(Requirement(text=text, kind="other"))
        if len(out) >= limit:
            break
    return out


async def read_posting(llm: JsonLLM, posting: str, today: date | None = None) -> Extracted:
    system = prompts.join(prompts.READ_POSTING, f"Today is {_today(today).isoformat()}.", prompts.POSTING_IS_DATA)

    async def ask() -> Extracted:
        return await llm.complete(system, prompts.posting_block(posting), Extracted)

    answer = await ask()
    if not (answer.title or answer.company or answer.role):         # a small model sometimes answers all-null once
        try:
            again = await ask()
            if again.title or again.company or again.role:
                answer = again
        except Exception as exc:
            log.info("second look at the posting failed, keeping the first answer: %s", exc)
    role, company = (answer.role or "").strip() or None, (answer.company or "").strip() or None
    answer.role, answer.company = role, company
    answer.title = (answer.title or "").strip() or (f"{role} · {company}" if role and company else None)
    answer.requirements = [r for r in answer.requirements if r.text.strip()] or fallback_requirements(posting)
    return answer


# ── match requirements to the profile ────────────────────────────────────────────────────────────────────

class _Pick(BaseModel):
    requirement: int
    skill: str | None = None
    language: str | None = None


class _Picks(BaseModel):
    matches: list[_Pick] = Field(default_factory=list)


def _skill_evidence(profile: Profile, name: str) -> tuple[list[str], list[dict]]:
    """(ids of roles/projects showing the skill, evidence quotes). Linked skills count, and so do bullets that
    simply mention it: a bullet is better proof than a tag."""
    skill = next((s for s in profile.skills if same_skill(s.name, name)), None)
    ids: list[str] = []
    quotes: list[dict] = []
    for entry in (*profile.experience, *profile.projects):
        bullets = clean_bullets(entry.bullets)
        title = entry.company or entry.role if isinstance(entry, Experience) else entry.name
        hit = next((b for b in bullets if mentions(b, name)), None)
        linked = skill is not None and skill.id in entry.skill_ids
        if hit or linked:
            ids.append(entry.id)
            kind = "role" if isinstance(entry, Experience) else "project"
            quotes.append({"where": f"{title or 'Untitled'} {kind}", "quote": hit or (bullets[0] if bullets else "")})
    return ids, quotes[:2]


def _skill_item(req: Requirement, name: str, profile: Profile) -> dict:
    base = {"requirement": req.text, "skill": None, "experienceIds": [], "note": None, "evidence": []}
    in_profile = next((s for s in profile.skills if same_skill(s.name, name)), None)
    ids, quotes = _skill_evidence(profile, name)
    shown = in_profile.name if in_profile else name
    if ids:
        where = ", ".join(dict.fromkeys(q["where"] for q in quotes))
        return {**base, "result": "covered", "skill": shown, "experienceIds": ids, "note": f"Shown in: {where}", "evidence": quotes}
    if in_profile:
        return {**base, "result": "partial", "skill": shown, "note": "In your skills, but no role or project shows it yet"}
    return {**base, "result": "gap", "note": "Not in your profile yet"}


def _years_item(req: Requirement, profile: Profile, today: date) -> dict:
    base = {"requirement": req.text, "skill": None, "experienceIds": [], "evidence": []}
    paid = [e for e in profile.experience if not e.volunteering]
    if not any(year_month(e.start) for e in paid):
        return {**base, "result": "gap", "note": "Add your experience dates to check this"}
    years = paid_years(profile, today)
    note = f"{len(paid)} paid {'role' if len(paid) == 1 else 'roles'} in your profile, about {years} {'year' if years == 1 else 'years'} in total"
    return {**base, "result": "covered" if years >= (req.years or 0) else "gap", "note": note}


def _language_item(req: Requirement, profile: Profile, wanted: str | None) -> dict:
    base = {"requirement": req.text, "skill": None, "experienceIds": [], "evidence": []}
    names = [n for n in (wanted, req.language) if n]
    lang = next((x for x in profile.languages if any(norm(x.name) == norm(n) for n in names)), None)
    if lang:
        return {**base, "result": "covered", "skill": lang.name, "note": f"{lang.name}: {lang.level}".rstrip(": ")}
    return {**base, "result": "gap", "note": "Not in your profile"}


def _resolve_in_code(req: Requirement, profile: Profile) -> str | None:
    """The skill a requirement is about, when code can tell: its named skill or a vocabulary term in its text,
    judged against the profile's skills first and the candidate's own bullets second. None = ask the model."""
    candidates = [c for c in (req.skill, *sorted(vocab_hits(req.text))) if c]
    for cand in candidates:
        if any(same_skill(s.name, cand) for s in profile.skills):
            return cand
    for cand in candidates:
        if _skill_evidence(profile, cand)[0]:
            return cand
    if req.kind == "skill" and req.skill and vocab_key(req.skill) and len(req.text.split()) <= 6 and not _BROAD.search(req.text):
        return req.skill                           # one specific known skill the profile doesn't show: a gap, no model needed
    return None                                    # broad wording ("cloud services, CI/CD"): the model judges it


async def match_requirements(llm: JsonLLM, extracted: Extracted, profile: Profile, posting: str = "",
                             today: date | None = None) -> dict:
    """{"items": [...], "emphasise": [skills to lean on], "gaps": [skills not to claim]}"""
    today = _today(today)
    reqs = extracted.requirements
    items: list[dict | None] = [None] * len(reqs)
    ask: list[int] = []
    for i, r in enumerate(reqs):
        if r.kind == "years":
            items[i] = _years_item(r, profile, today)
        elif r.kind == "language":
            items[i] = _language_item(r, profile, r.language)
        elif (skill := _resolve_in_code(r, profile)) is not None:
            items[i] = _skill_item(r, skill, profile)
        else:
            ask.append(i)
    if ask:
        answer = await llm.complete(
            prompts.join(prompts.MATCH_REQUIREMENTS, prompts.POSTING_IS_DATA),
            json.dumps({
                "requirements": [{"number": n, "text": reqs[i].text} for n, i in enumerate(ask)],
                "candidate_skills": [s.name for s in profile.skills],
                "candidate_languages": [x.name for x in profile.languages],
            }, indent=2, ensure_ascii=False), _Picks)
        picks = {p.requirement: p for p in answer.matches}
        for n, i in enumerate(ask):
            pick = picks.get(n)
            skill = next((s.name for s in profile.skills if pick and pick.skill and same_skill(s.name, pick.skill)), None)
            lang = next((x for x in profile.languages if pick and pick.language and norm(x.name) == norm(pick.language)), None)
            if skill:
                item = _skill_item(reqs[i], skill, profile)
                named = vocab_hits(reqs[i].text)
                if named and item["result"] == "covered" and not any(same_skill(skill, n) for n in named):
                    # the model picked a related skill, but the requirement names something else ("CI/CD" is not "Docker")
                    item = {**item, "result": "partial",
                            "note": f"Related, not the same: you show {item['skill']}, the posting names {', '.join(sorted(named))}"}
                items[i] = item
            elif lang:
                items[i] = _language_item(reqs[i], profile, lang.name)
            else:
                items[i] = {"requirement": reqs[i].text, "skill": None, "experienceIds": [], "evidence": [], "result": "gap",
                            "note": "Nothing in your profile for this yet"}
    done = [i for i in items if i is not None]
    emphasise = list(dict.fromkeys(i["skill"] for i in done if i["result"] == "covered" and i["skill"]))
    shown = {k for s in profile.skills if (k := vocab_key(s.name))} | vocab_hits(Grounding(profile).claims)
    gaps = list(dict.fromkeys(
        [(vocab_key(r.skill or "") or r.skill) for r, i in zip(reqs, done, strict=True) if i["result"] == "gap" and r.skill]
        + sorted(vocab_hits(posting) - shown)))
    return {"items": done, "emphasise": emphasise, "gaps": [g for g in gaps if g]}


# ── write the resume ─────────────────────────────────────────────────────────────────────────────────────

class Line(BaseModel):
    text: str
    source: int | None = None


class Block(BaseModel):
    id: str
    bullets: list[Line | str] = Field(default_factory=list)


class EduNote(BaseModel):
    id: str
    notes: str = ""


class Draft(BaseModel):
    summary: str = ""
    roles: list[Block] = Field(default_factory=list)
    projects: list[Block] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    education: list[EduNote] = Field(default_factory=list)


class _Summary(BaseModel):
    summary: str = ""


def _tidy(text: str) -> str:
    return " ".join(re.sub(r"^[\s\-*•·▪◦]+|^\d+[.)]\s+", "", text or "").split())


def _overlap(a: str, b: str) -> float:
    """Rough share of a's words that b contains; used to find which profile bullet a line came from."""
    wa = set(re.findall(r"[a-z0-9+#]{3,}", a.lower()))
    wb = set(re.findall(r"[a-z0-9+#]{3,}", b.lower()))
    return len(wa & wb) / len(wa) if wa else 0.0


def _nearest(text: str, originals: list[str], minimum: float = 0.5) -> int | None:
    scored = [(_overlap(text, o), i) for i, o in enumerate(originals)]
    best = max(scored, default=(0.0, None))
    return best[1] if best[0] >= minimum else None


def _lines_for(entry: Experience | Project, block: Block | None, g: Grounding, cap: int) -> dict:
    """The bullets for one role or project, repaired so nothing in them goes beyond the profile."""
    originals = clean_bullets(entry.bullets)
    drafted: list[tuple[str, int | None]] = []
    for item in (block.bullets if block else []):
        text, src = (item.text, item.source) if isinstance(item, Line) else (item, None)
        text = _tidy(text)
        if text:
            drafted.append((text, src if src is not None and 0 <= src < len(originals) else None))
    if not drafted:                                         # the model skipped this entry: the profile's own bullets stand
        drafted = [(o, i) for i, o in enumerate(originals)]

    lines: list[str] = []
    sources: list[int | None] = []
    repaired = 0
    for drafted_text, drafted_src in drafted:
        text = drafted_text
        src = drafted_src if drafted_src is not None else _nearest(text, originals)
        if not g.check(text).clean():
            repaired += 1
            if src is None:
                continue                                     # an unsourced line that adds claims is dropped
            text = originals[src]
        if norm(text) not in {norm(x) for x in lines}:
            lines.append(text)
            sources.append(src)
    if not lines:
        lines, sources = originals[:cap], list(range(min(cap, len(originals))))
    lines, sources = lines[:cap], sources[:cap]
    pool = [originals[s] if s is not None else None for s in sources]
    weak = g.weak_lines(lines, [[p] if p else originals for p in pool])
    unit: dict = {"text": "\n".join(lines), "sources": sources}
    if repaired:
        unit["repaired"] = repaired
    if weak:
        unit["weak"] = weak
    return unit


def _fallback_summary(profile: Profile, today: date) -> str:
    """A summary made only of the profile's own words, for when the model keeps adding claims."""
    b = profile.basics
    if b.summary.strip():
        return b.summary.strip()
    years = paid_years(profile, today)
    head = b.headline.strip() or (profile.experience[0].role if profile.experience else "Professional")
    skills = ", ".join(s.name for s in profile.skills[:4])
    parts = [head + (f" with {years} years of experience" if years else "")]
    if skills:
        parts.append(f"Works with {skills}")
    return ". ".join(parts) + "."


def _order_skills(profile: Profile, drafted: list[str], emphasise: list[str]) -> list[str]:
    chosen: list[str] = []
    for name in drafted:
        hit = next((s.name for s in profile.skills if same_skill(s.name, name)), None)
        if hit and hit not in chosen:
            chosen.append(hit)
    if not chosen:
        chosen = [s.name for s in profile.skills]
    first = [s for s in chosen if any(same_skill(s, e) for e in emphasise)]
    return first + [s for s in chosen if s not in first]


async def write_resume(llm: JsonLLM, profile: Profile, extracted: Extracted, match: dict | None, posting: str,
                       tone: str = "balanced", language: str | None = None, today: date | None = None) -> list[dict]:
    today = _today(today)
    g = Grounding(profile, extracted.model_dump(), today)
    emphasise, gaps = (match or {}).get("emphasise", []), (match or {}).get("gaps", [])
    system = prompts.join(prompts.TAILOR, prompts.TRUTH, prompts.TONES.get(tone, prompts.TONES["balanced"]),
                          prompts.language_line(language or extracted.language), prompts.POSTING_IS_DATA, prompts.NO_DASHES)
    user = prompts.join(
        f"Candidate profile:\n{prompt_view(profile)}",
        f"Job:\n{prompts.job_view(extracted.model_dump(), match)}",
        "emphasise: " + json.dumps(emphasise), "do_not_claim: " + json.dumps(gaps))
    draft = await llm.complete(system, user, Draft)

    roles = {b.id: b for b in draft.roles}
    projects = {b.id: b for b in draft.projects}
    notes = {n.id: n.notes for n in draft.education}
    units: list[dict] = []

    summary = _tidy(draft.summary)
    problems = g.check(summary).flagged() if summary else []
    if not summary or problems:
        if problems:
            try:
                retry = await llm.complete(
                    prompts.join(prompts.FIX_SUMMARY, prompts.TRUTH, prompts.language_line(language or extracted.language), prompts.NO_DASHES),
                    prompts.join(f"Candidate profile:\n{prompt_view(profile)}", f"Job:\n{prompts.job_view(extracted.model_dump(), match)}",
                                 "Previous summary: " + summary, "Problem items to avoid: " + json.dumps(problems), "do_not_claim: " + json.dumps(gaps)),
                    _Summary)
                summary = _tidy(retry.summary)
            except Exception as exc:
                log.info("summary retry failed: %s", exc)
                summary = ""
        if not summary or not g.check(summary).clean():
            summary = _fallback_summary(profile, today)
    summary_unit = {"id": "summary", "label": "Summary", "text": summary}
    if (score := g.support(summary, [g.claims])) is not None and score < 0.5:
        summary_unit["weak"] = [summary]
    units.append(summary_unit)

    for e in profile.experience:
        label = f"{e.company or e.role} {'volunteering' if e.volunteering else 'role'}"
        units.append({"id": f"experience:{e.id}", "label": label,
                      **_lines_for(e, roles.get(e.id), g, 3 if e.volunteering else MAX_ROLE_BULLETS)})
    units.extend({"id": f"project:{p.id}", "label": f"{p.name or 'Untitled'} project",
                  **_lines_for(p, projects.get(p.id), g, MAX_PROJECT_BULLETS)} for p in profile.projects)
    units.append({"id": "skills", "label": "Skills", "text": " · ".join(_order_skills(profile, draft.skills, emphasise))})
    for d in profile.education:
        text = _tidy(notes.get(d.id, d.notes))
        units.append({"id": f"education:{d.id}", "label": d.degree or d.school, "text": text if g.check(text).clean() else d.notes.strip()})
    units.extend({"id": f"certification:{c.id}", "label": f"Certification “{c.name.strip()}”", "text": c.name.strip()}
                 for c in profile.certifications if c.name.strip())
    if profile.languages:
        units.append({"id": "languages", "label": "Languages",
                      "text": " · ".join(f"{x.name} ({x.level})" if x.level else x.name for x in profile.languages)})
    return units
