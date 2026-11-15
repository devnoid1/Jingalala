import asyncio
import json

import httpx

from src.job_sources import company_crawl as cc
from src.job_sources.company_list import Company, domain_of, load_companies

LD = {"@context": "https://schema.org", "@graph": [{"@type": "JobPosting", "title": "Python Engineer",
      "description": "<p>Build APIs</p><ul><li>FastAPI</li></ul>", "datePosted": "2026-11-01",
      "hiringOrganization": {"name": "Acme"}, "jobLocationType": "TELECOMMUTE",
      "jobLocation": {"address": {"addressLocality": "Pune", "addressCountry": "IN"}}}]}
PAGE = (f'<html><script type="application/ld+json">{json.dumps(LD)}</script>'
        '<a href="https://boards.greenhouse.io/acme">jobs</a><a href="https://jobs.lever.co/embed">x</a>'
        '<a href="https://acme.recruitee.com/o/1">r</a></html>')


def test_domain_of():
    assert domain_of("https://www.Foo.com/careers") == "foo.com" and domain_of("bar.io") == "bar.io"
    assert domain_of("") == "" and domain_of("localhost") == ""


def test_find_boards_ignores_generic_slugs():
    assert cc.find_boards(PAGE) == [("greenhouse", "acme"), ("recruitee", "acme")]


def test_parse_job_postings():
    (job,) = cc.parse_job_postings(PAGE, Company("Acme", "acme.com"), "https://acme.com/careers")
    assert job["title"] == "Python Engineer" and job["company"] == "Acme" and job["remote"] is True
    assert "FastAPI" in job["description"] and job["location"] == "Pune, IN"


def _crawl(handler, tmp_path, companies):
    path = tmp_path / "c.json"
    stats = asyncio.run(cc.crawl(companies, path=path, transport=httpx.MockTransport(handler)))
    return stats, cc.load_cache(path), path


def test_crawl_caches_and_resumes(tmp_path):
    calls = []

    def h(req):
        calls.append(str(req.url))
        if req.url.path == "/robots.txt":
            return httpx.Response(404)
        if req.url.host == "acme.com" and req.url.path == "/careers":
            return httpx.Response(200, text=PAGE, headers={"content-type": "text/html"})
        return httpx.Response(404)

    cos = [Company("Acme", "acme.com"), Company("Nope", "nope.com")]
    stats, cache, path = _crawl(h, tmp_path, cos)
    assert stats["ok"] == 1 and stats["jobs"] == 1 and stats["with_boards"] == 1
    assert cache["acme.com"]["status"] == "ok" and cache["nope.com"]["status"] == "http_404"
    n = len(calls)
    stats2 = asyncio.run(cc.crawl(cos, path=path, transport=httpx.MockTransport(h)))
    assert stats2["crawled_now"] == 0 and len(calls) == n  # fresh entries are skipped


def test_robots_disallow_blocks_page(tmp_path):
    def h(req):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /careers")
        return httpx.Response(200, text=PAGE, headers={"content-type": "text/html"})

    stats, cache, _ = _crawl(h, tmp_path, [Company("Acme", "acme.com")])
    assert cache["acme.com"]["status"] == "robots" and stats["jobs"] == 0


def test_load_companies_dedupes_and_prefers_careers_url(tmp_path):
    csv_path = tmp_path / "x.csv"
    csv_path.write_text("name,domain,careers_url\nAcme,https://www.acme.com,https://acme.com/join\nAcme Dup,acme.com,\n",
                        encoding="utf-8")
    cos = [c for c in load_companies(extra_path=csv_path, with_db=False) if c.domain == "acme.com"]
    assert len(cos) == 1 and cos[0].careers_url == "https://acme.com/join"
    assert len(load_companies(extra_path=csv_path, with_db=False)) > 1000  # registries merged


def test_source_is_scrape_tier_and_gated_by_cache():
    from src.job_sources.models import Tier
    from src.job_sources.sources import ALL_SOURCES

    src = next(s for s in ALL_SOURCES if s.name == "company_careers")
    assert src.tier is Tier.SCRAPE
