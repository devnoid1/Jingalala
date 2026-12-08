"""
jobify_jobs.py — Job rows -> the Jobify `Job` shape, plus per-user match scoring.

Contract (jobify/docs/INTEGRATION.md, jobify/src/services/jobService.js):
  Job = { id, title, company, location, country, experience, salary, skills[], match,
          workMode: "Remote"|"Hybrid"|"Onsite", type: "Full-time"|"Internship",
          postedDaysAgo, description, responsibilities[] }

Scraped rows are often sparse (no salary / work_mode / experience_level), so every
derived field degrades to an honest placeholder instead of guessing.

Match % (0-100, deterministic, one place): computed from the user's CandidateProfile.
  skills overlap 60 · title vs target roles 20 · years fit 10 · location / remote fit 10
No profile, or one with neither skills nor target roles -> 0 (the frontend has no onboarding yet; see CLAUDE.md §9 Phase 1).
"""

from __future__ import annotations

import html as _html
import json
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from src.jobify.jobs.logos import company_key, logos_for
from src.jobify.jobs.sections import MAX_OVERVIEW, split_sections
from src.jobify.resume.tailoring.skills import vocab_key
from src.models import CandidateProfile, Job, User

INDIA_HINTS = ("india", "bengaluru", "bangalore", "mumbai", "delhi", "hyderabad", "pune", "chennai",
               "noida", "gurgaon", "gurugram", "kolkata", "ahmedabad")
USA_HINTS = ("usa", "u.s.", "united states", "san francisco", "new york", "seattle", "austin", "boston")
COUNTRY_ALIASES = {"us": "USA", "usa": "USA", "united states": "USA", "uk": "UK", "united kingdom": "UK"}

# Rough display/filter conversion to USD; the frontend uses the same ballpark rates.
USD_PER = {"USD": 1.0, "INR": 1 / 83, "GBP": 1.25, "EUR": 1.08, "SGD": 0.74, "CAD": 0.73, "AUD": 0.66}
SYMBOL = {"USD": "$", "INR": "₹", "GBP": "£", "EUR": "€"}

SECTOR_KEYWORDS: dict[str, tuple[str, ...]] = {
    "construction_testing": (
        "construction", "civil", "site engineer", "materials testing", "soil", "geotechnical",
        "concrete", "ndt", "surveyor", "structural", "mep", "estimation", "billing engineer",
        "sgs", "bureau veritas", "tuv", "tüv", "saint-gobain", "schneider", "ultratech", "pidilite",
        "asian paints", "hilti", "larson", "l&t",
    ),
    "bfsi_audit": (
        "finance", "banking", "audit", "accountant", "ca", "cpa", "cfa", "tax", "gst", "tds",
        "treasury", "credit", "underwriter", "wealth", "f&a", "fp&a", "hdfc", "icici", "sbi",
        "axis", "kotak", "deloitte", "pwc", "ey", "kpmg", "bajaj", "muthoot",
    ),
    "manufacturing_heavy": (
        "manufacturing", "production", "plant", "maintenance", "quality", "qa/qc", "lean",
        "six sigma", "kaizen", "5s", "oee", "ehs", "safety", "process engineer", "industrial",
        "tata steel", "jsw", "maruti", "mahindra", "hyundai", "bharat forge", "bhel", "thermax",
    ),
    "fmcg_quickcommerce": (
        "fmcg", "quick commerce", "supply chain", "logistics", "dark store", "warehouse", "wms",
        "fleet", "dispatch", "inventory", "fulfilment", "brand manager", "trade marketing",
        "area sales", "category manager", "blinkit", "zepto", "instamart", "swiggy", "zomato",
        "hul", "itc", "nestle", "dabur", "marico", "britannia",
    ),
    "ai_governance": (
        "ai governance", "responsible ai", "ai policy", "ai ethics", "ai risk", "model risk",
        "dpdp", "gdpr", "compliance", "ai audit", "ai adoption",
    ),
}

_BULLET = re.compile(r"^\s*(?:[-*•▪◦]|\d+[.)])\s+(.{8,240})$")


def _json_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        val = json.loads(raw)
        if isinstance(val, list):
            return [str(v).strip() for v in val if str(v).strip()]
    except (ValueError, TypeError):
        pass
    return [p.strip() for p in re.split(r"[,;|]", raw) if p.strip()]


