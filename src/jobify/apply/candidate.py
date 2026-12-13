"""Build the form filler's ``Candidate`` from what the user saved, and their resume as a PDF file.

Every value comes from the user's own records (CLAUDE.md section 1: nothing invented):

- the Apply profile (``ApplyProfile.data``: phone, address, work authorisation, sponsorship, notice,
  salary, relocation, start date), which wins where it overlaps;
- the Resume profile (``ResumeProfile.data``: name, contact lines, current role, links);
- the account email, unless it is a sign-in placeholder (never shown, mailed or typed into a form);
- answers the user approved in the answer bank.

The resume PDF is made with reportlab in a temp file the caller deletes. When the candidate made a resume for
this job (``TailoredResume``, the Resume page's "Resume for this job"), that version is the one sent, unless they
chose the original on the draft: ``tailored`` lays its units (headline, summary, the lines kept per role and project,
skills, education notes) over the Resume profile. Those units were written and grounding-checked against the same
profile, so nothing here adds a claim. The original upload is never kept (resume intake stores only the structured
profile).
"""

from __future__ import annotations

import copy
import json
import re
import tempfile
from datetime import date
from pathlib import Path

from sqlalchemy.orm import Session

from src.api.contract import scoped
from src.core.auth.supabase_auth import is_placeholder_email
from src.core.models import ResumeProfile, TailoredResume, User
from src.core.models.apply import ApplyAnswer, ApplyProfile

from .forms.mapping import Candidate
from .forms.options import highest_degree


def _loads(raw: str | None) -> dict:
    try:
        data = json.loads(raw or "{}")
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def resume_data(db: Session, user: User) -> dict:
    row = db.query(ResumeProfile).filter(ResumeProfile.user_id == user.id).one_or_none()
    return _loads(row.data if row else None)


def tailored_units(db: Session, user_id: int, job_id: int | None) -> list[dict]:
    """The units of the resume this user made for this job ([] when there is none or it is empty)."""
    if not job_id:
        return []
    row = (db.query(TailoredResume.units)
           .filter(TailoredResume.user_id == user_id, TailoredResume.job_id == job_id).scalar())
    try:
        units = json.loads(row or "[]")
    except (TypeError, ValueError):
        return []
    units = [u for u in units if isinstance(u, dict) and isinstance(u.get("id"), str)]
    return units if any(str(u.get("text") or "").strip() for u in units) else []


def _lines(text) -> list[str]:
    return [x.strip() for x in str(text or "").split("\n") if x.strip()]


def apply_units(resume: dict, units: list[dict]) -> dict:
    """The Resume profile as the tailored version shows it (ResumeDocument.jsx renders the same way)."""
    out = copy.deepcopy(resume)
    by = {u["id"]: str(u.get("text") or "").strip() for u in units}
    basics = out.setdefault("basics", {})
    if "headline" in by:
        basics["headline"] = by["headline"]
    if "summary" in by:
        basics["summary"] = by["summary"]
    for key, prefix in (("experience", "experience:"), ("projects", "project:")):
        if not any(k.startswith(prefix) for k in by):
            continue                                   # the version didn't touch this section: keep it as saved
        out[key] = [{**e, "bullets": _lines(by[f"{prefix}{e.get('id')}"])}
                    for e in out.get(key) or [] if isinstance(e, dict) and by.get(f"{prefix}{e.get('id')}")]
    for e in out.get("education") or []:
        if isinstance(e, dict) and f"education:{e.get('id')}" in by:
            e["notes"] = by[f"education:{e.get('id')}"]
    if by.get("skills"):
        out["skills"] = [{"id": f"t{i}", "name": n.strip()} for i, n in enumerate(by["skills"].split("·")) if n.strip()]
    return out


def resume_for(db: Session, user: User, job_id: int | None, choice: str | None) -> tuple[dict, str]:
    """(resume data, "tailored" | "profile") for a draft."""
    base = resume_data(db, user)
    units = tailored_units(db, user.id, job_id) if choice != "profile" else []
    return (apply_units(base, units), "tailored") if units else (base, "profile")


def _link(value: str, host: str) -> str:
    return value if host in (value or "").lower() else ""


