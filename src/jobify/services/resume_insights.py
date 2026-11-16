"""Resume insights: what one resume shows, measured, and the line that shows it. Deterministic, instant, free.

  numbers    years of paid experience (from the resume's own dates), roles, lines, how many lines carry a number
  scores     Impact (lines with a result or scale), Clarity (action openings, skimmable length), Evidence (skills a line
             actually shows, not just listed), Completeness (name, contact, headline, summary, dates, bullets, education)
  skills     every skill ranked by how well the resume backs it: proven (2+ lines, or a line plus a linked role),
             shown (one line), linked (a role says it used it), listed (only in the Skills list)
  strengths  leading people, working at scale, measurable results, building and shipping, working across teams, and
             the domains the resume names; each with the quote that backs it
  standouts  the strongest quantified lines, ranked by the size and kind of result
  gaps       what would make the resume stronger, each specific to this resume

Every statement is built from the profile's own lines; nothing is generated, so nothing can be invented.
"""

from __future__ import annotations

import math
import re
from datetime import UTC, date, datetime

from src.jobify.services.tailoring import ats
from src.jobify.services.tailoring.grounding import figures
from src.jobify.services.tailoring.profile import Profile, claims_text, paid_years
from src.jobify.services.tailoring.skills import mentions

_LEAD = re.compile(r"\b(led|lead|leading|managed|managing|mentored|mentoring|coached|coaching|supervised|headed|hired|"
                   r"onboarded|trained)\b", re.I)
_TEAM = re.compile(r"\bteams? of (?:up to )?(\d+)|\b(\d+)\s+(?:junior |senior )?(?:engineers|developers|people|reports|"
                   r"designers|analysts|members|interns|colleagues)\b", re.I)
_SCALE = re.compile(r"\d[\d,.]*\s*(?:k|m|million|billion|lakh|crore|gb|tb)?\+?\s+(?:[a-z]+\s+){0,2}(users|customers|merchants|clients|"
                    r"transactions|requests|orders|records|rows|events|visitors|downloads|stars|countries|markets|stores|"
                    r"devices|calls|messages|students|patients|subscribers|data)\b", re.I)
_RESULT = re.compile(r"\b(cut|reduced|decreased|lowered|saved|saving|increased|grew|improved|boosted|raised|doubled|"
                     r"tripled|accelerated|sped|drove|generated|won|eliminated|halved)\b", re.I)
_BUILD = re.compile(r"\b(built|designed|architected|launched|shipped|created|developed|founded|rebuilt|implemented|"
                    r"wrote|automated)\b", re.I)
_ACROSS = re.compile(r"\b(cross-functional|stakeholders?|partnered|collaborated|with (?:product|design|sales|marketing))\b", re.I)
_DOMAINS = {"Payments", "E-commerce", "SaaS", "B2B", "Generative AI", "Distributed systems", "Data pipelines",
            "Accessibility", "Security", "Open source", "Customer success", "Go-to-market", "User research"}


def _quote(line: dict) -> dict:
    return {"quote": line["text"], "where": line["label"]}


def _magnitude(text: str) -> float:
    """How big a line's result is, roughly: larger numbers and percentages score higher; calendar years don't count."""
    best = 0.0
    for raw, value, _ in figures(text):
        if raw.isalpha() or (1900 <= value <= 2100 and value == int(value)):
            continue
        best = max(best, (2.0 + value / 25) if "%" in raw else math.log10(value + 1))
    return best + (1.0 if _RESULT.search(text) else 0.0)


def _team_size(text: str) -> int:
    return max((int(a or b) for a, b in _TEAM.findall(text)), default=0)


def _skills(profile: Profile, lines: list[dict]) -> list[dict]:
    out = []
    entries = (*profile.experience, *profile.projects)
    for s in profile.skills:
        shown = [ln for ln in lines if mentions(ln["text"], s.name)]
        linked = any(s.id in e.skill_ids for e in entries)
        strength = "proven" if len(shown) >= 2 or (shown and linked) else "shown" if shown else "linked" if linked else "listed"
        out.append({"name": s.name, "strength": strength, "lines": len(shown),
                    **(_quote(shown[0]) if shown else {"quote": None, "where": None})})
    rank = {"proven": 0, "shown": 1, "linked": 2, "listed": 3}
    return sorted(out, key=lambda x: (rank[x["strength"]], -x["lines"]))


def _strengths(profile: Profile, lines: list[dict]) -> list[dict]:
    out: list[dict] = []
    lead = [ln for ln in lines if _LEAD.search(ln["text"])]
    if lead:
        best = max(lead, key=lambda ln: _team_size(ln["text"]))
        size = _team_size(best["text"])
        out.append({"id": "leadership", "label": "Leads and grows people",
                    "detail": f"{len(lead)} {'line shows' if len(lead) == 1 else 'lines show'} leading, managing or mentoring"
                              + (f", with teams of up to {size}" if size else ""), **_quote(best)})
    scale = [ln for ln in lines if _SCALE.search(ln["text"])]
    if scale:
        best = max(scale, key=lambda ln: _magnitude(ln["text"]))
        out.append({"id": "scale", "label": "Works at real scale",
                    "detail": f"{len(scale)} {'line names' if len(scale) == 1 else 'lines name'} the scale of the work", **_quote(best)})
    results = [ln for ln in lines if _RESULT.search(ln["text"]) and ats.has_number(ln["text"])]
    if results:
        best = max(results, key=lambda ln: _magnitude(ln["text"]))
        out.append({"id": "results", "label": "Delivers measurable results",
                    "detail": f"{len(results)} {'line puts' if len(results) == 1 else 'lines put'} a number on an outcome", **_quote(best)})
    build = [ln for ln in lines if _BUILD.search(ln["text"])]
    if len(build) >= 2:
        out.append({"id": "builder", "label": "Builds and ships",
                    "detail": f"{len(build)} lines describe building, designing or launching something", **_quote(build[0])})
    across = [ln for ln in lines if _ACROSS.search(ln["text"])]
    if across:
        out.append({"id": "collaboration", "label": "Works across teams",
                    "detail": f"{len(across)} {'line shows' if len(across) == 1 else 'lines show'} work with other teams", **_quote(across[0])})
    domains = sorted(ats.practice_hits(claims_text(profile)) & _DOMAINS)
    if domains:
        out.append({"id": "domains", "label": "Domain experience", "detail": ", ".join(domains), "quote": None, "where": None})
    return out


