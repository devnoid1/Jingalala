"""Listing jobs without reading descriptions: skill_keys, the light scan, slim cards, and the ranked-list cache."""
import json
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.config import settings
from src.database import get_db
from src.jobify.jobs import facets as job_facets
from src.jobify.jobs import service as jj
from src.jobify.jobs import rank_cache
from src.jobify.jobs.sectors import job_sectors, occupation_kind
from src.models import Base, CandidateProfile, Job


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    session.bind_engine = engine
    yield session
    session.close()
    engine.dispose()


@pytest.fixture
def client(db, supabase_auth):
    from main import app

    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.pop(get_db, None)


def auth(supabase_auth, who="a"):
    return supabase_auth.headers(f"user_{who}", f"{who}@example.com")


def job(**kw):
    n = job.n = getattr(job, "n", 0) + 1
    base = dict(job_id=f"rank-{n}", title="Backend Engineer", company="Acme", location="Remote", has_remote=True,
                description="We use Python and PostgreSQL every day. " * 20, fetched_at=datetime.utcnow() - timedelta(minutes=n))
    base.update(kw)
    return Job(**base)


def test_sector_tabs_use_occupation_titles_instead_of_company_location_or_skills(client, db, supabase_auth):
    examples = {
        "construction_testing": "Civil Engineer – Steel Structures",
        "bfsi_audit": "Wealth Manager",
        "manufacturing_industrial": "Engineer / Executive_Mechanical Maintenance",
        "fmcg_quickcommerce": "Warehouse Operations Lead",
        "healthcare_pharma": "Clinical Research Associate",
        "ai_governance": "Responsible AI Manager",
        "hospitality": "Guest Service Associate – Housekeeping",
        "tech": "Software Engineer, Warehouse and Manufacturing Quality",
    }
    picks = {
        sector: job(title=title, company="Manufacturing Bank Hospital", location="San Francisco, CA", tags='["audit", "warehouse"]')
        for sector, title in examples.items()
    }
    ambiguous = job(title="Coordinator", company="Construction and Logistics", tags='["audit"]')
    db.add_all([*picks.values(), ambiguous])
    db.commit()
    headers = auth(supabase_auth)

    for sector, expected in picks.items():
        response = client.get("/api/jobs", params={"sector": sector}, headers=headers)
        assert response.status_code == 200, response.text
        assert [j["id"] for j in response.json()["items"]] == [str(expected.id)], sector

    legacy = client.get("/api/jobs", params={"sector": "manufacturing_heavy"}, headers=headers)
    assert [j["id"] for j in legacy.json()["items"]] == [str(picks["manufacturing_industrial"].id)]
    assert client.get("/api/jobs", params={"sector": "unknown"}, headers=headers).status_code == 422
    assert client.get("/api/jobs", params={"sector": "all"}, headers=headers).json()["total"] == len(picks) + 1


def test_sector_filter_qualifies_rows_before_the_ranking_cap(client, db, supabase_auth, monkeypatch):
    db.add(job(title="Civil infrastructure consultant", company="CA Technical Construction"))
    relevant = job(title="Treasury Manager")
    db.add(relevant)
    db.commit()
    monkeypatch.setattr(settings, "jobs_scan_rows", 1)

    response = client.get("/api/jobs", params={"sector": "bfsi_audit"}, headers=auth(supabase_auth))
    assert response.status_code == 200, response.text
    assert [j["id"] for j in response.json()["items"]] == [str(relevant.id)]


def test_crawler_and_report_classify_roles_without_employer_inference():
    from src.agents import sector_profiles

    assert job_sectors("Clinical Trial Associate") == {"healthcare_pharma"}
    assert job_sectors("IT Infrastructure Workspace System Engineer") == frozenset()
    assert occupation_kind("QA Automation Engineer") == "tech"
    assert occupation_kind("Business Development Manager") == "non_tech"
    assert occupation_kind("Coordinator") == "unclassified"
    assert sector_profiles.sector_skills_for("bfsi_audit") == sector_profiles.sector_skills_for("bfsi")
    assert sector_profiles.sector_skills_for("manufacturing_heavy") == sector_profiles.sector_skills_for("manufacturing_industrial")
    assert sector_profiles.get_sector_interview_focus("hospitality")


class Spy:
    """Records the SQL a block runs."""

    def __init__(self, engine):
        self.engine, self.sql = engine, []

    def __enter__(self):
        event.listen(self.engine, "before_cursor_execute", self._on)
        return self

    def __exit__(self, *a):
        event.remove(self.engine, "before_cursor_execute", self._on)

    def _on(self, conn, cursor, statement, *rest):
        self.sql.append(statement)


# ── skill_keys: derived once, from the posting ──────────────────────────────────────────────────────────

