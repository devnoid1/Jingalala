"""Crawl company careers pages directly (no proxy) and cache what they publish.

    python -m src.job_sources.company_crawl [--limit N] [--refresh] [--concurrency 25]

For each company in `company_list.load_companies()` it fetches the careers page (the known
careers_url, else /careers then /jobs), honouring robots.txt, one page per site, capped at
MAX_PAGE_BYTES. From the page it keeps only what the site itself publishes:
  * schema.org `JobPosting` JSON-LD blocks (the markup built for job search engines), and
  * links to a hosted board (Greenhouse, Lever, Ashby, Workable, SmartRecruiters, Recruitee,
    Teamtailor), which the `company_careers` source then queries through those platforms' APIs.
Results go to data/careers_discovery.json, written atomically every SAVE_EVERY sites, so a long
crawl is resumable: rerunning skips sites checked within TTL_DAYS. The catalog source reads this
file only; it never crawls inside a request (a 3,000-site crawl would blow the source timeout).
No CAPTCHA solving, no stealth, no logins.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib import robotparser
from urllib.parse import urlsplit

import httpx

from src.job_sources.company_list import Company, load_companies
from src.job_sources.sources._http import USER_AGENT, ssl_context

CACHE_PATH = Path(__file__).resolve().parents[2] / "data" / "careers_discovery.json"
MAX_PAGE_BYTES = 400_000
TTL_DAYS = 7
SAVE_EVERY = 100
MAX_JOBS_PER_SITE = 200

_BOARD_PATTERNS: dict[str, re.Pattern[str]] = {
    "greenhouse": re.compile(r"(?:boards|job-boards)\.greenhouse\.io/(?:embed/job_board\?for=)?([a-z0-9_-]+)", re.I),
    "lever": re.compile(r"jobs\.lever\.co/([a-z0-9_-]+)", re.I),
    "ashby": re.compile(r"jobs\.ashbyhq\.com/([a-z0-9_.-]+)", re.I),
    "workable": re.compile(r"apply\.workable\.com/([a-z0-9_-]+)", re.I),
    "smartrecruiters": re.compile(r"(?:careers|jobs)\.smartrecruiters\.com/([a-z0-9_-]+)", re.I),
    "recruitee": re.compile(r"https?://([a-z0-9-]+)\.recruitee\.com", re.I),
    "teamtailor": re.compile(r"https?://([a-z0-9-]+)\.teamtailor\.com", re.I),
}
_NOT_SLUGS = {"embed", "www", "jobs", "api", "v1", "careers", "apply", "static", "assets", "widget"}
_LD_JSON = re.compile(r"<script[^>]+type=[\"']application/ld\+json[\"'][^>]*>(.*?)</script>", re.I | re.S)


def find_boards(html: str) -> list[tuple[str, str]]:
    """(platform, slug) for every hosted job board the page links to, in first-seen order."""
    seen: dict[tuple[str, str], None] = {}
    for kind, pat in _BOARD_PATTERNS.items():
        for slug in pat.findall(html):
            if slug.lower() not in _NOT_SLUGS:
                seen[(kind, slug if kind in ("ashby", "smartrecruiters") else slug.lower())] = None
    return list(seen)


def _posting_nodes(node: Any):
    if isinstance(node, list):
        for n in node:
            yield from _posting_nodes(n)
    elif isinstance(node, dict):
        kind = node.get("@type")
        if kind == "JobPosting" or (isinstance(kind, list) and "JobPosting" in kind):
            yield node
        for key in ("@graph", "itemListElement", "item"):
            if key in node:
                yield from _posting_nodes(node[key])


def _location(j: dict) -> str:
    locs = j.get("jobLocation")
    locs = locs if isinstance(locs, list) else [locs] if locs else []
    parts = []
    for loc in locs:
        a = (loc or {}).get("address") or {}
        if isinstance(a, dict):
            country = a.get("addressCountry")
            country = country.get("name") if isinstance(country, dict) else country
            parts.append(", ".join(p for p in (a.get("addressLocality"), a.get("addressRegion"), country) if p))
    return "; ".join(p for p in parts if p)


def parse_job_postings(html: str, company: Company, page_url: str) -> list[dict[str, Any]]:
    """Raw job dicts from the page's JobPosting JSON-LD (provider-shaped; normalised by JobRecord later)."""
    from src.job_sources.sources._http import html_to_text

    rows: list[dict[str, Any]] = []
    for block in _LD_JSON.findall(html):
        try:
            data = json.loads(block.strip())
        except ValueError:
            continue
        for j in _posting_nodes(data):
            title = (j.get("title") or "").strip()
            if not title:
                continue
            org = j.get("hiringOrganization")
            remote = str(j.get("jobLocationType") or "").upper() == "TELECOMMUTE"
            rows.append({
                "id": j.get("identifier", {}).get("value") if isinstance(j.get("identifier"), dict) else j.get("identifier"),
                "title": title,
                "company": (org.get("name") if isinstance(org, dict) else org) or company.name,
                "location": _location(j) or ("Remote" if remote else ""),
                "description": html_to_text(j.get("description")),
                "url": j.get("url") or page_url,
                "published": j.get("datePosted"),
                "remote": remote or None,
                "tags": [t for t in ([j["employmentType"]] if isinstance(j.get("employmentType"), str) else j.get("employmentType") or []) if t],
            })
            if len(rows) >= MAX_JOBS_PER_SITE:
                return rows
    return rows


