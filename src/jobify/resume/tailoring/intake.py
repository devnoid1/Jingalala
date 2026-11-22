"""Read an uploaded resume's text into the structured profile, checked against that text.

Two readers, merged:
  resume_parse.parse   deterministic, instant, no model: sections, dated entries, bullets, contacts. It is saved the
                       moment a file is uploaded, so the user sees their details at once.
  read_resume          the model organises the resume's NUMBERED logical lines (resume_parse.logical_lines) and answers
                       with line numbers plus short fields. Bullet text is then copied from the lines by number, so it
                       is the candidate's own words, can't be paraphrased, and can't be lost to a line-wrap mismatch;
                       the answer is ~5x shorter than writing the resume out, so it is fast and rarely truncated.
                       Names, dates, skills and contacts must still appear in the resume (_Resume checks).
The model's result is merged with the deterministic one (anything the model missed is kept), and when the model is
slow, down or answers badly, the deterministic reading stands: an upload never ends with an empty profile.

`verify` / `Proposal` (the model writing the whole resume out) remain for the older callers and tests.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from pydantic import BaseModel, Field

from . import prompts, resume_parse
from .llm import JsonLLM, LLMBadOutputError, LLMUnavailableError
from .profile import Basics, Certification, Education, Experience, Language, Profile, Project, Skill
from .resume_parse import DATE_RANGE, Line, logical_lines
from .skills import norm, same_skill, vocab_hits

log = logging.getLogger(__name__)
MAX_PROMPT_LINES = 260
MAX_ENTRY_BULLETS = 15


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
        # the author's lines (wrapped bullets re-joined), so a bullet that wrapped in the PDF still finds its line
        self.lines = [ln.text for ln in logical_lines(text) if len(ln.text) >= 8]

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
    ai_used: bool = True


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

    profile = Profile(basics=basics, skills=skills, languages=languages, experience=experience, projects=projects,
                      education=education, certifications=certs)
    return Reading(profile, warnings_for(profile, resume))


def warnings_for(profile: Profile, resume: str) -> list[str]:
    warnings: list[str] = []
    ranges = len(DATE_RANGE.findall(resume))
    read = sum(1 for x in (*profile.experience, *profile.projects, *profile.education) if getattr(x, "start", ""))
    if ranges > read:
        warnings.append(f"The resume has {ranges} dated entries but {read} were read. Check your experience for anything missing.")
    if not profile.basics.name:
        warnings.append("We couldn't find your name at the top of the resume. Add it so resumes can be written.")
    if profile.experience and not any(e.bullets for e in profile.experience):
        warnings.append("No bullet points were found under your roles. Add what you did in each role.")
    return warnings


# ── the line-numbered reading (current) ──────────────────────────────────────────────────────────────────

class _LRole(BaseModel):
    role: str | None = None
    company: str | None = None
    location: str | None = None
    start: str | None = None
    end: str | None = None
    current: bool = False
    volunteering: bool = False
    lines: list[int] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)


class _LProject(BaseModel):
    name: str | None = None
    link: str | None = None
    start: str | None = None
    end: str | None = None
    lines: list[int] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)


class _LEducation(BaseModel):
    degree: str | None = None
    school: str | None = None
    start: str | None = None
    end: str | None = None
    lines: list[int] = Field(default_factory=list)


class LineProposal(BaseModel):
    name: str | None = None
    headline: str | None = None
    email: str | None = None
    phone: str | None = None
    city: str | None = None
    country: str | None = None
    linkedin: str | None = None
    website: str | None = None
    summary_lines: list[int] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    languages: list[_Language] = Field(default_factory=list)
    experience: list[_LRole] = Field(default_factory=list)
    projects: list[_LProject] = Field(default_factory=list)
    education: list[_LEducation] = Field(default_factory=list)
    certifications: list[_Cert] = Field(default_factory=list)


def numbered(lines: list[Line]) -> str:
    return "\n".join(f"L{i}: {'• ' if ln.bullet else ''}{ln.text}"
                     for i, ln in enumerate(lines[:MAX_PROMPT_LINES], start=1))


def verify_lines(p: LineProposal, lines: list[Line], resume: str) -> Profile:
    """The model's line-numbered answer as a profile. Every value is checked against the resume; bullet text is the
    line itself. A line is used once, and never a heading or a role's own header/date line."""
    src = _Resume(resume)
    used: set[int] = set()

    def take(nums: list[int], *header: str) -> list[str]:
        heads = {norm(h) for h in header if h}
        out = []
        for n in nums:
            if not isinstance(n, int) or not 1 <= n <= len(lines) or n - 1 in used:
                continue
            index = n - 1
            t = lines[index].text
            if resume_parse.heading_of(t) or (not lines[index].bullet and ((DATE_RANGE.search(t) and len(t) < 80) or norm(t) in heads)):
                continue
            # an entry's own header line ("OpenLedger (github.com/...)", "Senior Engineer, Northwind, Pune") is not a bullet
            if not lines[index].bullet and any(norm(t).startswith(h) for h in heads) and (
                    resume_parse.URL.search(t) or DATE_RANGE.search(t) or len(t.split()) <= 8):
                continue
            used.add(index)
            out.append(t)
        return out

    basics = Basics(name=src.own(p.name), headline=src.paragraph(p.headline), email=src.literal(p.email),
                    phone=src.literal(p.phone), city=src.own(p.city), country=src.own(p.country),
                    linkedin=src.literal(p.linkedin), website=src.literal(p.website),
                    summary=" ".join(take(p.summary_lines))[:1500])
    skills: list[Skill] = []
    for name in [*p.skills, *sorted(vocab_hits(resume))]:
        n = (name or "").strip()
        if n and len(n) <= 40 and src.has(n) and not any(same_skill(s.name, n) for s in skills):
            skills.append(Skill(id=f"s{len(skills) + 1}", name=n))

    def ids(names: list[str], texts: list[str]) -> list[str]:
        blob = " ".join(texts)
        return [s.id for s in skills if any(same_skill(s.name, n) for n in names)
                or re.search(rf"(?<![\w+#]){re.escape(s.name)}(?![\w+#])", blob, re.I)]

    experience = []
    for r in p.experience:
        company, role = src.own(r.company), src.own(r.role)
        if company or role:
            bullets = take(r.lines, company, role)[:MAX_ENTRY_BULLETS]
            experience.append(Experience(
                id=f"e{len(experience) + 1}", role=role, company=company, location=src.own(r.location),
                start=src.when(r.start), end="" if r.current else src.when(r.end), current=bool(r.current),
                volunteering=bool(r.volunteering), bullets=bullets, skill_ids=ids(r.skills, [role, *bullets])))
    projects = []
    for x in p.projects:
        if name := src.own(x.name):
            bullets = take(x.lines, name)[:MAX_ENTRY_BULLETS]
            projects.append(Project(id=f"p{len(projects) + 1}", name=name, link=src.literal(x.link), start=src.when(x.start),
                                    end=src.when(x.end), bullets=bullets, skill_ids=ids(x.skills, [name, *bullets])))
    education = []
    for e in p.education:
        degree, school = src.own(e.degree), src.own(e.school)
        if degree or school:
            education.append(Education(id=f"d{len(education) + 1}", degree=degree, school=school, start=src.when(e.start),
                                       end=src.when(e.end), notes="; ".join(take(e.lines, degree, school))[:300]))
    certs = [Certification(id=f"c{i}", name=n, issuer=src.own(c.issuer), year=src.when(c.year))
             for i, (c, n) in enumerate(((c, src.own(c.name)) for c in p.certifications), start=1) if n]
    languages = [Language(name=x.name.strip(), level=src.own(x.level)) for x in p.languages if src.has(x.name)]
    return Profile(basics=basics, skills=skills, languages=languages, experience=experience, projects=projects,
                   education=education, certifications=certs)


