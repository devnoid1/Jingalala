"""Paid "who can I contact about this job?" lookup: founder / CTO / engineering manager (+ email).

Sources, in order, each labelled so the UI never overstates what we know:
  1. founders_db   curated founder records (the Founders feature): name, title, LinkedIn, email on file.
  2. company_site  the company's own public leadership page, found and verified (site_leaders.py): only people
                   whose name and leadership title literally appear there; an email only if published with them.
Email: on file / published, else at most two *guessed* patterns (first.last@domain ...) marked unverified. We
never probe mailboxes (SMTP RCPT), never harvest commit emails, never scrape search-engine result pages, and
never invent a person. Nothing is sent from here: the user copies or drafts an email themselves.

Billing: one lookup per (user, job). Credits are charged up front and refunded automatically when the lookup
fails or finds nobody, so a user only pays for results. A repeat request for the same job is free (it returns
the stored result). The work runs on the Celery worker (the API only queues it).
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import datetime, timedelta
from typing import Any, Awaitable, Callable

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.jobify.services import site_leaders
from src.jobify.services.site_leaders import _classify, _squash
from src.models import CompanyFounder, ContactLookup, Job, PortfolioCompany, User
from src.services import task_dispatch
from src.services.credit_service import CREDIT_COSTS, add_credits, deduct_credits

log = logging.getLogger(__name__)

MAX_CONTACTS = 6
MAX_ACTIVE_PER_USER = 3
STALE_AFTER = timedelta(minutes=6)
ACTIVE = ("queued", "running")
_TECH = re.compile(r"engineer|developer|software|sre|devops|data|machine learning|\bml\b|\bai\b|security|qa\b|architect|backend|frontend|full.?stack|mobile|android|ios", re.I)

LeadersFn = Callable[[str, "str | None"], Awaitable[site_leaders.SiteResult]]
MxFn = Callable[[str], Awaitable[bool]]


def cost() -> int:
    return CREDIT_COSTS["contact_lookup"]


# ── helpers ──────────────────────────────────────────────────────────────────

async def domain_has_mx(domain: str) -> bool:
    """True if the domain publishes mail servers (public DNS; no connection to the mail server)."""
    def _lookup() -> bool:
        import dns.resolver

        try:
            return bool(list(dns.resolver.resolve(domain, "MX", lifetime=4)))
        except Exception:  # noqa: BLE001 - NXDOMAIN, no answer, timeout: all mean "don't guess emails here"
            return False

    return await asyncio.to_thread(_lookup)


def _is_tech(title: str) -> bool:
    return bool(_TECH.search(title or ""))


def _order(contacts: list[dict[str, Any]], job_title: str) -> list[dict[str, Any]]:
    """Engineering leaders first for engineering roles, founders/CEO first otherwise; stable and deduplicated."""
    tech = _is_tech(job_title)

    def key(c: dict[str, Any]) -> tuple[int, int, str]:
        rank = int(c.get("_rank", 99))
        founder_group = rank >= 5                       # Co-founder / Founder / CEO ranks (see site_leaders._TITLES)
        return ((0 if (founder_group != tech) else 1) if rank < 99 else 2, rank, c["name"].lower())

    seen: set[str] = set()
    out = []
    for c in sorted(contacts, key=key):
        k = c["name"].lower()
        if k not in seen:
            seen.add(k)
            out.append({kk: vv for kk, vv in c.items() if not kk.startswith("_")})
    return out[:MAX_CONTACTS]


def curated_contacts(db: Session, company: str) -> tuple[str | None, list[dict[str, Any]]]:
    """(domain, contacts) from the founders tables for a company matched by normalised name."""
    key = _squash(company)
    tokens = re.findall(r"[a-z0-9]{3,}", (company or "").lower())
    if not key or not tokens:
        return None, []
    cands = (db.query(PortfolioCompany).filter(func.lower(PortfolioCompany.name).like(f"%{tokens[0]}%")).limit(80).all())
    matched = [c for c in cands if _squash(c.name) == key]
    if not matched:
        return None, []
    domain = next((c.domain or None for c in matched if c.domain), None)
    if not domain:
        site = next((c.website for c in matched if c.website), None)
        domain = site_leaders.urlparse(site if site and "//" in site else f"https://{site}").hostname if site else None
    rows = (db.query(CompanyFounder).filter(CompanyFounder.company_id.in_([c.id for c in matched]))
            .order_by(CompanyFounder.id).all())
    out = []
    for f in rows:
        cls = _classify(f.title or "")
        out.append({
            "name": f.full_name, "title": f.title or "Founder", "source": "founders_db",
            "linkedin": f.linkedin_url or None,
            "email": f.email or None,
            "emailStatus": ("verified" if f.email_verified else "on_file") if f.email else None,
            "_rank": cls[1] if cls else 8,
        })
    return (domain.lower().removeprefix("www.") if domain else None), out


async def _guess_emails(contacts: list[dict[str, Any]], domain: str | None, mx_fn: MxFn) -> None:
    """Fill in at most two pattern guesses for named people with no email, and only on a domain with mail servers."""
    if not domain or not any(not c.get("email") for c in contacts):
        return
    if not await mx_fn(domain):
        return
    from src.email_discovery import generate_name_emails

    for c in contacts:
        if c.get("email"):
            continue
        parts = re.findall(r"[A-Za-z]+", c["name"])
        if len(parts) < 2:
            continue
        guesses = [e for e, _ in generate_name_emails(parts[0], parts[-1], domain)][:2]
        if guesses:
            c["email"], c["emailStatus"] = guesses[0], "guessed"
            if len(guesses) > 1:
                c["emailAlternatives"] = guesses[1:]


async def build_contacts(db: Session, job: Job, *, leaders_fn: LeadersFn | None = None, mx_fn: MxFn | None = None) -> list[dict[str, Any]]:
    leaders_fn = leaders_fn or site_leaders.find_leaders
    mx_fn = mx_fn or domain_has_mx
    company = (job.company or "").strip()
    if not company:
        return []
    domain, contacts = curated_contacts(db, company)
    if len(contacts) < MAX_CONTACTS:
        try:
            site = await asyncio.wait_for(leaders_fn(company, domain), timeout=60)
        except Exception as exc:  # noqa: BLE001 - the site step is best effort; curated results still count
            log.info("site leaders failed for %r: %s", company, exc)
            site = site_leaders.SiteResult()
        domain = domain or site.domain
        for lead in site.leaders:
            contacts.append({
                "name": lead.name, "title": lead.title, "source": "company_site", "sourceUrl": lead.source_url,
                "linkedin": lead.linkedin, "email": lead.email, "emailStatus": "published" if lead.email else None,
                "_rank": lead.rank,
            })
    ordered = _order(contacts, job.title or "")
    await _guess_emails(ordered, domain, mx_fn)
    return ordered


# ── persistence + billing ────────────────────────────────────────────────────

def _out(l: ContactLookup) -> dict[str, Any]:
    out: dict[str, Any] = {"id": l.id, "jobId": l.job_id, "status": l.status, "creditCost": cost(),
                           "creditsCharged": l.credits_charged, "refunded": bool(l.credits_refunded)}
    if l.status == "done":
        out["contacts"] = json.loads(l.result or "[]")
    if l.status == "failed":
        out["error"] = l.error or "The lookup didn't complete."
    return out


def _refund(db: Session, l: ContactLookup, why: str) -> None:
    """Give the credits back once. The flag is set in the same transaction as the credit, so a retry can't double-refund."""
    if l.credits_charged > 0 and not l.credits_refunded:
        l.credits_refunded = True
        add_credits(db, l.user_id, l.credits_charged, action="contact_lookup_refund", reference_id=str(l.id), notes=why[:200])
    db.commit()


