"""Enterprise ATS job-board sources for non-tech & large enterprise employers.

Covers Taleo / Oracle Cloud HCM, SAP SuccessFactors, iCIMS, BambooHR, Zoho Recruit,
and Freshworks Freshteam. Companies are configured in ../ats_boards.yml; an empty
section simply returns no rows.
"""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import quote_plus, urljoin

import feedparser
from bs4 import BeautifulSoup

from src.job_data_providers import normalize_job
from src.job_sources.base import CallableSource
from src.job_sources.models import SearchQuery, Tier
from src.job_sources.sources._http import get_json, get_text, html_to_text, matches
from src.job_sources.sources.ats import Rows, _per_company


def _extract_jsonld_jobs(html: str, base_url: str, company: str, platform: str, q: SearchQuery) -> Rows:
    """Extract schema.org JobPosting objects embedded as JSON-LD in an ATS career page."""
    soup = BeautifulSoup(html, "html.parser")
    rows: Rows = []
    for script in soup.find_all("script", type="application/ld+json"):
        raw = script.string or script.get_text() or ""
        if not raw.strip():
            continue
        try:
            payload = json.loads(raw)
        except ValueError:
            continue
        items = payload if isinstance(payload, list) else [payload]
        for item in items:
            if not isinstance(item, dict):
                continue
            graph = item.get("@graph")
            candidates = graph if isinstance(graph, list) else [item]
            for node in candidates:
                if not isinstance(node, dict) or node.get("@type") != "JobPosting":
                    continue
                title = str(node.get("title") or "").strip()
                desc = html_to_text(str(node.get("description") or ""))
                if not title or not matches(q.text, title, desc):
                    continue
                loc_obj = node.get("jobLocation") or {}
                if isinstance(loc_obj, list):
                    loc_obj = loc_obj[0] if loc_obj else {}
                addr = (loc_obj.get("address") or {}) if isinstance(loc_obj, dict) else {}
                loc = ", ".join(
                    str(p) for p in (addr.get("addressLocality"), addr.get("addressRegion"), addr.get("addressCountry")) if p
                )
                url = str(node.get("url") or base_url)
                if url and not url.startswith("http"):
                    url = urljoin(base_url, url)
                rows.append(
                    normalize_job(
                        {
                            "id": str(node.get("identifier", {}).get("value") if isinstance(node.get("identifier"), dict) else node.get("identifier") or url or title),
                            "title": title,
                            "company": company,
                            "location": loc,
                            "description": desc,
                            "url": url,
                            "published_at": node.get("datePosted"),
                            "employment_type": node.get("employmentType"),
                        },
                        platform,
                    )
                )
    return rows


async def _bamboohr(slug: str, name: str, q: SearchQuery) -> Rows:
    """BambooHR public JSON careers feed."""
    data = await get_json(f"https://{slug}.bamboohr.com/careers/list")
    rows: Rows = []
    for j in data.get("result", []) or []:
        title = j.get("jobOpeningName") or ""
        dept = j.get("departmentLabel") or ""
        if not matches(q.text, title, dept):
            continue
        loc_obj = j.get("location") or {}
        loc = ", ".join(p for p in (loc_obj.get("city"), loc_obj.get("state"), loc_obj.get("country")) if p)
        if not loc and j.get("isRemote"):
            loc = "Remote"
        jid = j.get("id")
        rows.append(
            normalize_job(
                {
                    "id": str(jid),
                    "title": title,
                    "company": name,
                    "location": loc,
                    "url": f"https://{slug}.bamboohr.com/careers/{jid}",
                    "remote": bool(j.get("isRemote")),
                    "tags": [t for t in (dept, j.get("employmentStatusLabel")) if t],
                },
                "bamboohr",
            )
        )
    return rows


async def _taleo(key: str, name: str, q: SearchQuery) -> Rows:
    """Oracle Taleo / Oracle Cloud HCM CandidateExperience API or RSS feed.

    Slug format in ats_boards.yml:
      - Oracle Cloud HCM: '<host>|<siteNumber>' (e.g. 'ekgr.fa.us2.oraclecloud.com|CX_1')
      - Legacy Taleo: '<tenant>.taleo.net|<section>' (e.g. 'tcs.taleo.net|careersection/2')
    """
    host, _, site = key.partition("|")
    if "oraclecloud.com" in host:
        site_no = site or "CX_1"
        url = (
            f"https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions"
            f"?onlyData=true&expand=requisitionList.secondaryLocations&finder=findReqs;siteNumber={site_no},limit=25"
        )
        if q.text:
            url += f",keyword={quote_plus(q.text)}"
        data = await get_json(url)
        items = ((data.get("items") or [{}])[0]).get("requisitionList", []) if data.get("items") else []
        rows: Rows = []
        for j in items:
            title = j.get("Title") or ""
            if not title or not matches(q.text, title, j.get("ShortDescriptionStr")):
                continue
            rid = j.get("Id")
            rows.append(
                normalize_job(
                    {
                        "id": str(rid),
                        "title": title,
                        "company": name,
                        "location": j.get("PrimaryLocation") or "",
                        "description": html_to_text(j.get("ShortDescriptionStr") or ""),
                        "url": f"https://{host}/hcmUI/CandidateExperience/en/sites/{site_no}/job/{rid}",
                        "published_at": j.get("PostedDate"),
                        "tags": [t for t in (j.get("JobFamily"), j.get("WorkplaceType")) if t],
                    },
                    "taleo",
                )
            )
        return rows

    section = (site or "careersection/1").strip("/")
    rss_url = f"https://{host}/{section}/feed/jobsearch.rss"
    feed = feedparser.parse(await get_text(rss_url))
    rows = []
    for e in feed.entries:
        body = html_to_text(e.get("summary"))
        if matches(q.text, e.get("title"), body):
            rows.append(
                normalize_job(
                    {
                        "id": e.get("id") or e.get("link"),
                        "title": e.get("title"),
                        "company": name,
                        "location": e.get("location") or "",
                        "description": body,
                        "url": e.get("link"),
                        "published": e.get("published"),
                    },
                    "taleo",
                )
            )
    return rows


