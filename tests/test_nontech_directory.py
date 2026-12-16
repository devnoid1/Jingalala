"""Verified employer records and public-posting admission for the non-tech catalog."""

from datetime import datetime

import httpx
import pytest
from fastapi.testclient import TestClient

from src.api.customer_app import app
from src.company_sources.miners.career_page_miner import sync_directory_to_db
from src.company_sources.registries.unified_directory import get_all_directory_companies
from src.core.models.nontech import CompanyRegistry
from src.jobify.contacts import service
from src.scrapers.nontech_career_crawler import discover_postings, recheck_posting


def test_directory_and_contacts_require_evidence():
    companies = get_all_directory_companies()
    assert companies and len({c.domain for c in companies}) == len(companies)
    assert all(c.source_url and c.openings and c.decision_makers for c in companies)
    page = service.list_companies(sector="manufacturing_industrial")
    assert page["total"] and all(c["sector_code"] == "manufacturing_industrial" for c in page["items"])
    assert not service.list_companies(query="Tata Motors EV (North India Unit)")["items"]
    assert not service.get_hiring_contacts("Wrong company", "bosch.com")
    assert not service.get_hiring_contacts("Bosch Group", "bosch.com.example")
    leads = service.get_hiring_contacts("Bosch Group", "www.bosch.com")
    assert leads and all(lead["source_url"] and lead["scope"] and "email" not in lead for lead in leads)
    assert TestClient(app).get("/api/companies/directory").status_code == 401


def test_directory_sync_preserves_evidence_timestamp(test_db):
    first = sync_directory_to_db(test_db, limit=1)
    assert first["companies_inserted"] == 1
    assert sync_directory_to_db(test_db, limit=1) == {"sectors_added": 0, "companies_inserted": 0, "companies_updated": 0}
    stored = test_db.query(CompanyRegistry).one()
    company = get_all_directory_companies()[0]
    assert stored.domain == company.domain and stored.ats_slug == company.ats_slug
    assert stored.careers_verified_at.date() == company.verified_on


@pytest.mark.asyncio
async def test_discovery_requires_role_country_date_and_employer():
    company = next(c for c in get_all_directory_companies() if c.domain == "bosch.com")
    row = {"id": "1", "name": "Mechanical Maintenance Engineer", "company": {"identifier": company.ats_slug},
           "location": {"country": "in"}, "releasedDate": "2026-12-07T12:00:00Z"}

    def handler(request):
        assert request.url.host == "api.smartrecruiters.com" and request.url.params["country"] == "in"
        return httpx.Response(200, json={"content": [
            row,
            {**row, "id": "2", "name": "Software Production Engineer"},
            {**row, "id": "3", "location": {"country": "us"}},
            {**row, "id": "4", "releasedDate": "2022-12-07T12:00:00Z"},
            {**row, "id": "5", "company": {"identifier": "OtherBoard"}},
            {**row, "id": "../other-route"},
        ]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        answered, candidates = await discover_postings(client, company, datetime(2026, 12, 8))
    assert answered
    assert candidates == {**{job.source_id: job.title for job in company.openings}, "1": row["name"]}


@pytest.mark.asyncio
@pytest.mark.parametrize(("code", "overrides", "expected"), [
    (200, {}, "active"),
    (200, {"active": False}, "closed"),
    (410, {}, "closed"),
    (404, {}, "unconfirmed"),
    (429, {}, "unconfirmed"),
    (200, {"location": {"city": "Pune", "country": "us"}}, "unconfirmed"),
    (200, {"postingUrl": "https://example.com/incorrect"}, "unconfirmed"),
    (200, {"name": "Software Engineer"}, "unconfirmed"),
])
async def test_confirm_posting_requires_live_public_canonical_evidence(code, overrides, expected):
    company = next(c for c in get_all_directory_companies() if c.domain == "bosch.com")
    opening = company.openings[0]
    payload = {"id": opening.source_id, "name": opening.title, "company": {"identifier": company.ats_slug},
               "active": True, "visibility": "PUBLIC", "location": {"city": "Pune", "country": "in"},
               "postingUrl": str(opening.url), "releasedDate": "2026-12-08T10:44:14.672Z",
               "jobAd": {"sections": {"jobDescription": {"text": "<p>Inspect materials.</p>"},
                                      "qualifications": {"text": "<p>Training in quality control.</p>"}}},
               **overrides}
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _: httpx.Response(code, json=payload))) as client:
        status, record = await recheck_posting(client, company, opening.source_id, opening.title)
    assert status == expected
    if expected == "active":
        assert record and record.job_id == f"smartrecruiters:{opening.source_id}"
        assert record.url == str(opening.url) and record.location == "Pune, India"
        assert record.description == "Inspect materials.\n\nTraining in quality control."
    else:
        assert record is None
