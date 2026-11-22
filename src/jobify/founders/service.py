"""
jobify_founders.py — VC portfolio companies -> the Jobify Founders shape, plus credit unlocks.

Contract (jobify/docs/INTEGRATION.md, jobify/src/services/founderService.js):
  Company = { id, name, website, location, country, industry, description, hiring,
              founders[{ id, name, initials, role, linkedin, x, email? }] }

Rules:
  - Founder emails are returned ONLY for companies the current user has unlocked.
  - Unlocking costs CREDIT_COSTS["founder_unlock"], is charged once per user+company,
    and is atomic (credit_service.deduct_credits uses SELECT ... FOR UPDATE).
  - Country comes from the stored location (startups.gallery), else the domain's ccTLD or the
    VC firm's country focus, else "Unknown" (never guessed).
  - Scraped founder emails are pattern guesses: they're returned with emailVerified=false so the
    UI can label them; companies with no founders on file can't be unlocked (nothing to sell), so the
    list, search and facets leave them out entirely (see `catalog`).
"""

from __future__ import annotations

import json
import re
import threading
import time
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.models import (
    CompanyFounder,
    FounderUnlock,
    Job,
    PortfolioCompany,
    SavedFounderCompany,
    User,
    VCFirm,
)
from src.services.credit_service import CREDIT_COSTS, add_credits, deduct_credits

UNLOCK_ACTION = "founder_unlock"
MAX_SCAN = 5000  # companies filtered in Python (country/hiring are derived, not columns)

_COUNTRY_ALIASES = {"united states": "USA", "us": "USA", "usa": "USA", "united kingdom": "UK", "uk": "UK",
                    "england": "UK", "united arab emirates": "UAE"}
_CCTLD = {"in": "India", "uk": "UK", "de": "Germany", "fr": "France", "sg": "Singapore", "ca": "Canada",
          "au": "Australia", "ng": "Nigeria", "ke": "Kenya", "br": "Brazil", "jp": "Japan", "nl": "Netherlands",
          "ie": "Ireland", "es": "Spain", "se": "Sweden", "il": "Israel", "id": "Indonesia", "ae": "UAE", "us": "USA"}


def unlock_cost() -> int:
    return int(CREDIT_COSTS.get(UNLOCK_ACTION, 5))