async def _successfactors(key: str, name: str, q: SearchQuery) -> Rows:
    """SAP SuccessFactors career site RSS / JSON-LD crawler.

    Slug format: '<host>' or '<host>|<company_id>' (e.g. 'jobs.bosch.com' or 'career4.successfactors.com|siemens').
    """
    host, _, company_id = key.partition("|")
    rss_url = f"https://{host}/rss" if not company_id else f"https://{host}/career?company={quote_plus(company_id)}&career_ns=job_listing_rss"
    try:
        text = await get_text(rss_url)
    except Exception:
        text = ""
    if text and ("<rss" in text or "<feed" in text):
        feed = feedparser.parse(text)
        rows: Rows = []
        for e in feed.entries:
            body = html_to_text(e.get("summary"))
            if matches(q.text, e.get("title"), body):
                rows.append(
                    normalize_job(
                        {
                            "id": e.get("id") or e.get("link"),
                            "title": e.get("title"),
                            "company": name,
                            "location": e.get("location") or "",
                            "description": body,
                            "url": e.get("link"),
                            "published": e.get("published"),
                        },
                        "successfactors",
                    )
                )
        if rows:
            return rows

    page_url = f"https://{host}/search/?q={quote_plus(q.text)}"
    html = await get_text(page_url)
    return _extract_jsonld_jobs(html, f"https://{host}", name, "successfactors", q)


async def _icims(slug: str, name: str, q: SearchQuery) -> Rows:
    """iCIMS public career portal crawler (JSON-LD + search anchors)."""
    base = f"https://careers-{slug}.icims.com" if "." not in slug else f"https://{slug}"
    url = f"{base}/jobs/search?ss=1&searchKeyword={quote_plus(q.text)}&in_iframe=1"
    html = await get_text(url)
    rows = _extract_jsonld_jobs(html, base, name, "icims", q)
    if rows:
        return rows

    soup = BeautifulSoup(html, "html.parser")
    for anchor in soup.select("a.iCIMS_Anchor"):
        title = anchor.get_text(" ", strip=True)
        href = anchor.get("href") or ""
        if not title or "/jobs/" not in href or not matches(q.text, title):
            continue
        full_url = href if href.startswith("http") else urljoin(base, href)
        rows.append(normalize_job({"id": full_url, "title": title, "company": name, "url": full_url}, "icims"))
    return rows


async def _zoho_recruit(slug: str, name: str, q: SearchQuery) -> Rows:
    """Zoho Recruit public portal crawler (JSON-LD + job listing cards)."""
    base = f"https://{slug}.zohorecruit.com" if "." not in slug else f"https://{slug}"
    html = await get_text(f"{base}/jobs/Careers")
    rows = _extract_jsonld_jobs(html, base, name, "zoho_recruit", q)
    if rows:
        return rows

    soup = BeautifulSoup(html, "html.parser")
    for card in soup.select("a[href*='/jobs/Careers/']"):
        title = card.get_text(" ", strip=True)
        href = card.get("href") or ""
        if not title or not matches(q.text, title):
            continue
        full_url = href if href.startswith("http") else urljoin(base, href)
        rows.append(normalize_job({"id": full_url, "title": title, "company": name, "url": full_url}, "zoho_recruit"))
    return rows


async def _freshteam(slug: str, name: str, q: SearchQuery) -> Rows:
    """Freshworks Freshteam public careers portal crawler."""
    base = f"https://{slug}.freshteam.com" if "." not in slug else f"https://{slug}"
    html = await get_text(f"{base}/jobs")
    rows = _extract_jsonld_jobs(html, base, name, "freshteam", q)
    if rows:
        return rows

    soup = BeautifulSoup(html, "html.parser")
    for link in soup.select("a[href*='/jobs/']"):
        title = link.get_text(" ", strip=True)
        href = link.get("href") or ""
        if not title or len(title) < 4 or not matches(q.text, title):
            continue
        full_url = href if href.startswith("http") else urljoin(base, href)
        rows.append(normalize_job({"id": full_url, "title": title, "company": name, "url": full_url}, "freshteam"))
    return rows


SOURCES: tuple[CallableSource, ...] = (
    CallableSource("bamboohr", Tier.PUBLIC_FEED, _per_company("bamboohr", _bamboohr), description="BambooHR public JSON boards"),
    CallableSource("taleo", Tier.SCRAPE, _per_company("taleo", _taleo), description="Oracle Taleo / Cloud HCM career sites"),
    CallableSource("successfactors", Tier.SCRAPE, _per_company("successfactors", _successfactors), description="SAP SuccessFactors career sites"),
    CallableSource("icims", Tier.SCRAPE, _per_company("icims", _icims), description="iCIMS enterprise career portals"),
    CallableSource("zoho_recruit", Tier.SCRAPE, _per_company("zoho_recruit", _zoho_recruit), description="Zoho Recruit career portals"),
    CallableSource("freshteam", Tier.SCRAPE, _per_company("freshteam", _freshteam), description="Freshworks Freshteam career portals"),
)
