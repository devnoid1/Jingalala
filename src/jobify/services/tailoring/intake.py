"""Read an uploaded resume's text into the structured profile, checked against that text.

The model's answer is a proposal, never the result. Code keeps only what the resume itself supports:
  - employer, school, certificate and project names must appear in the resume;
  - a bullet is snapped back to the resume line it came from (and dropped when no line matches), so bullets are
    the candidate's own words, not a paraphrase;
  - dates need their year in the resume; skills must be named in it; contact details must be present verbatim.
Code also fills in what the model tends to miss: vocabulary skills that appear in the text, and a warning when
the resume has more dated entries than were read.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from pydantic import BaseModel, Field

from . import prompts
from .llm import JsonLLM
from .profile import Basics, Certification, Education, Experience, Language, Profile, Project, Skill
from .skills import norm, same_skill, vocab_hits

_DATE_RANGE = re.compile(
    r"\b(?:(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+)?(?:19|20)\d{2}\s*(?:-|–|—|to)\s*"
    r"(?:(?:(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+)?(?:19|20)\d{2}|present|current|now|today)\b", re.I)


class _Basics(BaseModel):
    name: str | None = None
    headline: str | None = None
    email: str | None = None
    phone: str | None = None
    city: str | None = None
    country: str | None = None
    linkedin: str | None = None
    website: str | None = None
    summary: str | None = None


class _Language(BaseModel):
    name: str
    level: str | None = None


class _Role(BaseModel):
    role: str | None = None
    company: str | None = None
    location: str | None = None
    start: str | None = None
    end: str | None = None
    current: bool = False
    volunteering: bool = False
    bullets: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)


class _Project(BaseModel):
    name: str | None = None
    link: str | None = None
    start: str | None = None
    end: str | None = None
    bullets: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)


class _Education(BaseModel):
    degree: str | None = None
    school: str | None = None
    start: str | None = None
    end: str | None = None
    notes: str | None = None


class _Cert(BaseModel):
    name: str | None = None
    issuer: str | None = None
    year: str | None = None


class Proposal(BaseModel):
    basics: _Basics = Field(default_factory=_Basics)
    skills: list[str] = Field(default_factory=list)
    languages: list[_Language] = Field(default_factory=list)
    experience: list[_Role] = Field(default_factory=list)
    projects: list[_Project] = Field(default_factory=list)
    education: list[_Education] = Field(default_factory=list)
    certifications: list[_Cert] = Field(default_factory=list)


def _squash(text: str | None) -> str:
    return " ".join(re.sub(r"\W+", " ", (text or "").casefold()).split())


def _words(text: str | None) -> set[str]:
    return {w for w in _squash(text).split() if len(w) >= 3}


class _Resume:
    """The resume text, with the checks the proposal must pass."""

    def __init__(self, text: str):
        self.raw = text.casefold()
        self.squashed = f" {_squash(text)} "
        self.words = _words(text)
        self.lines = [ln for ln in (re.sub(r"^[\s\-*•·▪◦]+", "", x).strip() for x in text.splitlines()) if len(ln) >= 8]

    def has(self, value: str | None) -> bool:
        v = _squash(value)
        return bool(v) and f" {v} " in self.squashed

    def own(self, value: str | None) -> str:
        v = (value or "").strip()
        return v if self.has(v) else ""

    def literal(self, value: str | None) -> str:
        v = (value or "").strip()
        return v if v and v.casefold() in self.raw else ""

    def share(self, value: str | None) -> float:
        ws = _words(value)
        return sum(w in self.words for w in ws) / len(ws) if ws else 0.0

    def paragraph(self, value: str | None, minimum: float = 0.6) -> str:
        v = (value or "").strip()
        return v if v and self.share(v) >= minimum else ""

    def when(self, value: str | None) -> str:
        v = (value or "").strip()
        if v.casefold() in {"present", "current", "now", "today"}:
            return "Present"
        years = re.findall(r"\b(?:19|20)\d{2}\b", v)
        return v if years and all(y in self.squashed for y in years) else ""

    def snap(self, bullet: str) -> str | None:
        """The resume line this bullet came from, or None when no line is close enough."""
        text = re.sub(r"^[\s\-*•·▪◦]+", "", bullet or "").strip()
        wa = _words(text)
        if not wa:
            return None
        best, best_score = None, 0.0
        for line in self.lines:
            wl = _words(line)
            score = len(wa & wl) / max(len(wa), 1)
            if score > best_score and len(wa & wl) / max(len(wl), 1) >= 0.5:    # and the line isn't mostly something else
                best, best_score = line, score
        return best if best_score >= 0.7 else None


def _bullets(items: list[str], src: _Resume) -> list[str]:
    out: list[str] = []
    for raw in items:
        line = src.snap(raw)
        if line and norm(line) not in {norm(x) for x in out}:
            out.append(line)
    return out


@dataclass
class Reading:
    profile: Profile
    warnings: list[str]


def verify(proposal: Proposal, resume: str) -> Reading:
    """The proposal as a profile, keeping only what the resume supports."""
    src = _Resume(resume)
    b = proposal.basics
    basics = Basics(name=src.literal(b.name), headline=src.paragraph(b.headline), email=src.literal(b.email),
                    phone=src.literal(b.phone), city=src.literal(b.city), country=src.literal(b.country),
                    linkedin=src.literal(b.linkedin), website=src.literal(b.website), summary=src.paragraph(b.summary))

    skills: list[Skill] = []

    def add_skill(name: str) -> None:
        if name and not any(same_skill(s.name, name) for s in skills):
            skills.append(Skill(id=f"s{len(skills) + 1}", name=name))

    for name in proposal.skills:
        if src.has((name or "").strip()):
            add_skill(name.strip())
    for name in sorted(vocab_hits(resume)):                 # recall: skills the resume names that the model didn't list
        add_skill(name)

    def ids(names: list[str]) -> list[str]:
        return [s.id for s in skills if any(same_skill(s.name, n) for n in names)]

    experience = []
    for r in proposal.experience:
        company, role = src.own(r.company), src.own(r.role)
        if company or role:
            experience.append(Experience(
                id=f"e{len(experience) + 1}", role=role, company=company, location=src.own(r.location),
                start=src.when(r.start), end="" if r.current else src.when(r.end), current=bool(r.current),
                volunteering=bool(r.volunteering), bullets=_bullets(r.bullets, src), skill_ids=ids(r.skills)))
    projects = []
    for p in proposal.projects:
        if name := src.own(p.name):
            projects.append(Project(id=f"p{len(projects) + 1}", name=name, link=src.literal(p.link), start=src.when(p.start),
                                    end=src.when(p.end), bullets=_bullets(p.bullets, src), skill_ids=ids(p.skills)))
    education = []
    for e in proposal.education:
        degree, school = src.own(e.degree), src.own(e.school)
        if degree or school:
            education.append(Education(id=f"d{len(education) + 1}", degree=degree, school=school, start=src.when(e.start),
                                       end=src.when(e.end), notes=src.paragraph(e.notes, 0.7)))
    certs = [Certification(id=f"c{i}", name=n, issuer=src.own(c.issuer), year=src.when(c.year))
             for i, (c, n) in enumerate(((c, src.own(c.name)) for c in proposal.certifications), start=1) if n]
    languages = [Language(name=x.name.strip(), level=src.own(x.level)) for x in proposal.languages if src.has(x.name)]

    warnings: list[str] = []
    ranges = len(_DATE_RANGE.findall(resume))
    read = sum(1 for x in (*experience, *projects, *education) if getattr(x, "start", ""))
    if ranges > read:
        warnings.append(f"The resume has {ranges} dated entries but {read} were read. Check your experience for anything missing.")
    return Reading(Profile(basics=basics, skills=skills, languages=languages, experience=experience, projects=projects,
                           education=education, certifications=certs), warnings)


async def read_resume(llm: JsonLLM, resume: str) -> Reading:
    proposal = await llm.complete(prompts.join(prompts.READ_RESUME, prompts.RESUME_IS_DATA), prompts.resume_block(resume), Proposal)
    return verify(proposal, resume)