# ── merging the two readings ─────────────────────────────────────────────────────────────────────────────

_LEGAL = re.compile(r"\b(inc|llc|ltd|pvt|private|limited|corp|corporation|co|gmbh|plc|technologies|technology|labs)\b\.?", re.I)


def _key(text: str) -> str:
    return norm(_LEGAL.sub("", text or ""))


def _same(a: str, b: str) -> bool:
    ka, kb = _key(a), _key(b)
    return bool(ka and kb) and (ka in kb or kb in ka)


def _union(first: list[str], second: list[str], cap: int = MAX_ENTRY_BULLETS) -> list[str]:
    seen = {norm(x) for x in first}
    return (first + [x for x in second if norm(x) not in seen])[:cap]


def _fill(dst, src, fields: tuple[str, ...]) -> None:
    for f in fields:
        if not getattr(dst, f) and getattr(src, f):
            setattr(dst, f, getattr(src, f))


def _same_experience(a: Experience, b: Experience) -> bool:
    same_role = bool(a.role and b.role and _same(a.role, b.role))
    same_company = bool(a.company and b.company and _same(a.company, b.company))
    same_start = bool(a.start and b.start and norm(a.start) == norm(b.start))
    if a.start and b.start and not same_start:
        return False
    return (same_start and (same_role or same_company)) or (same_role and same_company)