def _tags(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        val = json.loads(raw)
        if isinstance(val, list):
            return [str(t).strip() for t in val if str(t).strip()]
    except (ValueError, TypeError):
        pass
    return [t.strip() for t in re.split(r"[,;|]", raw) if t.strip()]


_NOT_A_COUNTRY = {"", "remote", "global", "worldwide", "international", "anywhere"}


# Accepted filter values. Scraped locations contain prose ("New Zealand and growing fast!"),
# so anything not in this list is searched for a known name, else dropped.
_KNOWN_PLACES = [
    "USA", "UK", "UAE", "India", "China", "Japan", "Singapore", "Indonesia", "Vietnam", "Thailand", "Malaysia",
    "Philippines", "South Korea", "Taiwan", "Hong Kong", "Australia", "New Zealand", "Canada", "Mexico", "Brazil",
    "Argentina", "Chile", "Colombia", "Peru", "Germany", "France", "Spain", "Italy", "Portugal", "Netherlands",
    "Belgium", "Switzerland", "Austria", "Ireland", "Sweden", "Norway", "Denmark", "Finland", "Poland", "Estonia",
    "Lithuania", "Latvia", "Czech Republic", "Hungary", "Romania", "Greece", "Turkey", "Israel", "Saudi Arabia",
    "Qatar", "Egypt", "Nigeria", "Kenya", "South Africa", "Ghana", "Rwanda", "Pakistan", "Bangladesh", "Sri Lanka",
    "Nepal", "Armenia", "Ukraine", "Luxembourg", "Iceland",
    # regions used by VC firms
    "Europe", "Africa", "LatAm", "Southeast Asia", "Middle East",
]
_KNOWN_LOWER = {p.lower(): p for p in _KNOWN_PLACES}
_ALL_NAMES = sorted(list(_KNOWN_LOWER) + list(_COUNTRY_ALIASES), key=len, reverse=True)


def normalize_country(value: str | None) -> str | None:
    """'San Francisco, United States' -> 'USA'; 'X, Y · Oct 15, 2026' -> 'Y'; 'Singapore / Asia' -> 'Singapore'."""
    text = (value or "").split("·")[0].strip()
    if not text:
        return None
    v = text.split(",")[-1].split("/")[0].strip().rstrip(".!")
    if v.lower() in _NOT_A_COUNTRY:
        return None
    if v.lower() in _COUNTRY_ALIASES:
        return _COUNTRY_ALIASES[v.lower()]
    if v.lower() in _KNOWN_LOWER:
        return _KNOWN_LOWER[v.lower()]
    # Free text: take the last known place mentioned anywhere in the location.
    low = f" {text.lower()} "
    best = None
    for name in _ALL_NAMES:
        idx = low.rfind(f" {name}")
        boundary = low[idx + len(name) + 1:idx + len(name) + 2] in (" ", ",", ".", "!", "/", ")")
        if idx >= 0 and boundary and (best is None or idx > best[0]):
            best = (idx, name)
    if best is None:
        return None
    return _COUNTRY_ALIASES.get(best[1]) or _KNOWN_LOWER[best[1]]


def country_of(company: PortfolioCompany, firm: VCFirm | None) -> str:
    from_location = normalize_country(company.location)
    if from_location:
        return from_location
    host = (company.domain or re.sub(r"^https?://", "", company.website or "")).split("/")[0].lower()
    tld = host.rsplit(".", 1)[-1] if "." in host else ""
    if tld in _CCTLD:
        return _CCTLD[tld]
    return normalize_country(firm.country_focus if firm else None) or "Unknown"


def _initials(name: str) -> str:
    parts = [p for p in re.split(r"\s+", name or "") if p]
    return ("".join(p[0] for p in parts[:2]) or "?").upper()


def founder_ui(f: CompanyFounder, unlocked: bool) -> dict[str, Any]:
    out = {
        "id": str(f.id),
        "name": f.full_name or "",
        "initials": _initials(f.full_name or ""),
        "role": f.title or "Founder",
        "linkedin": f.linkedin_url or None,
        "x": f"https://x.com/{f.twitter_handle.lstrip('@')}" if f.twitter_handle else None,
    }
    if unlocked:
        out["email"] = f.email or None
        out["emailVerified"] = bool(f.email_verified)
    return out


def company_ui(company: PortfolioCompany, founders: list[CompanyFounder], firm: VCFirm | None,
               hiring: bool, unlocked: bool) -> dict[str, Any]:
    country = country_of(company, firm)
    website = company.website or (f"https://{company.domain}" if company.domain else "")
    tags = _tags(company.industry_tags)
    return {
        "id": str(company.id),
        "name": company.name,
        "website": website,
        "logo": company.logo_url or None,
        "location": (company.location or "").split("·")[0].strip() or (country if country != "Unknown" else ""),
        "country": country,
        "industry": tags[0] if tags else "Other",
        "description": company.description or "",
        "hiring": hiring or bool(company.jobs_count),
        "founders": [founder_ui(f, unlocked) for f in founders],
    }


def hiring_names(db: Session, names: Iterable[str]) -> set[str]:
    """Lower-cased company names with at least one open (non-expired) job in our catalog."""
    lowered = {n.lower() for n in names if n}
    if not lowered:
        return set()
    rows = (db.query(func.lower(Job.company)).filter(Job.expired_at.is_(None), func.lower(Job.company).in_(lowered))
            .distinct().all())
    return {r[0] for r in rows}


def user_state(db: Session, user: User) -> dict[str, list[str]]:
    saved = [str(r.company_id) for r in db.query(SavedFounderCompany).filter(SavedFounderCompany.user_id == user.id)]
    unlocked = [str(r.company_id) for r in db.query(FounderUnlock).filter(FounderUnlock.user_id == user.id)]
    return {"saved": saved, "unlocked": unlocked}


def load_companies(db: Session, user: User | None, ids: list[int] | None = None,
                   with_founders_only: bool = False) -> list[dict[str, Any]]:
    """Companies in the UI shape. `user=None` builds the PUBLIC view (no founder emails at all); with a user, emails
    are filled in only for the companies that user has unlocked. `with_founders_only` drops companies that have no
    founder on file (filtered in SQL, so they never use up the MAX_SCAN window)."""
    query = db.query(PortfolioCompany)
    if ids is not None:
        query = query.filter(PortfolioCompany.id.in_(ids))
    if with_founders_only:
        query = query.filter(db.query(CompanyFounder.id).filter(CompanyFounder.company_id == PortfolioCompany.id).exists())
    companies = query.order_by(PortfolioCompany.name).limit(MAX_SCAN).all()
    if not companies:
        return []
    cids = [c.id for c in companies]
    founders: dict[int, list[CompanyFounder]] = {}
    for f in db.query(CompanyFounder).filter(CompanyFounder.company_id.in_(cids)).order_by(CompanyFounder.id):
        founders.setdefault(f.company_id, []).append(f)
    firm_ids = {c.vc_firm_id for c in companies if c.vc_firm_id}
    firms = {f.id: f for f in db.query(VCFirm).filter(VCFirm.id.in_(firm_ids))} if firm_ids else {}
    hiring = hiring_names(db, [c.name for c in companies])
    unlocked = set() if user is None else {
        r.company_id for r in db.query(FounderUnlock).filter(FounderUnlock.user_id == user.id, FounderUnlock.company_id.in_(cids))}
    out = [company_ui(c, founders.get(c.id, []), firms.get(c.vc_firm_id), c.name.lower() in hiring, c.id in unlocked)
           for c in companies]
    out.sort(key=lambda c: (not c["founders"], c["name"].lower()))  # companies with founders first
    return out


# ── the shared catalog: built once per instance, filtered per request ────────────────────────────────────
#
# Why: country, industry and "hiring" are DERIVED (normalize_country, tags, a jobs lookup), so filtering needs every
# company built first. Doing that on every request meant each page, search keystroke, filter change and the facets
# call loaded up to MAX_SCAN companies with all founders and ran a hiring query over every name, to return 10
# (~330 ms warm, growing with the data). Now the public view is built once and reused until the catalog changes or
# CATALOG_TTL_S passes; a request only filters a list in memory and loads the visible page's unlocked companies.
#
# Privacy: the cached view is built with user=None, so it never contains a founder email. Emails are added per
# request, from the database, for the companies on the page that THIS user has unlocked (list_page).

CATALOG_TTL_S = 300            # picks up logo/description edits and the jobs-based "hiring" flag within 5 minutes


@dataclass(frozen=True)
class Catalog:
    key: tuple                 # (engine, companies count/max id, founders count/max id): changes when rows are added/removed
    built_at: float
    items: list[dict[str, Any]]
    countries: list[str]
    industries: list[str]


class _Cache:
    """Holds the one cached Catalog for this process (a holder object rather than a module global)."""

    current: Catalog | None = None
    lock = threading.Lock()


_cache = _Cache()


def _catalog_key(db: Session) -> tuple:
    companies = db.query(func.count(PortfolioCompany.id), func.max(PortfolioCompany.id)).one()
    founders = db.query(func.count(CompanyFounder.id), func.max(CompanyFounder.id)).one()
    return (id(db.get_bind()), *companies, *founders)     # the engine too: two databases never share a view


def catalog(db: Session) -> Catalog:
    """The public company list, cached per process. Two cheap COUNT/MAX queries decide whether it is still current."""
    key = _catalog_key(db)

    def fresh(c: Catalog | None) -> bool:
        return c is not None and c.key == key and time.monotonic() - c.built_at < CATALOG_TTL_S

    if fresh(_cache.current):
        return _cache.current
    with _cache.lock:                            # one build at a time; the others wait and reuse it
        if fresh(_cache.current):
            return _cache.current
        # Only companies with founders on file: a card with "Founders not on file yet" can't be unlocked and is just noise.
        items = load_companies(db, None, with_founders_only=True)
        _cache.current = Catalog(key, time.monotonic(), items, sorted({c["country"] for c in items}),
                                 sorted({c["industry"] for c in items}))
        return _cache.current


def reset_catalog() -> None:
    """Drop the cached view (tests, and after an import in the same process)."""
    _cache.current = None


def list_page(db: Session, user: User, q: str, country: str, industry: str, hiring_only: bool,
              page: int, page_size: int) -> dict[str, Any]:
    """One page of the founders list for this user: filtered from the cached public view, then the page's unlocked
    companies are re-read with their founder emails. Cached items are shared, so they are never modified."""
    items = search(catalog(db).items, q, country, industry, hiring_only)
    start = (page - 1) * page_size
    window = items[start:start + page_size]
    ids = [int(c["id"]) for c in window]
    unlocked = {r.company_id for r in db.query(FounderUnlock.company_id)
                .filter(FounderUnlock.user_id == user.id, FounderUnlock.company_id.in_(ids))} if ids else set()
    if unlocked:
        full = {c["id"]: c for c in load_companies(db, user, ids=sorted(unlocked))}
        window = [full.get(c["id"], c) for c in window]
    return {"items": window, "total": len(items), "page": page, "pageSize": page_size}


def facets(db: Session) -> dict[str, Any]:
    cat = catalog(db)
    return {"countries": cat.countries, "industries": cat.industries, "unlockCost": unlock_cost()}


def search(items: list[dict[str, Any]], q: str, country: str, industry: str, hiring_only: bool) -> list[dict[str, Any]]:
    needle = q.strip().lower()
    out = []
    for c in items:
        if country and c["country"] != country:
            continue
        if industry and c["industry"] != industry:
            continue
        if hiring_only and not c["hiring"]:
            continue
        if needle:
            hay = f"{c['name']} {c['industry']} {c['location']} {c['description']} {' '.join(f['name'] for f in c['founders'])}"
            if needle not in hay.lower():
                continue
        out.append(c)
    return out


_LEGAL_SUFFIXES = ("inc", "llc", "ltd", "limited", "pvt ltd", "private limited", "corp", "corporation", "co", "gmbh")


def _core_name(name: str) -> str:
    """Lower-cased name without punctuation and without one trailing legal suffix ("Stripe, Inc." -> "stripe")."""
    base = re.sub(r"\s+", " ", re.sub(r"[.,]", " ", (name or "").lower())).strip()
    for suffix in sorted(_LEGAL_SUFFIXES, key=len, reverse=True):
        if base.endswith(f" {suffix}"):
            return base[: -len(suffix) - 1].strip()
    return base


def _name_variants(name: str) -> set[str]:
    """Spellings of an employer name that mean the same company ("Stripe, Inc." / "Stripe"). Exact matches only:
    a prefix or fuzzy match would pair "Meta" with "Metabase" and show a stranger's founders."""
    core = _core_name(name)
    if not core:
        return set()
    base = re.sub(r"\s+", " ", re.sub(r"[.,]", " ", (name or "").lower())).strip()
    out = {base, core, (name or "").strip().lower()}
    out.update(f"{core} {suffix}" for suffix in _LEGAL_SUFFIXES)
    return {v for v in out if v}


def _squash(text: str | None) -> str:
    """Letters and digits only, lower-cased: "Open AI" / "OpenAI" / "open-ai" are the same employer."""
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


_ATS_SLUG = re.compile(
    r"(?:boards|job-boards)(?:\.eu)?\.greenhouse\.io/(?!embed)([^/?#]+)|jobs\.lever\.co/([^/?#]+)|jobs\.ashbyhq\.com/([^/?#]+)"
    r"|apply\.workable\.com/([^/?#]+)|jobs\.smartrecruiters\.com/([^/?#]+)|//([a-z0-9-]+)\.(?:recruitee|teamtailor)\.com", re.I)


def _board_slug(url: str | None) -> str:
    """The employer's own slug on its job board (greenhouse/lever/ashby/...), from the posting URL; "" if none."""
    m = _ATS_SLUG.search(url or "")
    return _squash(next((g for g in m.groups() if g), "")) if m else ""


def _host_label(website: str | None) -> str:
    host = re.sub(r"^https?://", "", (website or "").lower()).split("/")[0].split(":")[0].removeprefix("www.")
    parts = host.split(".")
    return _squash(parts[-2]) if len(parts) >= 2 else ""


class _Index:
    def __init__(self) -> None:
        self.built_at: float | None = None
        self.by_name: dict[str, list[dict[str, Any]]] = {}
        self.by_host: dict[str, list[dict[str, Any]]] = {}


_index = _Index()


def _founder_index(cat: Catalog) -> _Index:
    """Companies WITH founders, keyed by squashed name and by website's domain label. Rebuilt with the catalog."""
    if _index.built_at != cat.built_at:
        by_name: dict[str, list[dict[str, Any]]] = {}
        by_host: dict[str, list[dict[str, Any]]] = {}
        for c in cat.items:
            if not c["founders"]:
                continue
            by_name.setdefault(_squash(c["name"]), []).append(c)
            by_host.setdefault(_host_label(c["website"]), []).append(c)
        _index.by_name, _index.by_host, _index.built_at = by_name, by_host, cat.built_at
    return _index


def _match_company_ids(db: Session, job: Job) -> list[int]:
    """Ids of dataset companies that ARE the job's employer. Exact comparisons only (never a prefix or fuzzy match:
    that would pair "Meta" with "Metabase" and show a stranger's founders):
      1. the name, ignoring case, punctuation, spacing and a legal suffix;
      2. the employer's own slug on its job board (from the posting URL) equal to a company's name or domain."""
    variants = _name_variants(job.company or "")
    ids = [c.id for c in db.query(PortfolioCompany.id).filter(func.lower(PortfolioCompany.name).in_(variants))] if variants else []
    if ids:
        return ids
    idx = _founder_index(catalog(db))
    core = _squash(_core_name(job.company or ""))
    hits = idx.by_name.get(core) or idx.by_name.get(_squash(job.company)) or []
    if not hits:
        slug = _board_slug(job.url)
        hits = (idx.by_name.get(slug) or idx.by_host.get(slug) or []) if slug else []
    return [int(c["id"]) for c in hits]


def _founder_email_counts(db: Session, company_ids: list[int]) -> dict[int, int]:
    email_count = func.count(func.nullif(func.trim(CompanyFounder.email), ""))
    rows = (db.query(CompanyFounder.company_id, email_count)
            .filter(CompanyFounder.company_id.in_(company_ids))
            .group_by(CompanyFounder.company_id))
    return dict(rows.all())


def for_job(db: Session, user: User, job: Job) -> dict[str, Any]:
    """The founders of a job's employer, from the same dataset as the Founders page, for this user.

    `company` is None when the employer has no founders on file. `hasEmail` indicates whether the matched company
    has an email on file, even before unlock. The addresses themselves require the caller's own company unlock."""
    out: dict[str, Any] = {"company": None, "hasEmail": False, "unlocked": False, "unlockCost": unlock_cost()}
    candidates = _match_company_ids(db, job)
    if not candidates:
        return out
    email_counts = _founder_email_counts(db, candidates)
    if not email_counts:
        return out
    companies = load_companies(db, user, ids=list(email_counts))
    if not companies:
        return out
    best = max(companies, key=lambda c: len(c["founders"]))
    company_id = int(best["id"])
    out["company"] = best
    out["hasEmail"] = email_counts[company_id] > 0
    out["unlocked"] = db.query(FounderUnlock.id).filter(
        FounderUnlock.user_id == user.id, FounderUnlock.company_id == company_id).first() is not None
    return out


def unlock(db: Session, user: User, company_id: int) -> dict[str, Any]:
    """Charge once and record the unlock. Returns {cost, already}. Raises HTTP 402 via credit_service."""
    if db.query(FounderUnlock.id).filter(FounderUnlock.user_id == user.id, FounderUnlock.company_id == company_id).first():
        return {"cost": 0, "already": True}
    email_counts = _founder_email_counts(db, [company_id])
    if company_id not in email_counts:
        raise HTTPException(409, {"code": "NO_FOUNDERS", "message": "No founders on file for this company yet"})
    if not email_counts[company_id]:
        raise HTTPException(409, {"code": "NO_FOUNDER_EMAIL", "message": "No founder email on file for this company"})
    cost = unlock_cost()
    deduct_credits(db, user.id, cost, UNLOCK_ACTION, reference_id=f"company:{company_id}",
                   notes="Unlocked founder contacts")  # commits; 402 if not enough credits
    try:
        db.add(FounderUnlock(user_id=user.id, company_id=company_id, credits_spent=cost))
        db.commit()
    except IntegrityError:
        # A concurrent request unlocked it first: give these credits back.
        db.rollback()
        add_credits(db, user.id, cost, action="founder_unlock_refund", notes="Duplicate unlock refunded")
        return {"cost": 0, "already": True}
    return {"cost": cost, "already": False}