def job_skills(job: Job) -> list[str]:
    return list(dict.fromkeys(s.lower() for s in _json_list(job.tags)))


def job_skill_keys(job: Job) -> list[str]:
    """Skills derived from the posting once, at ingest (job_facets.py). Empty when none were found or not computed yet."""
    return _json_list(job.skill_keys)


def job_country(job: Job) -> str:
    loc = (job.location or "").strip()
    low = loc.lower()
    if any(h in low for h in INDIA_HINTS):
        return "India"
    if any(h in low for h in USA_HINTS):
        return "USA"
    last = loc.split(",")[-1].strip() if loc else ""
    if not last or last.lower() in ("remote", "anywhere", "worldwide"):
        return "Remote"
    return COUNTRY_ALIASES.get(last.lower(), last)


def job_work_mode(job: Job) -> str:
    mode = (job.work_mode or "").lower()
    if "hybrid" in mode:
        return "Hybrid"
    if job.has_remote or "remote" in mode or "remote" in (job.location or "").lower():
        return "Remote"
    return "Onsite"


def job_type(job: Job) -> str:
    return "Internship" if "intern" in (job.title or "").lower() else "Full-time"


def job_min_years(job: Job) -> int | None:
    """Lower bound of required years, or None when unknown."""
    text = f"{job.experience_level or ''} {job.title or ''}".lower()
    m = re.search(r"(\d+)\s*(?:\+|–|-|to)?\s*\d*\s*(?:years|yrs|yoe)", text)
    if m:
        return int(m.group(1))
    if "intern" in text:
        return 0
    if any(k in text for k in ("junior", "entry", "associate")):
        return 0
    if "senior" in text or "sr." in text:
        return 5
    if any(k in text for k in ("staff", "principal", "lead")):
        return 8
    return None


def job_experience(job: Job) -> str:
    if job_type(job) == "Internship":
        return "Internship"
    if job.experience_level:
        return job.experience_level
    years = job_min_years(job)
    return f"{years}+ years" if years else "Not specified"


def job_salary_usd(job: Job) -> float:
    """Best-known annual salary in USD (max of the range), 0 when unknown."""
    amount = job.salary_max or job.salary_min
    if not amount:
        return 0.0
    return float(amount) * USD_PER.get((job.salary_currency or "USD").upper(), 1.0)


def _fmt_money(amount: float, currency: str) -> str:
    sym = SYMBOL.get(currency, f"{currency} ")
    if currency == "INR":
        return f"{sym}{amount / 100000:.1f}L".replace(".0L", "L")
    return f"{sym}{amount / 1000:.0f}K"


def job_salary(job: Job) -> str:
    cur = (job.salary_currency or "USD").upper()
    lo, hi = job.salary_min, job.salary_max
    if lo and hi and lo != hi:
        return f"{_fmt_money(lo, cur)}–{_fmt_money(hi, cur)}"
    if lo or hi:
        return _fmt_money(lo or hi, cur)
    return "Not disclosed"


def job_posted_days_ago(job: Job, now: datetime | None = None) -> int:
    ref = job.posted_date or job.fetched_at
    if not ref:
        return 0
    now = now or datetime.utcnow()
    return max(0, (now - ref.replace(tzinfo=None)).days)


_BLOCK_CLOSE = re.compile(r"</(?:p|div|h[1-6]|ul|ol|tr)\s*>|<br\s*/?>", re.I)
_LI_OPEN = re.compile(r"<li[^>]*>", re.I)
_TAG = re.compile(r"<[^>]{1,200}>")