class Crawler:
    def __init__(self, *, concurrency: int = 25, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._sem = asyncio.Semaphore(concurrency)
        self._transport = transport
        self._robots: dict[str, robotparser.RobotFileParser | None] = {}

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=15.0, follow_redirects=True, transport=self._transport,
                                 verify=ssl_context(), headers={"User-Agent": USER_AGENT})

    async def _allowed(self, c: httpx.AsyncClient, url: str) -> bool:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            rp: robotparser.RobotFileParser | None = robotparser.RobotFileParser()
            try:
                res = await c.get(f"{origin}/robots.txt")
                if res.status_code == 200:
                    rp.parse(res.text.splitlines())
                elif res.status_code in (401, 403):
                    rp.disallow_all = True
                else:
                    rp.allow_all = True
            except httpx.HTTPError:
                rp = None
            self._robots[origin] = rp
        rp = self._robots[origin]
        return True if rp is None else rp.can_fetch(USER_AGENT, url)

    async def _page(self, c: httpx.AsyncClient, url: str) -> tuple[int | None, str, str]:
        """(status, html, final_url); the body is cut at MAX_PAGE_BYTES."""
        async with c.stream("GET", url) as res:
            buf = bytearray()
            async for chunk in res.aiter_bytes():
                buf += chunk
                if len(buf) >= MAX_PAGE_BYTES:
                    break
            ctype = res.headers.get("content-type", "")
            html = bytes(buf).decode(res.encoding or "utf-8", errors="replace") if "html" in ctype or not ctype else ""
            return res.status_code, html, str(res.url)

    async def discover(self, company: Company) -> dict[str, Any]:
        out: dict[str, Any] = {"name": company.name, "checked": datetime.now(UTC).isoformat(timespec="seconds"),
                               "status": "failed", "careers_url": "", "boards": [], "jobs": []}
        urls = [company.careers_url] if company.careers_url else [f"https://{company.domain}/careers", f"https://{company.domain}/jobs"]
        async with self._sem, self._client() as c:
            for url in urls:
                try:
                    if not await self._allowed(c, url):
                        out["status"] = "robots"
                        break
                    status, html, final = await self._page(c, url)
                except httpx.HTTPError:
                    continue
                if status != 200 or not html:
                    out["status"] = f"http_{status}" if status else "failed"
                    continue
                out.update(status="ok", careers_url=final, boards=find_boards(html),
                           jobs=parse_job_postings(html, company, final))
                break
        return out


def load_cache(path: Path = CACHE_PATH) -> dict[str, dict[str, Any]]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_cache(cache: dict[str, dict[str, Any]], path: Path = CACHE_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)  # atomic


def _fresh(entry: dict[str, Any] | None) -> bool:
    try:
        return bool(entry) and datetime.fromisoformat(entry["checked"]) > datetime.now(UTC) - timedelta(days=TTL_DAYS)
    except (KeyError, ValueError):
        return False


async def crawl(companies: list[Company], *, refresh: bool = False, concurrency: int = 25, path: Path = CACHE_PATH,
                transport: httpx.AsyncBaseTransport | None = None, progress: bool = False) -> dict[str, int]:
    cache = load_cache(path)
    todo = [c for c in companies if refresh or not _fresh(cache.get(c.domain))]
    crawler, done, started = Crawler(concurrency=concurrency, transport=transport), 0, time.monotonic()

    async def one(c: Company) -> None:
        nonlocal done
        try:
            cache[c.domain] = await crawler.discover(c)
        except Exception as exc:
            cache[c.domain] = {"name": c.name, "checked": datetime.now(UTC).isoformat(timespec="seconds"),
                               "status": f"error:{type(exc).__name__}", "careers_url": "", "boards": [], "jobs": []}
        done += 1
        if done % SAVE_EVERY == 0:
            save_cache(cache, path)
            if progress:
                print(f"  {done}/{len(todo)} sites, {time.monotonic() - started:.0f}s", flush=True)

    await asyncio.gather(*(one(c) for c in todo))
    save_cache(cache, path)
    ok = [e for e in cache.values() if e.get("status") == "ok"]
    return {"companies": len(companies), "crawled_now": len(todo), "ok": len(ok),
            "with_jobs": sum(1 for e in ok if e["jobs"]), "jobs": sum(len(e["jobs"]) for e in ok),
            "with_boards": sum(1 for e in ok if e["boards"]), "robots_blocked": sum(1 for e in cache.values() if e.get("status") == "robots")}


def main() -> None:
    ap = argparse.ArgumentParser(description="Crawl company careers pages and cache the jobs/boards they publish.")
    ap.add_argument("--limit", type=int, default=0, help="only the first N companies (testing)")
    ap.add_argument("--refresh", action="store_true", help=f"re-crawl sites checked within the last {TTL_DAYS} days")
    ap.add_argument("--concurrency", type=int, default=25)
    args = ap.parse_args()
    companies = load_companies()
    if args.limit:
        companies = companies[: args.limit]
    print(f"{len(companies)} companies")
    print(asyncio.run(crawl(companies, refresh=args.refresh, concurrency=args.concurrency, progress=True)))


if __name__ == "__main__":
    main()