def _reap_if_stale(db: Session, l: ContactLookup | None) -> None:
    if l and l.status in ACTIVE and datetime.utcnow() - (l.started_at or l.created_at) > STALE_AFTER:
        l.status, l.error, l.finished_at = "failed", "The lookup timed out. Your credits were refunded.", datetime.utcnow()
        _refund(db, l, "lookup timed out")


def get_state(db: Session, user: User, job_id: int) -> dict[str, Any]:
    l = db.query(ContactLookup).filter_by(user_id=user.id, job_id=job_id).first()
    _reap_if_stale(db, l)
    return _out(l) if l else {"status": "none", "jobId": job_id, "creditCost": cost()}


def start_lookup(db: Session, user: User, job_id: int) -> dict[str, Any]:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    existing = db.query(ContactLookup).filter_by(user_id=user.id, job_id=job_id).first()
    _reap_if_stale(db, existing)
    if existing and existing.status in (*ACTIVE, "done"):
        return _out(existing)                                  # idempotent: already paid for, free to look again
    active = db.query(ContactLookup).filter(ContactLookup.user_id == user.id, ContactLookup.status.in_(ACTIVE)).count()
    if active >= MAX_ACTIVE_PER_USER:
        raise HTTPException(status_code=429, detail="You have lookups still running. Wait for them to finish.")

    row = existing or ContactLookup(user_id=user.id, job_id=job_id)
    row.status, row.result, row.error, row.credits_refunded = "queued", None, None, False
    row.credits_charged, row.started_at, row.finished_at, row.created_at = 0, None, None, datetime.utcnow()
    try:
        if existing is None:
            db.add(row)
        db.flush()
        deduct_credits(db, user.id, cost(), action="contact_lookup", reference_id=str(job_id))   # 402 when short; commits on success
        row.credits_charged = cost()
        db.commit()
    except IntegrityError:                                       # a concurrent request created it first: return that one
        db.rollback()
        again = db.query(ContactLookup).filter_by(user_id=user.id, job_id=job_id).first()
        return _out(again) if again else {"status": "none", "jobId": job_id, "creditCost": cost()}
    except HTTPException:
        db.rollback()
        raise
    if not task_dispatch.send("src.tasks.find_job_contacts", args=[row.id]):
        row.status, row.error, row.finished_at = "failed", "We couldn't start the lookup. Your credits were refunded.", datetime.utcnow()
        _refund(db, row, "could not queue")
        raise HTTPException(status_code=503, detail="Contact lookup is unavailable right now. Your credits were refunded.")
    db.refresh(row)
    return _out(row)