def test_skills_are_derived_from_the_posting_text():
    assert job_facets.derive_skill_keys("Senior Backend Engineer", "Stack: Python, Postgres, k8s and terraform.") == \
        ["kubernetes", "postgresql", "python", "terraform"]
    assert job_facets.derive_skill_keys("Barista", "Make coffee, smile.") == []
    assert job_facets.derive_skill_keys(None, None) == []


def test_a_new_job_record_arrives_with_its_skill_keys():
    from src.job_sources.models import JobRecord

    rec = JobRecord(job_id="x-1", title="Platform Engineer", company="Initech", source="test", description="You will run Kubernetes on AWS.",
                    provider_payload={"id": 1})
    assert json.loads(rec.to_row()["skill_keys"]) == ["aws", "kubernetes"]


def test_backfill_fills_only_missing_rows_and_is_idempotent(db):
    db.add_all([job(description="Python and Redis"), job(description="Go and gRPC", skill_keys='["go"]'), job(description="Nothing here")])
    db.commit()
    assert job_facets.pending_count(db) == 2                                                # one row already has keys
    assert job_facets.backfill_skill_keys(db) == 2 and job_facets.pending_count(db) == 0
    assert job_facets.backfill_skill_keys(db) == 0
    by = {j.description[:6]: json.loads(j.skill_keys) for j in db.query(Job)}
    assert by["Python"] == ["python", "redis"] and by["Nothin"] == []                      # "[]" = looked, found none
    assert by["Go and"] == ["go"]                                                           # an existing value is never overwritten


def test_backfill_respects_a_limit(db):
    db.add_all([job(description="Python") for _ in range(5)])
    db.commit()
    assert job_facets.backfill_skill_keys(db, limit=2) == 2 and job_facets.pending_count(db) == 3


# ── scoring without the description ─────────────────────────────────────────────────────────────────────

def test_a_tagless_job_scores_from_its_derived_skills_and_aliases_count():
    mp = jj.MatchProfile.of(CandidateProfile(full_name="x", email="x@y.z", skills=json.dumps(["Postgres", "Python", "FastAPI"]),
                                              target_roles="[]", target_locations="[]", years_of_experience=5))
    rich = job(title="Engineer", skill_keys=json.dumps(["fastapi", "postgresql", "python"]))
    none = job(title="Engineer", skill_keys="[]")
    unknown = job(title="Engineer", skill_keys=None)
    assert jj.match_score(rich, mp) > jj.match_score(none, mp) == jj.match_score(unknown, mp)    # "postgres" matches "postgresql"


def test_scoring_never_touches_the_description(db):
    db.add_all([job(skill_keys='["python"]'), job(tags='["python"]')])
    db.commit()
    mp = jj.MatchProfile.of(CandidateProfile(full_name="x", email="x@y.z", skills='["python"]', target_roles="[]", target_locations="[]"))
    rows = db.query(Job).options(jj.light_columns()).all()
    with Spy(db.bind_engine) as spy:
        assert len(jj.rank(rows, mp, work_modes=[], types=[], countries=[], skills=[], match_only=False, min_salary_usd=0, max_years=None, sort="match")) == 2
    assert spy.sql == [], "ranking a light row issued SQL (a deferred column was read)"


# ── the endpoint ────────────────────────────────────────────────────────────────────────────────────────

def seed(db, n=30):
    db.add_all([job(title=f"Python Engineer {i}", skill_keys='["python"]', description="Long posting text. " * 200) for i in range(n)])
    db.commit()


def test_listing_never_selects_descriptions_and_cards_are_slim(client, supabase_auth, db):
    seed(db)
    client.get("/api/me", headers=auth(supabase_auth))
    with Spy(db.bind_engine) as spy:
        body = client.get("/api/jobs", headers=auth(supabase_auth), params={"pageSize": 20}).json()
    assert len(body["items"]) == 20 and body["total"] == 30
    assert all("description" not in c and "responsibilities" not in c for c in body["items"])
    jobs_selects = [s for s in spy.sql if "FROM jobs" in s]
    assert jobs_selects and not any("jobs.description" in s for s in jobs_selects), "the list read job descriptions"
    assert len(json.dumps(body)) < 12_000                                                       # was ~5 KB per card with descriptions


def test_detail_still_returns_the_full_posting(client, supabase_auth, db):
    seed(db, 1)
    jid = db.query(Job).first().id
    full = client.get(f"/api/jobs/{jid}", headers=auth(supabase_auth)).json()
    assert full["description"].startswith("Long posting text.") and "responsibilities" in full


def test_pagination_covers_everything_once(client, supabase_auth, db):
    seed(db, 45)
    seen = []
    for page in (1, 2, 3):
        seen += [c["id"] for c in client.get("/api/jobs", headers=auth(supabase_auth), params={"page": page, "pageSize": 20, "sort": "recent"}).json()["items"]]
    assert len(seen) == 45 and len(set(seen)) == 45


