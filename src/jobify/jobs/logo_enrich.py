"""Find a logo for employers that have jobs in the catalog. An offline batch: the API never imports this module (it loads
httpx and bs4). Run it by hand or from the opt-in beat task:

    python -m src.cli job-logos [--limit 25] [--apply]      # dry run unless --apply

Where a logo may come from, in this order, for each employer (grouped by `logos.company_key`):

  1. The Founders directory: a company with the SAME exact name key and a logo already on file (no network).
  2. The employer's own Ashby job board: the slug in one of its posting URLs (jobs.ashbyhq.com/<slug>) is the employer's
     own page, and Ashby's public board API returns its name, website and logos.
  3. The employer's own Lever job board (jobs.lever.co/<slug>): the logo in the board page header, else its og:image.

Never: guessing a website from a company name (a trial of that matched the wrong company for several of 40 employers: a
wrong logo is worse than the initial letter), scraping LinkedIn/X/Google, or Google's favicon service (the browser would
tell Google which companies a user looks at). An employer with no reliable source is recorded as "none" and shown with
its initial; it is looked at again only after `retry_days`.

Rules: hosts are fixed (Ashby, Lever); the slug is validated; a stored logo URL must be https, a public host name (no IP
literal, no localhost or internal names), no credentials, and it must really answer 200 with an image under 2 MB.
A network error records nothing (the next run tries again); only a definite "nothing there" is recorded as "none". An
existing logo is never replaced by "none". The logos are loaded by the user's browser from the company's own servers
(referrerpolicy no-referrer on the <img>, so the page address is not sent), and the UI falls back to the initial letter
if the image fails.
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import re
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import unquote, urljoin, urlparse

import httpx
from bs4 import BeautifulSoup
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.core.models import CompanyLogo, Job, PortfolioCompany
from src.jobify.jobs.logos import company_key

log = logging.getLogger(__name__)

USER_AGENT = "JobifyBot/1.0 (+https://github.com/devnoid1/Jobify)"
TIMEOUT = 12.0
MAX_IMAGE_BYTES = 2_000_000
ASHBY_API = "https://jobs.ashbyhq.com/api/non-user-graphql?op=ApiOrganizationFromHostedJobsPageName"
LEVER_BOARD = "https://jobs.lever.co/{slug}"
ASHBY_QUERY = (
    "query ApiOrganizationFromHostedJobsPageName($organizationHostedJobsPageName: String!, $searchContext: OrganizationSearchContext) {"
    " organization: organizationFromHostedJobsPageName(organizationHostedJobsPageName: $organizationHostedJobsPageName,"
    " searchContext: $searchContext) { name publicWebsite theme { logoSquareImageUrl logoWordmarkImageUrl } } }"
)

_BOARD_RE = re.compile(r"https?://(?:www\.)?(?:(jobs\.ashbyhq\.com)|(jobs\.lever\.co))/([^/?#]+)", re.I)
_SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$")
_BLOCKED_HOST_ENDINGS = (".local", ".localhost", ".internal", ".lan", ".home", ".corp", ".test", ".invalid")
_FAVICON_HOSTS = ("google.com", "gstatic.com")     # Google's favicon service: no (the browser would tell Google what is viewed)


# --- pure helpers -------------------------------------------------------------------------------

def board_of(url: str | None) -> tuple[str, str] | None:
    """("ashby" | "lever", slug) from a posting URL on the employer's own job board; None for anything else."""
    m = _BOARD_RE.match((url or "").strip())
    if not m:
        return None
    slug = unquote(m.group(3)).strip()
    if not _SLUG_RE.match(slug):
        return None
    return ("ashby" if m.group(1) else "lever", slug)


def safe_https(url: str | None) -> str | None:
    """The URL if it is an https URL on a public host name, else None."""
    url = (url or "").strip()
    if not url or len(url) > 1000:
        return None
    p = urlparse(url)
    host = (p.hostname or "").lower()
    if p.scheme != "https" or not host or "@" in p.netloc or host == "localhost" or host.endswith(_BLOCKED_HOST_ENDINGS):
        return None
    try:
        ipaddress.ip_address(host.strip("[]"))
        return None                       # an IP literal, public or not: never
    except ValueError:
        pass
    if "." not in host or any(host == h or host.endswith("." + h) for h in _FAVICON_HOSTS):
        return None
    return url


def parse_ashby(payload: Any) -> dict[str, str] | None:
    """{"logo", "website"} from Ashby's organization response; None when the board has no organization or no usable logo."""
    org = (((payload or {}).get("data") or {}).get("organization")) if isinstance(payload, dict) else None
    if not isinstance(org, dict):
        return None
    theme = org.get("theme") or {}
    logo = safe_https(theme.get("logoSquareImageUrl")) or safe_https(theme.get("logoWordmarkImageUrl"))
    if not logo:
        return None
    site = (org.get("publicWebsite") or "").strip()
    return {"logo": logo, "website": site[:500] if site.lower().startswith(("http://", "https://")) else ""}