def build(db: Session, user: User, resume_path: str = "") -> Candidate:
    apply = _loads(scoped(db.query(ApplyProfile.data), ApplyProfile, user).scalar())
    resume = resume_data(db, user)
    basics = resume.get("basics") or {}
    current = next((e for e in resume.get("experience") or [] if isinstance(e, dict) and e.get("current")), {})
    first, _, last = str(basics.get("name") or "").strip().partition(" ")
    website = str(basics.get("website") or "")
    email = str(apply.get("application_email") or basics.get("email") or user.email or "")
    if is_placeholder_email(email):
        email = ""
    start = apply.get("start_date")
    answers = {
        a.question_text: a.answer_text
        for a in scoped(db.query(ApplyAnswer), ApplyAnswer, user).filter(ApplyAnswer.approved.is_(True))
    }
    city = apply.get("city") or basics.get("city") or ""
    country = apply.get("country") or basics.get("country") or ""
    return Candidate(
        details={**apply, "city": city},
        first_name=first, last_name=last.strip(), email=email,
        phone=str(apply.get("phone") or basics.get("phone") or ""),
        location=", ".join(p for p in (city, country) if p),
        country=country,
        linkedin=apply.get("linkedin") or _link(str(basics.get("linkedin") or ""), "linkedin."),
        github=apply.get("github") or _link(website, "github.com"),
        website=apply.get("website") or ("" if _link(website, "github.com") else website),
        current_company=str(apply.get("current_company") or current.get("company") or ""),
        current_title=str(apply.get("current_title") or current.get("role") or ""),
        work_auth=str(apply.get("work_auth") or ""),
        sponsorship=apply.get("sponsorship"), relocate=apply.get("relocate"),
        notice_days=apply.get("notice_days"), salary=str(apply.get("salary") or ""),
        start_date=date.fromisoformat(start) if start else None,
        degree=apply.get("degree") or highest_degree([str(e.get("degree") or "") for e in resume.get("education") or [] if isinstance(e, dict)]),
        resume_path=resume_path, answers=answers,
    )


def _safe(text) -> str:
    """Plain text for reportlab's mini-markup (it reads <b>, & and friends)."""
    return (str(text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def _story(resume: dict, styles) -> list:
    from reportlab.platypus import Paragraph, Spacer

    basics = resume.get("basics") or {}
    h, body, small = styles["Heading1"], styles["BodyText"], styles["Heading3"]
    out = [Paragraph(_safe(basics.get("name")), h)]
    if str(basics.get("headline") or "").strip():
        out.append(Paragraph(_safe(basics["headline"]), small))
    contact = " | ".join(_safe(basics.get(k)) for k in ("email", "phone", "city", "linkedin", "website") if basics.get(k))
    if contact:
        out.append(Paragraph(contact, body))
    if basics.get("summary"):
        out += [Spacer(1, 6), Paragraph(_safe(basics["summary"]), body)]

    def section(title: str, items: list[tuple[str, str, list[str]]]) -> None:
        if not items:
            return
        out.extend([Spacer(1, 8), Paragraph(title, styles["Heading2"])])
        for head, when, bullets in items:
            out.append(Paragraph(f"<b>{_safe(head)}</b>" + (f"  {_safe(when)}" if when else ""), small))
            out.extend(Paragraph(f"• {_safe(b)}", body) for b in bullets if str(b).strip())

    def dates(e: dict) -> str:
        end = "Present" if e.get("current") else e.get("end") or ""
        return " – ".join(p for p in (e.get("start") or "", end) if p)

    section("Experience", [(" — ".join(p for p in (e.get("role"), e.get("company")) if p), dates(e), e.get("bullets") or [])
                           for e in resume.get("experience") or [] if isinstance(e, dict)])
    section("Projects", [(e.get("name") or "", dates(e), e.get("bullets") or [])
                         for e in resume.get("projects") or [] if isinstance(e, dict)])
    section("Education", [(", ".join(p for p in (e.get("degree"), e.get("school")) if p), dates(e),
                           [e["notes"]] if e.get("notes") else [])
                          for e in resume.get("education") or [] if isinstance(e, dict)])
    skills = [s.get("name") for s in resume.get("skills") or [] if isinstance(s, dict) and s.get("name")]
    if skills:
        out.extend([Spacer(1, 8), Paragraph("Skills", styles["Heading2"]), Paragraph(_safe(", ".join(skills)), body)])
    return out


def resume_pdf(resume: dict, folder: str | None = None) -> str:
    """Write the Resume profile as a one-column PDF; return its path ("" when there is nothing to write)."""
    basics = resume.get("basics") or {}
    if not str(basics.get("name") or "").strip() or not (resume.get("experience") or resume.get("projects")):
        return ""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import SimpleDocTemplate

    stem = re.sub(r"[^A-Za-z0-9]+", "_", str(basics["name"])).strip("_") or "Resume"
    path = Path(folder or tempfile.mkdtemp(prefix="jg-apply-")) / f"{stem}_Resume.pdf"
    doc = SimpleDocTemplate(str(path), pagesize=A4, title=f"{basics['name']} resume",
                            leftMargin=48, rightMargin=48, topMargin=40, bottomMargin=40)
    doc.build(_story(resume, getSampleStyleSheet()))
    return str(path)
