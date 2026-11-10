"""The structured profile resumes are written from, plus the small helpers around it.

The profile is the ONLY source of facts for a tailored resume (CLAUDE.md section 1: never invent experience).
Every role, project, degree and skill has an id so model answers can point at them and unknown ids can be dropped.
"""

from __future__ import annotations

import json
import re
from datetime import date
from typing import Any

from pydantic import BaseModel, Field


class Basics(BaseModel):
    name: str = ""
    headline: str = ""
    email: str = ""
    phone: str = ""
    city: str = ""
    country: str = ""
    linkedin: str = ""
    website: str = ""
    summary: str = ""


class Skill(BaseModel):
    id: str
    name: str
    group: str = ""


class Language(BaseModel):
    name: str
    level: str = ""


class Experience(BaseModel):
    id: str
    role: str = ""
    company: str = ""
    location: str = ""
    start: str = ""           # as the candidate writes it: "Jan 2022", "2022", "01/2022"
    end: str = ""
    current: bool = False
    volunteering: bool = False
    bullets: list[str] = Field(default_factory=list)
    skill_ids: list[str] = Field(default_factory=list)


class Project(BaseModel):
    id: str
    name: str = ""
    link: str = ""
    start: str = ""
    end: str = ""
    bullets: list[str] = Field(default_factory=list)
    skill_ids: list[str] = Field(default_factory=list)


class Education(BaseModel):
    id: str
    degree: str = ""
    school: str = ""
    start: str = ""
    end: str = ""
    notes: str = ""


class Certification(BaseModel):
    id: str
    name: str = ""
    issuer: str = ""
    year: str = ""


class Highlight(BaseModel):
    """Something true the candidate wants used when it fits a job ("I speak at local meetups")."""

    text: str


class Profile(BaseModel):
    basics: Basics = Field(default_factory=Basics)
    skills: list[Skill] = Field(default_factory=list)
    languages: list[Language] = Field(default_factory=list)
    experience: list[Experience] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    education: list[Education] = Field(default_factory=list)
    certifications: list[Certification] = Field(default_factory=list)
    highlights: list[Highlight] = Field(default_factory=list)

    def usable(self) -> bool:
        """Enough to write from: a name and at least one role or project that has bullets."""
        has_work = any(e.bullets for e in (*self.experience, *self.projects))
        return bool(self.basics.name.strip()) and has_work


# ── dates ────────────────────────────────────────────────────────────────────────────────────────────────

_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")


def year_month(text: str | None) -> tuple[int, int | None] | None:
    """(year, month or None) from "Jan 2022", "January 2022", "2022" or "03/2021"; None when there is no year."""
    t = (text or "").strip().lower()
    y = re.search(r"\b(?:19|20)\d{2}\b", t)
    if not y:
        return None
    word = re.search(r"\b([a-z]{3})[a-z]*\b", t)
    if word and word.group(1) in _MONTHS:
        return int(y.group(0)), _MONTHS.index(word.group(1)) + 1
    num = re.search(r"\b(\d{1,2})[/-](?:19|20)\d{2}\b", t)
    return int(y.group(0)), (int(num.group(1)) if num and 1 <= int(num.group(1)) <= 12 else None)


def paid_months(profile: Profile, today: date) -> int:
    """Calendar months of paid work, overlapping roles counted once; volunteering does not count."""
    now = today.year * 12 + today.month - 1
    covered: set[int] = set()
    for e in profile.experience:
        begin = year_month(e.start)
        if e.volunteering or begin is None:
            continue
        first = begin[0] * 12 + (begin[1] or 1) - 1
        finish = year_month(e.end)
        last = now if e.current else (finish[0] * 12 + (finish[1] or 12) - 1 if finish else first)
        covered.update(range(first, min(last, now) + 1))
    return len(covered)


def paid_years(profile: Profile, today: date) -> int:
    return paid_months(profile, today) // 12


def date_label(start: str, end: str, current: bool = False) -> str:
    return " – ".join(p for p in (start.strip(), "Present" if current else end.strip()) if p)


# ── text views ───────────────────────────────────────────────────────────────────────────────────────────

def plain(text: str) -> str:
    """A bullet without **bold** marks, trimmed."""
    return re.sub(r"\*\*(.+?)\*\*", r"\1", text or "").strip()


def clean_bullets(bullets: list[str]) -> list[str]:
    return [b for b in (plain(x) for x in bullets) if b]


def claims_text(profile: Profile) -> str:
    """Everything the candidate can truthfully be said to have claimed, as one string."""
    b = profile.basics
    parts: list[str] = [b.name, b.headline, b.city, b.country, b.summary]
    parts += [f"{s.name} {s.group}" for s in profile.skills]
    parts += [f"{x.name} {x.level}" for x in profile.languages]
    for e in profile.experience:
        parts += [e.role, e.company, e.location, date_label(e.start, e.end, e.current), *clean_bullets(e.bullets)]
    for p in profile.projects:
        parts += [p.name, p.link, date_label(p.start, p.end), *clean_bullets(p.bullets)]
    for d in profile.education:
        parts += [d.degree, d.school, date_label(d.start, d.end), d.notes]
    for c in profile.certifications:
        parts += [c.name, c.issuer, c.year]
    parts += [h.text for h in profile.highlights]
    return "\n".join(p for p in parts if p and p.strip())


def prompt_view(profile: Profile) -> str:
    """The profile as the model sees it: no email, phone, address or links, bullets numbered for citation."""
    names = {s.id: s.name for s in profile.skills}

    def numbered(bullets: list[str]) -> list[dict[str, Any]]:
        return [{"i": i, "text": t} for i, t in enumerate(clean_bullets(bullets))]

    b = profile.basics
    view: dict[str, Any] = {
        "name": b.name, "headline": b.headline,
        "basedIn": ", ".join(x for x in (b.city, b.country) if x), "summary": b.summary,
        "skills": [s.name for s in profile.skills],
        "languages": [f"{x.name}: {x.level}".rstrip(": ") for x in profile.languages],
        "experience": [{
            "id": e.id, "role": e.role, "company": e.company, "location": e.location,
            "dates": date_label(e.start, e.end, e.current), **({"volunteering": True} if e.volunteering else {}),
            "bullets": numbered(e.bullets), "skillsUsed": [names[i] for i in e.skill_ids if i in names],
        } for e in profile.experience],
        "projects": [{
            "id": p.id, "name": p.name, "dates": date_label(p.start, p.end), "bullets": numbered(p.bullets),
            "skillsUsed": [names[i] for i in p.skill_ids if i in names],
        } for p in profile.projects],
        "education": [{"id": d.id, "degree": d.degree, "school": d.school, "dates": date_label(d.start, d.end), "notes": d.notes}
                      for d in profile.education],
    }
    if any(c.name.strip() for c in profile.certifications):
        view["certifications"] = [{"name": c.name, "issuer": c.issuer, "year": c.year} for c in profile.certifications if c.name.strip()]
    highlights = [h.text.strip() for h in profile.highlights if h.text.strip()]
    if highlights:
        view["highlights"] = highlights
    return json.dumps(view, indent=2, ensure_ascii=False)