# ── the ranked-list cache ───────────────────────────────────────────────────────────────────────────────

class FakeRedis:
    def __init__(self):
        self.data, self.gets = {}, 0

    def get(self, k):
        self.gets += 1
        return self.data.get(k)

    def set(self, k, v, ex=None):
        self.data[k] = v.encode() if isinstance(v, str) else v

    def incr(self, k):
        self.data[k] = str(int((self.data.get(k) or b"0").decode()) + 1).encode()


@pytest.fixture
def redis(monkeypatch):
    fake = FakeRedis()
    monkeypatch.setattr(settings, "jobs_rank_cache_seconds", 600)
    monkeypatch.setattr(settings, "redis_url", "redis://fake")
    monkeypatch.setattr(rank_cache, "_redis", lambda: fake)
    return fake


def scans(spy):
    return [s for s in spy.sql if "FROM jobs" in s and "LIMIT" in s and "id IN" not in s and "jobs.id IN" not in s]


def test_a_second_page_and_a_revisit_do_not_rescan(client, supabase_auth, db, redis):
    seed(db, 45)
    h = auth(supabase_auth)
    client.get("/api/me", headers=h)
    with Spy(db.bind_engine) as first:
        p1 = client.get("/api/jobs", headers=h, params={"page": 1, "pageSize": 20}).json()
    with Spy(db.bind_engine) as second:
        p2 = client.get("/api/jobs", headers=h, params={"page": 2, "pageSize": 20}).json()
    with Spy(db.bind_engine) as again:
        p1b = client.get("/api/jobs", headers=h, params={"page": 1, "pageSize": 20}).json()
    assert len(scans(first)) == 1 and scans(second) == [] and scans(again) == []
    assert p1b == p1 and p2["total"] == p1["total"] == 45 and not set(c["id"] for c in p1["items"]) & set(c["id"] for c in p2["items"])


def test_different_filters_and_different_users_get_different_rankings(client, supabase_auth, db, redis):
    seed(db, 10)
    db.add(job(title="Rust Engineer", skill_keys='["rust"]', location="Berlin, Germany", has_remote=False))
    db.commit()
    a, b = auth(supabase_auth, "a"), auth(supabase_auth, "b")
    client.get("/api/me", headers=a), client.get("/api/me", headers=b)
    assert client.get("/api/jobs", headers=a).json()["total"] == 11
    assert client.get("/api/jobs", headers=a, params={"countries": ["Germany"]}).json()["total"] == 1
    assert client.get("/api/jobs", headers=b, params={"q": "rust"}).json()["total"] == 1
    assert len({k for k in redis.data if k.startswith("jobify:rank:")}) == 3


def test_a_new_catalog_version_makes_cached_rankings_unreachable(client, supabase_auth, db, redis):
    seed(db, 5)
    h = auth(supabase_auth)
    client.get("/api/me", headers=h)
    assert client.get("/api/jobs", headers=h).json()["total"] == 5
    db.add(job(title="Python Engineer new", skill_keys='["python"]'))
    db.commit()
    assert client.get("/api/jobs", headers=h).json()["total"] == 5            # still the cached ranking (until the TTL or a bump)
    rank_cache.bump_catalog_version()
    assert client.get("/api/jobs", headers=h).json()["total"] == 6


def test_redis_trouble_never_fails_a_request(client, supabase_auth, db, monkeypatch):
    seed(db, 3)
    monkeypatch.setattr(settings, "jobs_rank_cache_seconds", 600)
    monkeypatch.setattr(settings, "redis_url", "redis://fake")

    class Broken:
        def __getattr__(self, name):
            raise ConnectionError("redis is down")

    monkeypatch.setattr(rank_cache, "_redis", lambda: Broken())
    h = auth(supabase_auth)
    client.get("/api/me", headers=h)
    assert client.get("/api/jobs", headers=h).json()["total"] == 3


def test_the_cache_is_off_when_its_ttl_is_zero(monkeypatch):
    monkeypatch.setattr(settings, "jobs_rank_cache_seconds", 0)
    assert rank_cache.get("jobify:rank:anything") is None and rank_cache.catalog_version() == "off"
    rank_cache.put("k", [(1, 2)])                                                # a no-op, not an error


def test_ashby_department_and_employment_type_do_not_override_derived_skills():
    mp = jj.MatchProfile.of(CandidateProfile(skills=json.dumps(["Python", "Django", "Postgres"]),
                                             target_roles="[]", target_locations="[]", years_of_experience=5))
    role = job(title="Backend Engineer", skill_keys=json.dumps(["python", "django", "postgresql"]))
    role.source = "ashby"
    role.tags = json.dumps(["Engineering", "FullTime"])
    assert jj.match_breakdown(role, mp)["score"] == jj.match_score(role, mp)
    assert jj.match_score(role, mp) >= 65
