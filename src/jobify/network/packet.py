"""The referral packet: what a user sends a possible referrer for one job, assembled from their own words.

A packet is a short plain-text message (three lines at most), the job link and one résumé the user picks: the one
tailored for this job, or their résumé profile. Nothing is stored, sent, charged or inferred here, and no model runs:

* The summary is built from facts already on file: the person's name from their résumé profile, the role and employer
  from the job or application, the summary of the chosen résumé, and one line of their own recent work, copied as written.
* The user can edit it. Every edit is checked against the résumé profile with the same grounding rules the résumé writer
  uses (a name, tool, figure or credential the profile does not back is reported), and the packet is not ready while
  anything is reported. The job posting never backs a claim.
* The résumé is rendered as plain text from the saved profile or the saved tailored version. Email, phone and links are
  left out: the user adds their own contact details when they send it.

Sharing stays with the user (they copy the text or open the résumé page); recording a referral step stays a separate click.
"""

import json
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy.orm import Session

from src.api.contract import scoped
from src.core.models import TailoredResume, User
from src.jobify.network import service
from src.jobify.resume import studio
from src.jobify.resume.tailoring.grounding import Grounding
from src.jobify.resume.tailoring.profile import Profile, clean_bullets, date_label

MAX_SUMMARY_CHARS = 600
MAX_SUMMARY_LINES = 3
MAX_LINE_CHARS = 280


class PacketRequest(BaseModel):
    applicationId: int | None = Field(default=None, ge=1, le=2_147_483_647)
    jobId: int | None = Field(default=None, ge=1, le=2_147_483_647)
    resume: Literal["tailored", "profile"] = "profile"
    summary: str | None = Field(default=None, max_length=MAX_SUMMARY_CHARS)

    @model_validator(mode="after")
    def _one_target(self):
        if (self.applicationId is None) == (self.jobId is None):
            raise ValueError("Give exactly one of applicationId or jobId")
        return self

    @field_validator("summary")
    @classmethod
    def _lines(cls, value: str | None) -> str | None:
        if value is None:
            return None
        lines = [line.strip() for line in value.replace("\r\n", "\n").split("\n") if line.strip()]
        if len(lines) > MAX_SUMMARY_LINES:
            raise ValueError(f"Keep the summary to {MAX_SUMMARY_LINES} lines")
        if any(len(line) > MAX_LINE_CHARS for line in lines):
            raise ValueError(f"Keep each line under {MAX_LINE_CHARS} characters")
        return "\n".join(lines)


def _sentences(text: str, limit: int) -> str:
    """The first sentence or two of `text`, whole, within `limit` characters. Empty when even one will not fit."""
    parts = [part.strip() for part in text.replace("\n", " ").split(". ") if part.strip()]
    out = ""
    for part in parts:
        piece = part if part.endswith((".", "!", "?")) else part + "."
        if len(f"{out} {piece}".strip()) > limit:
            break
        out = f"{out} {piece}".strip()
    return out


def _unit_lines(unit: dict) -> list[str]:
    return [line.strip() for line in str(unit.get("text") or "").split("\n") if line.strip()]


def _heading(parts: list[str], dates: str) -> str:
    text = ", ".join(part.strip() for part in parts if part and part.strip())
    return f"{text} ({dates})" if text and dates else text or dates


def profile_text(profile: Profile) -> str:
    """The résumé profile as plain text. No email, phone, address or links."""
    b = profile.basics
    out = [b.name.strip(), b.headline.strip(), b.summary.strip()]
    if profile.skills:
        out += ["", "Skills: " + ", ".join(s.name for s in profile.skills if s.name.strip())]
    for e in profile.experience:
        out += ["", _heading([e.role, e.company], date_label(e.start, e.end, e.current))]
        out += [f"- {line}" for line in clean_bullets(e.bullets)]
    for p in profile.projects:
        out += ["", _heading([p.name], date_label(p.start, p.end))]
        out += [f"- {line}" for line in clean_bullets(p.bullets)]
    for d in profile.education:
        out += ["", _heading([d.degree, d.school], date_label(d.start, d.end))]
    return "\n".join(line for line in out if line is not None).strip()