def _merge_entries(out: Profile, parsed: Profile, linked: dict[int, set[str]]) -> None:
    """Roles and projects the model missed are added; bullets it missed are appended to the matching entry."""
    names_p = {s.id: s.name for s in parsed.skills}
    for pe in parsed.experience:
        me = next((e for e in out.experience if _same_experience(e, pe)), None)
        if me is None:
            me = pe.model_copy(deep=True)
            out.experience.append(me)
            linked[id(me)] = set()
        else:
            _fill(me, pe, ("role", "company", "location", "start", "end"))
            me.current = me.current or (pe.current and not me.end)
            me.bullets = _union(me.bullets, pe.bullets)
        linked[id(me)] |= {names_p[i] for i in pe.skill_ids if i in names_p}
    for pp in parsed.projects:
        mp = next((x for x in out.projects if _same(x.name, pp.name)), None)
        if mp is None:
            mp = pp.model_copy(deep=True)
            out.projects.append(mp)
            linked[id(mp)] = set()
        else:
            mp.link = mp.link or pp.link
            mp.bullets = _union(mp.bullets, pp.bullets)
        linked[id(mp)] |= {names_p[i] for i in pp.skill_ids if i in names_p}


def merge(model: Profile, parsed: Profile) -> Profile:
    """The model's reading, with anything it missed filled from the deterministic one. Skill links are re-resolved by
    name afterwards, so ids from either reading never point at the wrong skill."""
    names_m = {s.id: s.name for s in model.skills}
    out = model.model_copy(deep=True)
    _fill(out.basics, parsed.basics, tuple(Basics.model_fields))
    linked: dict[int, set[str]] = {id(e): {names_m[i] for i in e.skill_ids if i in names_m} for e in (*out.experience, *out.projects)}
    _merge_entries(out, parsed, linked)
    for pd in parsed.education:
        md = next((d for d in out.education if _same(d.school, pd.school) or (d.degree and _same(d.degree, pd.degree))), None)
        if md is None:
            out.education.append(pd.model_copy(deep=True))
        else:
            _fill(md, pd, ("degree", "school", "start", "end", "notes"))
    out.certifications += [pc.model_copy(deep=True) for pc in parsed.certifications
                           if not any(_same(c.name, pc.name) for c in out.certifications)]
    if not out.languages:
        out.languages = [x.model_copy() for x in parsed.languages]

    skills: list[Skill] = []
    for name in [*(s.name for s in model.skills), *(s.name for s in parsed.skills)]:
        if not any(same_skill(s.name, name) for s in skills):
            skills.append(Skill(id=f"s{len(skills) + 1}", name=name))
    out.skills = skills
    for group, prefix in ((out.experience, "e"), (out.projects, "p")):
        for n, e in enumerate(group, start=1):
            e.skill_ids = [s.id for s in skills if any(same_skill(s.name, x) for x in linked.get(id(e), set()))]
            e.id = f"{prefix}{n}"
    for n, d in enumerate(out.education, start=1):
        d.id = f"d{n}"
    for n, c in enumerate(out.certifications, start=1):
        c.id = f"c{n}"
    return out


async def read_resume(llm: JsonLLM, resume: str) -> Reading:
    """Deterministic reading + the model's line-numbered reading, merged. The model failing is not an error: the
    deterministic reading is returned with ai_used=False."""
    lines = logical_lines(resume)
    visible_lines = lines[:MAX_PROMPT_LINES]
    parsed = resume_parse.parse(resume)
    try:
        proposal = await llm.complete(prompts.join(prompts.READ_RESUME_LINES, prompts.RESUME_IS_DATA),
                                      prompts.resume_block(numbered(visible_lines)), LineProposal)
        profile, ai = merge(verify_lines(proposal, visible_lines, resume), parsed), True
    except (LLMUnavailableError, LLMBadOutputError) as exc:
        log.info("resume read without the model (%s): using the deterministic reading", type(exc).__name__)
        profile, ai = parsed, False
    return Reading(profile, warnings_for(profile, resume), ai)
