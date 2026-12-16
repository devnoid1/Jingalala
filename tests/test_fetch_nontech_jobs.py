from argparse import Namespace
from datetime import UTC, datetime, timedelta

import pytest

from scripts import fetch_nontech_jobs as script
from src.job_sources.base import CallableSource
from src.job_sources.models import JobRecord, Tier

NOW = datetime(2026, 12, 16)
URL = "https://example.com/careers/role"


@pytest.mark.parametrize(
    ("title", "location", "url", "age", "reason"), [
        ("Warehouse Supervisor", "Pune", URL, 2, None),
        ("Warehouse Software Engineer", "Pune", URL, 2, "tech"),
        ("Product Manager", "India", URL, 2, "unclassified"),
        ("Warehouse Supervisor", "Bloomington, IN", URL, 2, "india_unconfirmed"),
        ("Warehouse Supervisor", "Remote, India excluded", URL, 2, "india_unconfirmed"),
        ("Warehouse Supervisor", "Pune", "https://[malformed", 2, "invalid_url"),
        ("Warehouse Supervisor", "Pune", URL, 31, "outside_date_window"),
        ("Warehouse Supervisor", "Pune", URL, None, "date_unconfirmed"),
    ],
)
def test_india_nontech_quality_gate(title, location, url, age, reason):
    record = JobRecord("job", title, "Example", "ashby", location=location, url=url,
                       posted_date=NOW - timedelta(days=age) if age is not None else None)
    assert script.rejection_reason(record, sector="", queries=[], earliest=NOW - timedelta(days=30),
                                   now=NOW) == reason


@pytest.mark.asyncio
async def test_sector_fetch_checks_title_and_sweeps_board_once(monkeypatch):
    calls = []

    async def source_fetch(query):
        calls.append(query.text)
        published = datetime.now(UTC).isoformat()
        return [
            {"title": title, "company": "Example", "url": URL, "posted_date": published, "location": "Pune, India"}
            for title in ("Warehouse Supervisor", "Civil Engineer", "Warehouse Software Engineer")
        ]

    async def reviewed(sector, limit, **kwargs):
        assert sector is None and limit == 4
        assert kwargs["title_filter"]("Warehouse Supervisor")
        assert not kwargs["title_filter"]("Civil Engineer")
        return [], [], {"status": "success"}

    monkeypatch.setattr(script.nontech_crawler, "scan_postings", reviewed)
    board = CallableSource("ashby", Tier.PUBLIC_FEED, source_fetch)
    search = CallableSource("jooble_in", Tier.OFFICIAL_API, source_fetch)
    args = Namespace(sector="fmcg_quickcommerce", query=[], limit=25, max_age_days=30, limit_companies=4)
    records, report = await script.fetch(args, [board, search], reviewed=True)
    assert calls == ["", "warehouse supervisor", "field sales"]
    assert [record.title for record in records] == ["Warehouse Supervisor"]
    assert report["duplicates"] == 2
    assert report["rejected"] == {"different_sector": 3, "tech": 3}


@pytest.mark.asyncio
async def test_specialty_board_is_scoped_to_its_occupation_and_india(monkeypatch):
    from src.job_sources import nontech

    calls = []
    monkeypatch.setattr(nontech, "SPECIALTY_BOARDS", (
        nontech.SpecialtyBoard("greenhouse", "iterativehealth", "Iterative Health", "healthcare_pharma", ("IN",)),
    ))

    async def provider(platform, slug, name):
        calls.append((platform, slug))
        return True, [
            {"job_id": f"greenhouse:{n}", "title": title, "company": name, "location": location,
             "url": f"{URL}/{n}", "posted_date": datetime.now(UTC).isoformat()}
            for n, (title, location) in enumerate([
                ("Clinical Research Coordinator", "Mumbai, India"),
                ("Clinical Affairs Manager", "New Albany, Indiana"),
                ("Software Engineer, Clinical Research", "Mumbai, India"),
                ("AI Governance Analyst", "Mumbai, India"),
            ])
        ]

    monkeypatch.setattr(nontech, "fetch_board", provider)
    board, = await nontech.fetch_specialty_boards(sector="healthcare_pharma")
    assert calls == [("greenhouse", "iterativehealth")]
    assert [row.title for row in board.records] == ["Clinical Research Coordinator"]
    assert board.listed_ids == {f"greenhouse:{n}" for n in range(4)}


@pytest.mark.parametrize(("location", "markets", "market"), [
    ("Bengaluru, India", ("IN", "US"), "IN"),
    ("Bloomington, IN", ("IN", "US"), "US"),
    ("Delhi, NY", ("IN",), None),
    ("London, Ontario", ("GB",), None),
    ("London", ("GB",), "GB"),
    ("Remote, United States", ("US",), "US"),
    ("Remote - US excluded", ("US",), None),
    ("Remote", ("IN", "GB"), None),
    ("Remote, Spain", ("ES",), "ES"),
])
def test_specialty_market_uses_source_location(location, markets, market):
    from src.job_sources.nontech import specialty_market

    assert specialty_market(location, markets) == market


def test_job_browse_geo_does_not_infer_india_from_indiana():
    from src.jobify.jobs.service import job_country
    from src.models import Job

    assert job_country(Job(location="Bloomington, Indiana, USA")) == "USA"
    assert job_country(Job(location="Delhi, NY, USA")) == "USA"
    assert job_country(Job(location="Mumbai, Maharashtra, India")) == "India"