def parse_lever(html: str, base_url: str) -> str | None:
    """The logo of a Lever board page: the header logo, else its og:image. https only."""
    soup = BeautifulSoup(html or "", "html.parser")
    header = soup.select_one(".main-header-logo")
    img = header if header is not None and header.name == "img" else (header.find("img") if header is not None else None)
    candidates = [img.get("src")] if img is not None and img.get("src") else []
    og = soup.find("meta", attrs={"property": "og:image"})
    if og is not None and og.get("content"):
        candidates.append(og["content"])
    for c in candidates:
        url = safe_https(urljoin(base_url, c.strip()))
        if url:
            return url
    return None


# --- network ------------------------------------------------------------------------------------

_OCTET_TYPES = ("application/octet-stream", "binary/octet-stream")


def _looks_like_raster_image(head: bytes) -> bool:
    """PNG, JPEG, GIF or WebP by their first bytes (SVG is accepted only when the server says image/svg+xml)."""
    return (head.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"GIF87a", b"GIF89a"))
            or (head[:4] == b"RIFF" and head[8:12] == b"WEBP"))


async def image_ok(client: httpx.AsyncClient, url: str) -> bool:
    """True only if the URL really answers 200 with an image no bigger than MAX_IMAGE_BYTES (no redirects followed).
    The server must say image/*; or, for hosts that serve every upload as application/octet-stream (Lever's logos on Amazon S3
    do), the file's own first bytes must be a PNG/JPEG/GIF/WebP signature."""
    async with client.stream("GET", url, headers={"User-Agent": USER_AGENT}, follow_redirects=False) as r:
        kind = r.headers.get("content-type", "").split(";")[0].strip().lower()
        if r.status_code != 200 or not (kind.startswith("image/") or kind in _OCTET_TYPES):
            return False
        if int(r.headers.get("content-length") or 0) > MAX_IMAGE_BYTES:
            return False
        size, head = 0, b""
        async for chunk in r.aiter_bytes():
            size += len(chunk)
            if size > MAX_IMAGE_BYTES:
                return False
            if len(head) < 12:
                head += chunk[: 12 - len(head)]
        if size == 0:
            return False
        return kind.startswith("image/") or _looks_like_raster_image(head)


async def fetch_ashby(client: httpx.AsyncClient, slug: str) -> dict[str, str] | None:
    """Raises httpx.HTTPError on a transport/server problem (not recorded); None when Ashby has nothing for this slug."""
    body = {"operationName": "ApiOrganizationFromHostedJobsPageName",
            "variables": {"organizationHostedJobsPageName": slug, "searchContext": "JobBoard"}, "query": ASHBY_QUERY}
    r = await client.post(ASHBY_API, json=body, headers={"User-Agent": USER_AGENT})
    r.raise_for_status()
    found = parse_ashby(r.json())
    if found and await image_ok(client, found["logo"]):
        return found
    return None


async def fetch_lever(client: httpx.AsyncClient, slug: str) -> dict[str, str] | None:
    url = LEVER_BOARD.format(slug=slug)
    r = await client.get(url, headers={"User-Agent": USER_AGENT}, follow_redirects=False)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    logo = parse_lever(r.text, url)
    if logo and await image_ok(client, logo):
        return {"logo": logo, "website": ""}
    return None


# --- which employers, and what we already know ----------------------------------------------------

def pending_employers(db: Session, *, limit: int, retry_days: int, refresh_days: int, now: datetime) -> list[tuple[str, str, int]]:
    """[(company_key, name, jobs)] needing a look, most jobs first: never tried, or tried and found nothing more than
    `retry_days` ago, or found more than `refresh_days` ago (logo links rot)."""
    names: dict[str, tuple[str, int]] = {}
    for name, n in (db.query(Job.company, func.count(Job.id)).filter(Job.company.isnot(None), Job.company != "")
                    .group_by(Job.company).all()):
        key = company_key(name)
        if not key:
            continue
        best = names.get(key)
        names[key] = (best[0] if best and best[1] >= n else name, (best[1] if best else 0) + n)
    done = {k: (s, t) for k, s, t in db.query(CompanyLogo.company_key, CompanyLogo.status, CompanyLogo.checked_at).all()}
    out = []
    for key, (name, n) in names.items():
        state = done.get(key)
        if state:
            status, at = state
            age = now - at
            if age < timedelta(days=refresh_days if status == "found" else retry_days):
                continue
        out.append((key, name, n))
    out.sort(key=lambda t: (-t[2], t[0]))
    return out[:limit]