async def run_lookup(db: Session, lookup_id: int, *, leaders_fn: LeadersFn | None = None, mx_fn: MxFn | None = None) -> dict[str, Any]:
    """Worker side. Never raises: any failure ends as 'failed' with the credits refunded."""
    l = db.get(ContactLookup, lookup_id)
    if l is None or l.status == "done":
        return {"status": "missing" if l is None else "done"}
    l.status, l.started_at = "running", datetime.utcnow()
    db.commit()
    try:
        job = db.get(Job, l.job_id)
        contacts = await build_contacts(db, job, leaders_fn=leaders_fn, mx_fn=mx_fn) if job else []
        l.status, l.result, l.finished_at = "done", json.dumps(contacts), datetime.utcnow()
        if not contacts:
            _refund(db, l, "no contacts found")
        else:
            db.commit()
        return {"status": "done", "contacts": len(contacts), "refunded": bool(l.credits_refunded)}
    except Exception as exc:  # noqa: BLE001
        log.error("contact lookup %s failed: %s", lookup_id, exc, exc_info=True)
        db.rollback()
        l = db.get(ContactLookup, lookup_id)
        l.status, l.error, l.finished_at = "failed", "The lookup didn't complete. Your credits were refunded.", datetime.utcnow()
        _refund(db, l, f"failed: {type(exc).__name__}")
        return {"status": "failed", "refunded": True}