def tailored_text(row: TailoredResume, profile: Profile) -> str:
    units = json.loads(row.units or "[]")
    out = [profile.basics.name.strip()]
    for unit in units:
        lines = _unit_lines(unit)
        if not lines:
            continue
        out += ["", str(unit.get("label") or "").strip()]
        out += lines if unit.get("id") in ("headline", "summary", "skills", "languages") else [f"- {line}" for line in lines]
    return "\n".join(out).strip()


def _tailored(db: Session, user: User, job_id: int | None) -> TailoredResume | None:
    if job_id is None:
        return None
    return scoped(db.query(TailoredResume), TailoredResume, user).filter(TailoredResume.job_id == job_id).first()


def draft_summary(profile: Profile, context: dict, row: TailoredResume | None) -> str:
    """Three lines at most, each from something already on file."""
    name = profile.basics.name.strip()
    title, company = context["title"], context["company"]
    role = f"the {title} role" if title else "a role"
    where = f" at {company}" if company else ""
    lines = [f"{name} is applying for {role}{where}."]
    summary_unit = next((u for u in json.loads(row.units or "[]") if u.get("id") == "summary"), None) if row else None
    about = (summary_unit or {}).get("text", "").strip() or profile.basics.summary.strip()
    about = _sentences(about, MAX_LINE_CHARS) if about else ""
    if not about and profile.basics.headline.strip():
        about = _sentences(profile.basics.headline.strip(), MAX_LINE_CHARS)
    if about:
        lines.append(about)
    recent = next((clean_bullets(e.bullets)[0] for e in (*profile.experience, *profile.projects) if clean_bullets(e.bullets)), "")
    if recent and len(recent) <= MAX_LINE_CHARS - len("Recent work: "):
        lines.append(f"Recent work: {recent}")
    return "\n".join(lines[:MAX_SUMMARY_LINES])


def _issues(profile: Profile, context: dict, summary: str) -> list[str]:
    job = {"title": context["title"], "company": context["company"]}
    findings = Grounding(profile, job).check(summary).flagged()
    return [f"“{item}” isn’t in your résumé profile. Remove it or add it to your profile first." for item in findings]


def build(db: Session, user: User, request: PacketRequest) -> dict:
    context = service.referral_context(db, user, request.jobId, request.applicationId)
    profile, _ = studio.get_profile(db, user)
    if not profile.usable():
        raise HTTPException(status_code=422, detail="Add your name and at least one role or project with bullets to your résumé profile first.")
    row = _tailored(db, user, context["jobId"])
    if request.resume == "tailored" and row is None:
        raise HTTPException(status_code=409, detail="Write the résumé for this job first, or choose your résumé profile.")
    summary = request.summary if request.summary is not None else draft_summary(profile, context, row if request.resume == "tailored" else None)
    issues = _issues(profile, context, summary)
    resume_text = tailored_text(row, profile) if request.resume == "tailored" and row is not None else profile_text(profile)
    message = [summary]
    if context["title"] or context["company"]:
        message += ["", f"Job: {context['title'] or 'Role'}{' at ' + context['company'] if context['company'] else ''}"]
    if context["url"]:
        message += [f"Link: {context['url']}"]
    return {
        "context": {"company": context["company"], "title": context["title"], "url": context["url"],
                    "jobId": context["jobId"], "applicationId": context["applicationId"]},
        "resumes": {"tailored": row is not None, "profile": True},
        "resume": request.resume,
        "summary": summary,
        "issues": issues,
        "ready": not issues and bool(summary.strip()),
        "message": "\n".join(message).strip(),
        "resumeText": resume_text,
    }