def board_url_for(db: Session, name: str) -> str | None:
    """One posting URL of this employer that is on its own Ashby or Lever board, if any."""
    row = (db.query(Job.url).filter(Job.company == name, or_(Job.url.like("%jobs.ashbyhq.com/%"), Job.url.like("%jobs.lever.co/%")))
           .first())
    return row[0] if row else None


def founders_logos(db: Session, keys: set[str]) -> dict[str, dict[str, str]]:
    """Logos the Founders directory already has for these exact employer-name keys (https, not a favicon service)."""
    out: dict[str, dict[str, str]] = {}
    for name, logo, site in db.query(PortfolioCompany.name, PortfolioCompany.logo_url, PortfolioCompany.website).filter(
            PortfolioCompany.logo_url.isnot(None), PortfolioCompany.logo_url != "").all():
        key = company_key(name)
        url = safe_https(logo)
        if key in keys and url and key not in out:
            out[key] = {"logo": url, "website": (site or "")[:500]}
    return out


# --- the batch ----------------------------------------------------------------------------------

async def _resolve(client: httpx.AsyncClient, sem: asyncio.Semaphore, delay: float, key: str, name: str, board_url: str | None,
                   known: dict[str, str] | None) -> dict[str, Any]:
    """One employer -> {"key","name","status": found|none|error,"source","logo","website"}."""
    base = {"key": key, "name": name, "source": None, "logo": None, "website": None}
    if known:
        return {**base, "status": "found", "source": "founders", **known}
    board = board_of(board_url)
    if not board:
        return {**base, "status": "none"}
    kind, slug = board
    async with sem:
        try:
            found = await (fetch_ashby if kind == "ashby" else fetch_lever)(client, slug)
        except (httpx.HTTPError, ValueError) as exc:
            log.warning("[job-logos] %s %s: %s", kind, slug, type(exc).__name__)
            return {**base, "status": "error"}
        finally:
            await asyncio.sleep(delay)
    if found:
        return {**base, "status": "found", "source": kind, **found}
    return {**base, "status": "none"}


async def _resolve_all(work: list[tuple[str, str, str | None, dict[str, str] | None]], concurrency: int, delay: float) -> list[dict[str, Any]]:
    sem = asyncio.Semaphore(max(1, concurrency))
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        return list(await asyncio.gather(*[_resolve(client, sem, delay, k, n, u, kn) for k, n, u, kn in work]))


def _save(db: Session, results: list[dict[str, Any]], now: datetime) -> None:
    for r in results:
        if r["status"] == "error":
            continue                                                      # nothing recorded: tried again next run
        row = db.query(CompanyLogo).filter(CompanyLogo.company_key == r["key"]).first()
        if row is not None and row.status == "found" and r["status"] == "none":
            row.checked_at = now                                          # never lose a logo to "nothing found now"
            continue
        if row is None:
            row = CompanyLogo(company_key=r["key"], created_at=now)
            db.add(row)
        row.name, row.status, row.source = (r["name"] or "")[:500], r["status"], r["source"]
        row.website, row.logo_url, row.checked_at = (r["website"] or None), (r["logo"] or None), now
        try:
            db.flush()
        except IntegrityError:                                            # another run saved the same key first
            db.rollback()
    db.commit()


def run_chunk(db: Session, *, limit: int = 25, apply: bool = False, retry_days: int = 30, refresh_days: int = 180,
              concurrency: int = 3, delay: float = 0.5, now: datetime | None = None) -> dict[str, Any]:
    """Look at up to `limit` employers. Dry run unless `apply`: it still fetches (so you see what would be saved) but
    writes nothing. Returns counts plus up to 10 `examples`."""
    now = now or datetime.utcnow()
    todo = pending_employers(db, limit=limit, retry_days=retry_days, refresh_days=refresh_days, now=now)
    known = founders_logos(db, {k for k, _, _ in todo})
    work = [(k, n, None if k in known else board_url_for(db, n), known.get(k)) for k, n, _ in todo]
    results = asyncio.run(_resolve_all(work, concurrency, delay)) if work else []
    if apply:
        _save(db, results, now)
    counts = {"tried": len(results), "found": sum(r["status"] == "found" for r in results),
              "none": sum(r["status"] == "none" for r in results), "errors": sum(r["status"] == "error" for r in results),
              "from_founders": sum(r["source"] == "founders" for r in results),
              "from_ashby": sum(r["source"] == "ashby" for r in results), "from_lever": sum(r["source"] == "lever" for r in results)}
    counts["examples"] = [{"name": r["name"], "status": r["status"], "source": r["source"], "logo": r["logo"]}
                          for r in results[:10]]
    return counts