def _gaps(profile: Profile, lines: list[dict], skills: list[dict]) -> list[dict]:
    out: list[dict] = []
    n = len(lines)
    bare = [ln for ln in lines if not ats.has_number(ln["text"])]
    if n and len(bare) / n > 0.4:
        out.append({"id": "numbers", "label": "Add numbers to more lines",
                    "detail": f"{len(bare)} of {n} lines have no number. Add the result or scale you know: users, time, money, team size.",
                    **_quote(bare[0])})
    weak = [ln for ln in lines if "weak_start" in ln["issues"]]
    if weak:
        out.append({"id": "openings", "label": "Open lines with what you did",
                    "detail": f"{len(weak)} {'line starts' if len(weak) == 1 else 'lines start'} with a duty or a weak verb.", **_quote(weak[0])})
    long_ = [ln for ln in lines if "long" in ln["issues"]]
    if long_:
        out.append({"id": "length", "label": "Shorten long lines",
                    "detail": f"{len(long_)} {'line is' if len(long_) == 1 else 'lines are'} over 32 words; recruiters skim.", **_quote(long_[0])})
    listed = [s["name"] for s in skills if s["strength"] == "listed"]
    if len(listed) >= 3:
        out.append({"id": "evidence", "label": "Show your listed skills in your work",
                    "detail": f"{len(listed)} skills appear only in your Skills list: " + ", ".join(listed[:6])
                              + (". Name them in the lines where you used them." if len(listed) <= 6 else ", and more."),
                    "quote": None, "where": None})
    paid = [e for e in profile.experience if not e.volunteering]
    undated = [e for e in paid if not e.start]
    if undated:
        out.append({"id": "dates", "label": "Add dates to every role",
                    "detail": f"{len(undated)} {'role has' if len(undated) == 1 else 'roles have'} no dates, so years of experience can't be counted.",
                    "quote": None, "where": None})
    empty = [e for e in paid if not e.bullets]
    if empty:
        out.append({"id": "bullets", "label": "Describe every role",
                    "detail": f"{len(empty)} {'role has' if len(empty) == 1 else 'roles have'} no lines about what you did: "
                              + ", ".join(e.company or e.role for e in empty[:3]) + ".", "quote": None, "where": None})
    if not profile.basics.summary.strip():
        out.append({"id": "summary", "label": "Add a short summary",
                    "detail": "Two lines at the top saying what you do and your strongest result help screeners place you fast.",
                    "quote": None, "where": None})
    return out


def insights(profile: Profile, today: date | None = None) -> dict:
    today = today or datetime.now(UTC).date()
    lines = ats.lines_of(profile)
    n = len(lines)
    paid = [e for e in profile.experience if not e.volunteering]
    quantified = [ln for ln in lines if ats.has_number(ln["text"])]
    skills = _skills(profile, lines)
    b = profile.basics
    checks = [bool(b.name), bool(b.email or b.phone), bool(b.headline), bool(b.summary.strip()),
              bool(paid) and all(e.start for e in paid), bool(paid) and all(e.bullets for e in paid), bool(profile.education)]
    shown = sum(1 for s in skills if s["strength"] in ("proven", "shown"))
    scores = {
        "impact": round(min(100, 100 * len(quantified) / n / 0.6)) if n else 0,
        "clarity": round((min(100, 100 * sum("weak_start" not in ln["issues"] for ln in lines) / n / 0.8)
                          + 100 * sum(6 <= len(ln["text"].split()) <= 32 for ln in lines) / n) / 2) if n else 0,
        "evidence": round(100 * shown / len(skills)) if skills else 0,
        "completeness": round(100 * sum(checks) / len(checks)),
    }
    overall = round(scores["impact"] * 0.35 + scores["clarity"] * 0.25 + scores["evidence"] * 0.2 + scores["completeness"] * 0.2)
    standouts = sorted(quantified, key=lambda ln: _magnitude(ln["text"]), reverse=True)[:3]
    current = next((e for e in paid if e.current), None)
    return {
        "numbers": {"years": paid_years(profile, today), "roles": len(paid), "projects": len(profile.projects),
                    "lines": n, "quantified": len(quantified), "skills": len(profile.skills), "skillsShown": shown,
                    "current": {"role": current.role, "company": current.company} if current else None},
        "overall": overall,
        "scores": [{"id": "impact", "label": "Impact", "value": scores["impact"], "hint": "Lines with a result or scale"},
                   {"id": "clarity", "label": "Clarity", "value": scores["clarity"], "hint": "Action openings, skimmable length"},
                   {"id": "evidence", "label": "Evidence", "value": scores["evidence"], "hint": "Skills your work actually shows"},
                   {"id": "completeness", "label": "Completeness", "value": scores["completeness"], "hint": "Contact, summary, dates, education"}],
        "skills": skills[:40],
        "strengths": _strengths(profile, lines),
        "standouts": [_quote(ln) for ln in standouts],
        "gaps": _gaps(profile, lines, skills),
    }
