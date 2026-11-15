"""One deduped list of company websites to crawl for jobs, merged from every list we already hold.

Sources: the VC portfolio table (`portfolio_companies`), startups.gallery, Tier 1, Nifty 500,
S&P 500, Shark Tank India/US, Suniel Shetty, accelerators, FinTech Festival sponsors, Indian app
startups, plus an optional CSV you drop in (`data/company_domains_extra.csv`: name,domain[,careers_url]).
Deduped by registrable-looking domain; an entry with a careers_url wins over one without.
Some registry domains are derived from names (Nifty 500, S&P 500), so a few will not resolve:
the crawler records those as failed and moves on.
"""

from __future__ import annotations

import csv
import dataclasses
import importlib
import logging
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

log = logging.getLogger(__name__)

EXTRA_CSV = Path(__file__).resolve().parents[2] / "data" / "company_domains_extra.csv"

# (module in src.company_sources.registries, attribute: a list or a zero-arg getter)
REGISTRIES = (
    ("tier1_companies", "TIER1_REGISTRY"),
    ("nifty500_registry", "get_all_nifty500_companies"),
    ("sp500_registry", "get_all_sp500_companies"),
    ("shark_tank_india_startups", "get_all_shark_tank_startups"),
    ("shark_tank_us_startups", "get_all_shark_tank_us_startups"),
    ("suniel_shetty_startups", "get_all_suniel_shetty_startups"),
    ("accelerators_registry", "get_all_accelerator_startups"),
    ("fintech_festival_companies", "FINTECH_FESTIVAL_REGISTRY"),
    ("indian_app_startups", "INDIAN_APP_STARTUPS"),
    ("startups_gallery_registry", "get_all_startups_gallery_companies"),
)


@dataclass(frozen=True, slots=True)
class Company:
    name: str
    domain: str
    careers_url: str = ""


def domain_of(value: str | None) -> str:
    v = (value or "").strip().lower()
    if not v:
        return ""
    host = urlsplit(v if "//" in v else f"//{v}").hostname or ""
    host = host[4:] if host.startswith("www.") else host
    return host if "." in host else ""


def _from_objects(objs) -> list[Company]:
    out = []
    for o in objs:
        domain = domain_of(getattr(o, "domain", None) or getattr(o, "website", None))
        if domain:
            out.append(Company(str(getattr(o, "name", "") or domain), domain, str(getattr(o, "careers_url", "") or "")))
    return out


def _registries() -> list[Company]:
    out: list[Company] = []
    for module, attr in REGISTRIES:
        try:
            obj = getattr(importlib.import_module(f"src.company_sources.registries.{module}"), attr)
            out += _from_objects(obj() if callable(obj) else obj)
        except Exception:
            log.warning("company list: registry %s failed", module, exc_info=True)
    return out


def _portfolio() -> list[Company]:
    """VC portfolio companies from the database (the imported ~100-VC datasets)."""
    try:
        from sqlalchemy import text

        from src.database import SessionLocal

        with SessionLocal() as db:
            rows = db.execute(text("select name, website, domain, careers_url from portfolio_companies")).all()
    except Exception:
        log.warning("company list: portfolio_companies unavailable", exc_info=True)
        return []
    return [Company(n or d, d, c or "") for n, w, dom, c in rows if (d := domain_of(dom or w))]


def _extra(path: Path = EXTRA_CSV) -> list[Company]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return [Company(row.get("name") or d, d, (row.get("careers_url") or "").strip())
                for row in csv.DictReader(fh) if (d := domain_of(row.get("domain") or row.get("website")))]


def load_companies(*, extra_path: Path = EXTRA_CSV, with_db: bool = True) -> list[Company]:
    by_domain: dict[str, Company] = {}
    for c in (*_extra(extra_path), *_registries(), *(_portfolio() if with_db else [])):
        prev = by_domain.get(c.domain)
        if prev is None or (not prev.careers_url and c.careers_url):
            by_domain[c.domain] = dataclasses.replace(c, name=prev.name if prev else c.name)
    return sorted(by_domain.values(), key=lambda c: c.domain)