def clean_description(raw: str | None) -> str:
    """Plain text for a provider description. Many feeds ship HTML, often escaped once or twice
    (`&lt;p&gt;`): decode entities until stable, turn list items into "- " lines and block ends into
    newlines, then drop the tags. Plain-text descriptions pass through unchanged."""
    text = raw or ""
    for _ in range(3):
        decoded = _html.unescape(text)
        if decoded == text:
            break
        text = decoded
    if "<" in text:
        text = _LI_OPEN.sub("\n- ", text)
        text = _BLOCK_CLOSE.sub("\n", text)
        text = _TAG.sub("", text)
        text = _html.unescape(text)
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    text = re.sub(r" ?\n ?", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def job_responsibilities(job: Job, limit: int = 6) -> list[str]:
    out = []
    for line in clean_description(job.description).splitlines():
        m = _BULLET.match(line)
        if m:
            out.append(m.group(1).strip())
            if len(out) >= limit:
                break
    return out


# --- match -------------------------------------------------------------------

def profile_for(db, user: User) -> CandidateProfile | None:
    """Same linkage convention as auth_router (clerk id, or user_<id>)."""
    keys = [k for k in (user.clerk_user_id, f"user_{user.id}") if k]
    return db.query(CandidateProfile).filter(CandidateProfile.user_identifier.in_(keys)).first()


@dataclass(frozen=True, slots=True)
class MatchProfile:
    """A CandidateProfile parsed once per request.

    The profile columns are JSON text; parsing them for every job row made list scoring
    O(rows x profile size). Build this once with `MatchProfile.of(profile)` and reuse it.
    """

    skills: frozenset[str]
    roles: tuple[str, ...]
    role_words: tuple[str, ...]
    targets: tuple[str, ...]
    years: float | None
    canon: frozenset[str] | None = None     # skills by vocabulary name ("postgres" -> "postgresql"), for derived job skills

    def fingerprint(self) -> tuple:
        return (sorted(self.skills), self.roles, self.targets, self.years)

    @classmethod
    def of(cls, profile: CandidateProfile | MatchProfile | None) -> MatchProfile | None:
        if profile is None or isinstance(profile, MatchProfile):
            return profile
        roles = tuple(r.lower() for r in _json_list(profile.target_roles))
        if not roles and not _json_list(profile.skills):
            return None   # nothing to match on: the neutral years/location terms alone gave every job 25%
        return cls(
            skills=frozenset(s.lower() for s in _json_list(profile.skills)),
            roles=roles,
            role_words=tuple(w for r in roles for w in r.split() if len(w) > 3),
            targets=tuple(t.lower() for t in _json_list(profile.target_locations)),
            years=profile.years_of_experience,
            canon=frozenset(((vocab_key(s) or s).lower()) for s in (x.lower() for x in _json_list(profile.skills))),
        )


WEIGHTS = {"skills": 0.60, "role": 0.20, "experience": 0.10, "location": 0.10}


def _components(job: Job, mp: MatchProfile, want: list[str], need: int | None, mode: str, country: str) -> dict[str, float]:
    """Each match signal as 0..1, from precomputed job facts (see module docstring for the weights)."""
    if want:
        skills = len(mp.skills.intersection(want)) / len(want)
    elif mp.skills:
        # No structured tags: fall back to the skills derived from the posting at ingest. Never the full text:
        # reading every description on every request was the cost of listing jobs.
        have = mp.canon if mp.canon is not None else mp.skills
        skills = min(1.0, len(have.intersection(job_skill_keys(job))) / max(3, min(len(mp.skills), 8)))
    else:
        skills = 0.0

    title = (job.title or "").lower()
    if any(r in title or title in r for r in mp.roles):
        role = 1.0
    elif any(w in title for w in mp.role_words):
        role = 0.5
    else:
        role = 0.0

    if need is None or mp.years is None:
        years = 0.5
    else:
        years = 1.0 if mp.years >= need else max(0.0, 1 - (need - mp.years) / 4)

    if not mp.targets:
        loc = 0.5
    else:
        where = f"{job.location or ''} {country}".lower()
        remote_ok = mode == "Remote" and any("remote" in t for t in mp.targets)
        loc = 1.0 if remote_ok or any(t in where for t in mp.targets) else 0.0
    return {"skills": skills, "role": role, "experience": years, "location": loc}


def _score(job: Job, mp: MatchProfile, want: list[str], need: int | None, mode: str, country: str) -> int:
    c = _components(job, mp, want, need, mode, country)
    return round(100 * sum(WEIGHTS[k] * c[k] for k in WEIGHTS))


def match_label(score: int) -> str:
    return "Strong match" if score >= 80 else "Good match" if score >= 60 else "Partial match" if score >= 40 else "Weak match"


def match_breakdown(job: Job, profile: CandidateProfile | MatchProfile | None) -> dict[str, Any] | None:
    """Why a job scored what it did, from the same components as the score (so the two cannot disagree).
    None when the user has no matching profile yet."""
    mp = MatchProfile.of(profile)
    if mp is None:
        return None
    want, need, mode, country = job_skills(job), job_min_years(job), job_work_mode(job), job_country(job)
    c = _components(job, mp, want, need, mode, country)
    score = round(100 * sum(WEIGHTS[k] * c[k] for k in WEIGHTS))
    have = mp.canon if mp.canon is not None else mp.skills
    shared = [s for s in want if s.lower() in mp.skills] or [k for k in job_skill_keys(job) if k in have]
    reasons: list[str] = []
    if shared:
        reasons.append(f"Matches {len(shared)} of your skills")
    if c["role"] == 1.0:
        reasons.append("Title matches a role you target")
    elif c["role"] == 0.5:
        reasons.append("Title is close to a role you target")
    if need is not None and mp.years is not None:
        reasons.append("Your experience meets the stated minimum" if mp.years >= need else f"Asks for {need}+ years; you have {mp.years:g}")
    if mp.targets and c["location"] == 1.0:
        reasons.append("Remote-friendly" if mode == "Remote" else f"In a place you target ({job.location or country})")
    labels = {"skills": "Skills", "role": "Role", "experience": "Experience", "location": "Location"}
    return {
        "score": score,
        "label": match_label(score),
        "reasons": reasons,
        "sharedSkills": shared,
        "signals": [{"key": k, "label": labels[k], "weight": round(WEIGHTS[k] * 100), "value": round(c[k] * 100)} for k in WEIGHTS],
    }


def match_score(job: Job, profile: CandidateProfile | MatchProfile | None) -> int:
    mp = MatchProfile.of(profile)
    if mp is None:
        return 0
    return _score(job, mp, job_skills(job), job_min_years(job), job_work_mode(job), job_country(job))


def facts_overview(card: dict[str, Any]) -> str:
    """One plain sentence from the structured fields, for a posting that came with no description. It only restates
    what we hold (title, company, place, mode, type): nothing about the role or the company is made up."""
    where = f" in {card['location']}" if card.get("location") else ""
    extras = [x for x in (card.get("workMode"), card.get("type")) if x]
    tail = f" ({', '.join(extras)})" if extras else ""
    who = card.get("company") or "The employer"
    return f"{who} is hiring for {card.get('title') or 'this role'}{where}{tail}. The listing came without a description; open the posting for the full details."


def to_ui_job(job: Job, profile: CandidateProfile | MatchProfile | None = None, *, detail: bool = True,
              logos: dict[str, str] | None = None) -> dict[str, Any]:
    """A job as the UI shows it. `detail=False` leaves out the description and responsibilities: the list never shows
    them, they were ~80% of the page's bytes, and the drawer fetches them (GET /jobs/{id}) only when a job is opened."""
    card = {
        "id": str(job.id),
        "title": job.title or "",
        "company": job.company or "",
        "location": job.location or "",
        "country": job_country(job),
        "experience": job_experience(job),
        "salary": job_salary(job),
        "skills": job_skills(job),
        "match": match_score(job, profile),
        "workMode": job_work_mode(job),
        "type": job_type(job),
        "postedDaysAgo": job_posted_days_ago(job),
        "url": job.url or "",
        "logo": (logos or {}).get(company_key(job.company), ""),   # "" = no reliable logo: the UI shows the initial
    }
    if detail:
        text = clean_description(job.description)
        sec = split_sections(text)
        card["description"] = text
        card["overview"] = sec["overview"] or text[:MAX_OVERVIEW] or facts_overview(card)
        card["responsibilities"] = sec["responsibilities"] or job_responsibilities(job)
        card["requirements"] = sec["requirements"]
        card["benefits"] = sec["benefits"]
        card["matchDetail"] = match_breakdown(job, profile)
    return card


# --- list filtering (mirrors jobService.list in the mock) --------------------------

MATCH_ONLY_THRESHOLD = 80  # jobService.js: matchOnly keeps match >= 80

@dataclass(slots=True)
class _Candidate:
    """Cheap per-row facts used to filter and sort. The full UI card (description,
    responsibilities regex, salary text) is only built for rows on the requested page."""

    job: Job
    match: int
    salary_usd: float
    posted_days: int


SORTERS: dict[str, Callable[[_Candidate], Any]] = {
    "match": lambda c: -c.match,
    "recent": lambda c: c.posted_days,
    "salary": lambda c: -c.salary_usd,
    "title": lambda c: (c.job.title or "").lower(),
}


def _candidates(
    rows: Iterable[Job],
    profile: CandidateProfile | MatchProfile | None,
    *,
    work_modes: list[str],
    types: list[str],
    countries: list[str],
    skills: list[str],
    match_only: bool,
    min_salary_usd: float,
    max_years: int | None,
    sort: str,
    sector: str = "",
) -> list[_Candidate]:
    """Filter + sort rows on derived facts, cheapest checks first. One pass, O(rows)."""
    mp = MatchProfile.of(profile)
    want_skills = [s.lower() for s in skills]
    now = datetime.utcnow()
    out: list[_Candidate] = []
    sec_tokens = SECTOR_KEYWORDS.get(sector, ()) if sector else ()
    for job in rows:
        if sec_tokens:
            haystack = f"{job.title or ''} {job.company or ''} {job.tags or ''} {job.location or ''}".lower()
            if not any(t in haystack for t in sec_tokens):
                continue
        mode = job_work_mode(job)
        if work_modes and mode not in work_modes:
            continue
        if types and job_type(job) not in types:
            continue
        country = job_country(job)
        if countries and country not in countries:
            continue
        tags = job_skills(job)
        if want_skills and not all(s in tags for s in want_skills):
            continue
        salary_usd = job_salary_usd(job)
        if min_salary_usd and salary_usd < min_salary_usd:
            continue
        need = job_min_years(job)
        if max_years is not None and need is not None and need > max_years:
            continue
        match = _score(job, mp, tags, need, mode, country) if mp else 0
        if match_only and match < MATCH_ONLY_THRESHOLD:
            continue
        out.append(_Candidate(job, match, salary_usd, job_posted_days_ago(job, now)))
    out.sort(key=SORTERS.get(sort, SORTERS["match"]))  # stable: ties keep newest-first order
    return out


def filter_and_sort(rows: Iterable[Job], profile: CandidateProfile | MatchProfile | None, **filters: Any) -> list[dict[str, Any]]:
    """Every matching job as a UI card (kept for callers that need the full list)."""
    mp = MatchProfile.of(profile)
    return [to_ui_job(c.job, mp) for c in _candidates(rows, mp, **filters)]


def light_columns():
    """Only what filtering and scoring read. The description (the bulk of a row) is never loaded for a ranking scan."""
    from sqlalchemy.orm import load_only

    return load_only(Job.title, Job.company, Job.location, Job.tags, Job.skill_keys, Job.work_mode, Job.has_remote, Job.salary_min,
                     Job.salary_max, Job.salary_currency, Job.experience_level, Job.posted_date, Job.fetched_at)


def rank(rows: Iterable[Job], profile: CandidateProfile | MatchProfile | None, **filters: Any) -> list[tuple[int, int]]:
    """(job id, match %) for every row that passes the filters, best first. Cheap to cache; builds no cards."""
    return [(c.job.id, c.match) for c in _candidates(rows, MatchProfile.of(profile), **filters)]


def page_of(db: Any, ranked: list[tuple[int, int]], profile: CandidateProfile | MatchProfile | None, *, page: int, page_size: int) -> dict[str, Any]:
    """One page of a ranking: a single `WHERE id IN (...)` for the rows shown, in ranked order, without descriptions."""
    from sqlalchemy.orm import defer

    start = (page - 1) * page_size
    ids = [i for i, _ in ranked[start:start + page_size]]
    found = ({j.id: j for j in db.query(Job).filter(Job.id.in_(ids)).options(defer(Job.provider_payload), defer(Job.provider_sources), defer(Job.description))}
             if ids else {})
    mp = MatchProfile.of(profile)
    logos = logos_for(db, [j.company for j in found.values()])
    items = [to_ui_job(found[i], mp, detail=False, logos=logos) for i in ids if i in found]
    return {"items": items, "total": len(ranked), "page": page, "pageSize": page_size}


def list_page(
    rows: Iterable[Job],
    profile: CandidateProfile | MatchProfile | None,
    *,
    page: int,
    page_size: int,
    **filters: Any,
) -> dict[str, Any]:
    """Paginated `{items,total,page,pageSize}`; builds UI cards only for the page slice."""
    mp = MatchProfile.of(profile)
    matched = _candidates(rows, mp, **filters)
    start = (page - 1) * page_size
    items = [to_ui_job(c.job, mp) for c in matched[start:start + page_size]]
    return {"items": items, "total": len(matched), "page": page, "pageSize": page_size}
