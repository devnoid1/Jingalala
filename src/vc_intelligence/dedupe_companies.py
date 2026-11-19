"""
Merge duplicate portfolio companies (the same company imported from two sources).

Why: `Importer.company()` used to match only on domain or (firm, slug), so a company that arrived from the VC catalog
("lenskart.in", Premji Invest) and from a registry ("lenskart.com", Indian App Startups) became two rows, and the
Founders page showed it twice, one of them with "Founders not on file yet". The importer now also matches by name
(`company_key`); this module cleans up the rows that were created before that.

Rules (so the merge never joins two different companies):
  - Rows are grouped by `company_key(name)` (letters/digits, one legal suffix dropped). Exact only, never fuzzy.
  - The keeper is the row with the most founders, then one with a logo, then the oldest.
  - Another row is merged into the keeper only if their domains are compatible (they share a domain label, or one has
    no domain). Otherwise it is left alone and reported, because it may be a different company with the same name.
  - Founders are moved (a founder already on the keeper by name only fills the keeper's blanks), unlocks and saved
    hearts are re-pointed (a user who already has one on the keeper keeps that one), blank fields on the keeper are
    filled from the merged row, then the row is deleted. Nothing a user paid for is lost.
Dry run unless apply=True. Run it with `python -m src.cli founders-dedupe [--apply]`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from src.models import CompanyFounder, FounderUnlock, PortfolioCompany, SavedFounderCompany
from src.vc_intelligence.import_founder_data import company_key

_FILL = ("domain", "website", "logo_url", "description", "batch_or_year", "funding_stage", "careers_url", "location",
         "funding_summary", "investors", "jobs_count")
_GENERIC_LABELS = {"www", "co", "com", "org", "net", "gov", "edu", "ac"}
_FOUNDER_FILL = ("title", "email", "linkedin_url", "twitter_handle", "bio")


def _labels(company: PortfolioCompany) -> set[str]:
    host = (company.domain or re.sub(r"^https?://", "", company.website or "")).lower().split("/")[0].split(":")[0]
    parts = [p for p in host.split(".") if p]
    return {re.sub(r"[^a-z0-9]", "", p) for p in parts[:-1]} - _GENERIC_LABELS - {""} if len(parts) >= 2 else set()


def _compatible(a: PortfolioCompany, b: PortfolioCompany) -> bool:
    la, lb = _labels(a), _labels(b)
    return not la or not lb or bool(la & lb)


@dataclass
class Plan:
    keeper: PortfolioCompany
    merge: list[PortfolioCompany] = field(default_factory=list)
    skipped: list[PortfolioCompany] = field(default_factory=list)


def _blank(value: Any) -> bool:
    return value in (None, "", "[]", "{}")


def plan(db: Session) -> list[Plan]:
    """Groups of rows that are the same company, with the keeper and what would be merged or left alone."""
    founder_counts = dict(db.query(CompanyFounder.company_id, func.count(CompanyFounder.id)).group_by(CompanyFounder.company_id))
    groups: dict[str, list[PortfolioCompany]] = {}
    for c in db.query(PortfolioCompany).order_by(PortfolioCompany.id):
        key = company_key(c.name)
        if key:
            groups.setdefault(key, []).append(c)
    out: list[Plan] = []
    for rows in groups.values():
        if len(rows) < 2:
            continue
        rows.sort(key=lambda c: (-founder_counts.get(c.id, 0), 0 if c.logo_url else 1, c.id))
        p = Plan(keeper=rows[0])
        for other in rows[1:]:
            (p.merge if _compatible(p.keeper, other) else p.skipped).append(other)
        out.append(p)
    return out


def _merge_one(db: Session, keeper: PortfolioCompany, other: PortfolioCompany) -> dict[str, int]:
    moved = {"founders_moved": 0, "founders_dropped": 0, "unlocks_moved": 0, "saves_moved": 0}
    have = {f.full_name.strip().lower(): f for f in db.query(CompanyFounder).filter(CompanyFounder.company_id == keeper.id)}
    for f in db.query(CompanyFounder).filter(CompanyFounder.company_id == other.id).order_by(CompanyFounder.id).all():
        same = have.get(f.full_name.strip().lower())
        if same is None:
            f.company_id = keeper.id
            have[f.full_name.strip().lower()] = f
            moved["founders_moved"] += 1
        else:
            for col in _FOUNDER_FILL:
                if _blank(getattr(same, col)) and not _blank(getattr(f, col)):
                    setattr(same, col, getattr(f, col))
                    if col == "email":
                        same.email_confidence, same.email_verified = f.email_confidence, f.email_verified
            db.delete(f)
            moved["founders_dropped"] += 1
    for model, label in ((FounderUnlock, "unlocks_moved"), (SavedFounderCompany, "saves_moved")):
        mine = {r.user_id for r in db.query(model.user_id).filter(model.company_id == keeper.id)}
        for r in db.query(model).filter(model.company_id == other.id).all():
            if r.user_id in mine:
                db.delete(r)
            else:
                r.company_id = keeper.id
                mine.add(r.user_id)
                moved[label] += 1
    for col in _FILL:
        if _blank(getattr(keeper, col)) and not _blank(getattr(other, col)):
            setattr(keeper, col, getattr(other, col))
    if _blank(keeper.industry_tags) and not _blank(other.industry_tags):
        keeper.industry_tags = other.industry_tags
    db.flush()
    db.expire(other)           # its founders/unlocks were moved or deleted above; reload before the cascade delete
    db.delete(other)
    db.flush()
    return moved


def run(db: Session, apply: bool = False) -> dict[str, Any]:
    """{groups, merged, skipped, details[...], <moved counts>}. Nothing is written unless `apply`."""
    plans = plan(db)
    totals = {"founders_moved": 0, "founders_dropped": 0, "unlocks_moved": 0, "saves_moved": 0}
    details = []
    for p in plans:
        details.append({"keep": (p.keeper.id, p.keeper.name, p.keeper.domain),
                        "merge": [(c.id, c.name, c.domain) for c in p.merge],
                        "skip": [(c.id, c.name, c.domain) for c in p.skipped]})
        if apply:
            for other in p.merge:
                for k, v in _merge_one(db, p.keeper, other).items():
                    totals[k] += v
    if apply:
        db.commit()
    return {"groups": len(plans), "merged": sum(len(p.merge) for p in plans),
            "skipped": sum(len(p.skipped) for p in plans), "applied": apply, "details": details, **totals}
