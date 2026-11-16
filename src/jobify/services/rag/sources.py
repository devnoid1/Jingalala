"""What gets indexed, and (just as important) what never does.

Never indexed, at any scope: founder or recruiter email addresses, phone numbers, application notes, recruiter
messages, resume contact lines. Founder emails are a paid unlock, so a retrieval answer must not leak one.
Catalog rows carry only what the product already shows every signed-in user (job text, company blurbs, founder
names and roles). User rows carry only that user's own profile and application facts.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

from sqlalchemy.orm import Session

from src.api.contract import scoped
from src.jobify.services.rag.chunking import chunk_text, clean
from src.jobify.services.rag.store import Source
from src.models import (
    Application,
    CandidateProfile,
    CompanyFounder,
    Job,
    PortfolioCompany,
    ResumeProfile,
    User,
)


def _json(v: Any, default):
    try:
        out = json.loads(v) if isinstance(v, str) else v
    except ValueError:
        return default
    return out if isinstance(out, type(default)) else default


def _line(label: str, *vals: Any) -> str:
    items = [str(v).strip() for v in vals if v not in (None, "", [], {})]
    return f"{label}: {', '.join(items)}" if items else ""


def _join(*lines: str) -> str:
    return "\n".join(x for x in lines if x)


# --- catalog ---------------------------------------------------------------------------------------

def job_source(j: Job) -> Source | None:
    if not (j.title and (j.description or j.tags or j.skill_keys)):
        return None
    pay = ""
    if j.salary_min or j.salary_max:
        lo, hi = (int(j.salary_min) if j.salary_min else None), (int(j.salary_max) if j.salary_max else None)
        pay = f"{lo or '?'}-{hi or '?'} {j.salary_currency or ''}".strip()
    head = _join(
        f"{j.title} at {j.company or 'an unnamed company'}",
        _line("Location", j.location, j.work_mode),
        _line("Level", j.experience_level),
        _line("Pay", pay),
        _line("Skills", *(_json(j.skill_keys, []) or _json(j.tags, []))[:12]),
    )
    # One passage per job: the facts above plus the start of the posting. CPU embedding costs ~2 s per passage on the
    # self-hosted server, and the title/skills/location/pay in `head` carry most of what questions ask about.
    body = chunk_text(j.description or "", max_pieces=1)
    pieces = [f"{head}\n{body[0]}" if body else head]
    return Source("job", str(j.id), f"{j.title} · {j.company or ''}".strip(" ·"), pieces,
                  {"jobId": j.id, "url": j.url or ""})


def company_source(c: PortfolioCompany, founders: list[CompanyFounder]) -> Source | None:
    if not c.name:
        return None
    people = [f"{f.full_name} ({f.title})" if f.title else f.full_name for f in founders if f.full_name][:8]
    text = _join(
        f"{c.name}" + (f": {clean(c.description)}" if c.description else ""),
        _line("Industry", *_json(c.industry_tags, [])[:6]),
        _line("Stage", c.funding_stage, c.batch_or_year),
        _line("Location", c.location),
        _line("Funding", c.funding_summary),
        _line("Investors", *_json(c.investors, [])[:6]),
        _line("Founders", *people),            # names and roles only: no emails, no bios, no links
        _line("Open roles on record", c.jobs_count),
    )
    return Source("company", str(c.id), c.name, chunk_text(text, max_pieces=2), {"companyId": c.id})


def catalog_jobs(db: Session, limit: int) -> Iterator[Source]:
    q = (db.query(Job).filter(Job.expired_at.is_(None)).order_by(Job.fetched_at.desc()).limit(limit))
    for j in q:
        s = job_source(j)
        if s:
            yield s


def catalog_companies(db: Session, limit: int) -> Iterator[Source]:
    for c in db.query(PortfolioCompany).order_by(PortfolioCompany.id).limit(limit):
        founders = db.query(CompanyFounder).filter(CompanyFounder.company_id == c.id).all()
        s = company_source(c, founders)
        if s:
            yield s


# --- one user's own data ---------------------------------------------------------------------------

def _dicts(items: Any) -> list[dict]:
    return [x for x in items or [] if isinstance(x, dict)]


def _names(items: Any, key: str = "name") -> list[str]:
    return [x[key] for x in _dicts(items) if x.get(key)]


def _overview_source(data: dict) -> Source | None:
    b = data.get("basics") or {}
    langs = [f"{x['name']} ({x['level']})" if x.get("level") else x["name"] for x in _dicts(data.get("languages")) if x.get("name")]
    edu = [", ".join(v for v in (e.get("degree"), e.get("school"), e.get("end")) if v) for e in _dicts(data.get("education"))]
    certs = [", ".join(v for v in (c.get("name"), c.get("issuer"), c.get("year")) if v) for c in _dicts(data.get("certifications"))]
    overview = _join(
        _line("Headline", b.get("headline")),
        _line("Summary", clean(b.get("summary"))),
        _line("Location", b.get("city"), b.get("country")),
        _line("Skills", *_names(data.get("skills"))[:40]),
        _line("Languages", *langs),
        _line("Education", *edu),
        _line("Certifications", *certs),
        _line("Highlights", *_names(data.get("highlights"), "text")[:6]),
    )
    return (Source("profile", "overview", "Your profile overview", chunk_text(overview, max_pieces=3), {"section": "overview"})
            if overview else None)


def _experience_sources(data: dict) -> list[Source]:
    out = []
    for n, e in enumerate(_dicts(data.get("experience"))):
        dates = f"{e.get('start', '')} - {'present' if e.get('current') else e.get('end', '')}".strip(" -")
        text = _join(f"{e.get('role', '')} at {e.get('company', '')}".strip(), _line("When", dates),
                     _line("Where", e.get("location")), *[f"- {x}" for x in (e.get("bullets") or [])][:12])
        title = f"Your experience: {e.get('role', '')} · {e.get('company', '')}".strip(" ·")
        if text.strip():
            out.append(Source("resume", f"exp:{e.get('id', n)}", title, chunk_text(text, max_pieces=2), {"section": "experience"}))
    return out


def _project_sources(data: dict) -> list[Source]:
    out = []
    for n, p in enumerate(_dicts(data.get("projects"))):
        text = _join(p.get("name", ""), *[f"- {x}" for x in (p.get("bullets") or [])][:10])
        if text.strip():
            out.append(Source("resume", f"proj:{p.get('id', n)}", f"Your project: {p.get('name', '')}",
                              chunk_text(text, max_pieces=2), {"section": "project"}))
    return out


def _profile_sources(data: dict) -> list[Source]:
    overview = _overview_source(data)
    return [*([overview] if overview else []), *_experience_sources(data), *_project_sources(data)]


def user_profile_sources(db: Session, user: User) -> list[Source]:
    row = scoped(db.query(ResumeProfile), ResumeProfile, user).first()
    if row is not None:
        return _profile_sources(_json(row.data, {}))
    cp = db.query(CandidateProfile).filter(CandidateProfile.user_identifier == f"user_{user.id}").first()
    if cp is None:
        return []
    text = _join(_line("Headline", cp.headline), _line("Summary", clean(cp.bio_summary)),
                 _line("Skills", *_json(cp.skills, [])[:40]), _line("Target roles", *_json(cp.target_roles, [])),
                 _line("Target locations", *_json(cp.target_locations, [])))
    return [Source("profile", "overview", "Your profile overview", chunk_text(text, max_pieces=2), {"section": "overview"})] if text else []


def user_application_sources(db: Session, user: User) -> list[Source]:
    out: list[Source] = []
    for a in scoped(db.query(Application), Application, user).order_by(Application.id.desc()).limit(300):
        job = db.query(Job).filter(Job.id == a.job_id).first() if a.job_id else None
        company = a.company or (job.company if job else "") or "an unnamed company"
        role = a.position or (job.title if job else "") or "a role"
        offer = _json(a.offer_json, {})
        events = [e.get("title") for e in _json(a.events_json, []) if isinstance(e, dict) and e.get("title")]
        text = _join(
            f"Your application for {role} at {company}",
            _line("Stage", a.kanban_stage or a.status),
            _line("Applied", a.applied_at.date().isoformat() if a.applied_at else ""),
            _line("Next step", a.next_action_title,
                  a.next_action_due_at.date().isoformat() if a.next_action_due_at else ""),
            _line("Offer", offer.get("salary"), f"reply by {offer['deadline']}" if offer.get("deadline") else ""),
            _line("Timeline", *events[:8]),
        )                                   # no notes, no recruiter emails, no message bodies
        out.append(Source("application", str(a.id), f"Your application: {role} · {company}", [text],
                          {"applicationId": a.id}))
    return out
