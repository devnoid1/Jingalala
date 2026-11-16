"""Shared test fixtures for the job-finder test suite."""
import os
import tempfile

# Isolate the suite from the developer's database. This runs before any `src` import, so
# the engine in src/database.py binds to a throwaway SQLite file instead of the .env
# DATABASE_URL (tests used to write into, and depend on, the local dev Postgres). An
# explicit DATABASE_URL in the environment wins: CI points it at its Postgres service.
os.environ.setdefault(
    "DATABASE_URL", f"sqlite:///{os.path.join(tempfile.mkdtemp(prefix='jobfinder-tests-'), 'test.db')}"
)

# The ranked-list cache needs Redis; most tests have none, and waiting on connection attempts made the suite crawl.
# tests/test_jobs_rank.py turns it on against an in-memory stand-in.
os.environ.setdefault("JOBS_RANK_CACHE_SECONDS", "0")

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.models import Base, Job, Application, Resume, Contact, OutreachRecord, ProcessingResult, PipelineMetric
from src.database import init_db

try:
    from hypothesis import settings, HealthCheck
    settings.register_profile(
        "fast",
        max_examples=10,
        deadline=None,
        suppress_health_check=[HealthCheck.too_slow, HealthCheck.function_scoped_fixture],
    )
    settings.load_profile("fast")
except ImportError:
    pass



@pytest.fixture
def test_db():
    """Create an in-memory SQLite DB with all tables, yield a session, then tear down."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def sample_job():
    """Return a Job instance for testing."""
    return Job(
        job_id="test_123",
        title="Senior Python Dev",
        company="Stripe",
        location="Remote",
        description="Looking for senior Python developer with Django, FastAPI, PostgreSQL. 5+ years.",
        url="https://stripe.com/jobs/123",
        source="adzuna",
    )


@pytest.fixture
def sample_contact():
    """Return a Contact instance for testing."""
    return Contact(
        name="John Doe",
        title="Engineering Manager",
        email="john.doe@stripe.com",
        company="Stripe",
        department="Engineering",
        confidence_score=85,
    )


@pytest.fixture
def sample_resume_text():
    """Return a sample resume string with relevant skills."""
    return """
    KUSHAL JAIN
    Senior Software Engineer

    SKILLS:
    - Python (7 years)
    - Django (5 years)
    - FastAPI (3 years)
    - React (4 years)
    - PostgreSQL (5 years)
    - Docker (4 years)
    - AWS (4 years)

    EXPERIENCE:
    Senior Software Engineer | TechCorp | 2019 - Present
    - Built scalable REST APIs using Django and FastAPI
    - Managed PostgreSQL databases serving 1M+ daily requests
    - Deployed microservices on AWS using Docker and ECS
    - Led frontend development with React and TypeScript

    Software Engineer | StartupXYZ | 2017 - 2019
    - Developed full-stack features using Python/Django and React
    - Implemented CI/CD pipelines with Docker and AWS
    - Optimized database queries reducing latency by 40%

    EDUCATION:
    B.S. Computer Science | University of Technology | 2017
    """


@pytest.fixture
def sample_jd_text():
    """Return a sample job description requiring specific skills."""
    return """
    Senior Python Developer - Stripe

    We are looking for an experienced Python developer to join our payments team.

    Requirements:
    - 5+ years of professional Python development
    - Strong experience with Django and/or FastAPI
    - Deep knowledge of PostgreSQL and database optimization
    - Experience building RESTful APIs at scale
    - Familiarity with microservices architecture

    Nice to have:
    - Experience with Docker and container orchestration
    - AWS or cloud platform experience
    - Frontend experience (React preferred)

    What you'll do:
    - Design and implement backend services for our payments platform
    - Optimize database performance for high-throughput transactions
    - Collaborate with cross-functional teams on API design
    - Mentor junior engineers and review code
    """

# ---------------------------------------------------------------------------
# Clerk auth for tests: real RS256 tokens verified against a stub JWKS client.
# Usage: def test_x(clerk_auth): headers = clerk_auth.headers("user_a", "a@x.com")
# ---------------------------------------------------------------------------

class _StubSigningKey:
    def __init__(self, key):
        self.key = key


class _StubJWKClient:
    def __init__(self, public_pem):
        self._public_pem = public_pem

    def get_signing_key_from_jwt(self, token):
        return _StubSigningKey(self._public_pem)


class ClerkTestAuth:
    ISSUER = "https://test-clerk.example.com"

    def __init__(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import rsa

        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.private_pem = key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        )
        self.public_pem = key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )

    def token(self, sub="user_test", email="test@example.com", azp="http://localhost:3000", ttl=300, **claims):
        import time
        import jwt

        now = int(time.time())
        payload = {"sub": sub, "email": email, "iss": self.ISSUER, "iat": now, "nbf": now - 5, "exp": now + ttl}
        if azp:
            payload["azp"] = azp
        payload.update(claims)
        return jwt.encode(payload, self.private_pem, algorithm="RS256")

    def headers(self, sub="user_test", email="test@example.com", **kw):
        return {"Authorization": f"Bearer {self.token(sub, email, **kw)}"}


@pytest.fixture
def clerk_auth(monkeypatch):
    from src.auth.dependencies import set_clerk_jwks_client
    from src.config import settings

    auth = ClerkTestAuth()
    monkeypatch.setattr(settings, "clerk_issuer", auth.ISSUER)
    monkeypatch.setattr(settings, "clerk_authorized_parties", "http://localhost:3000")
    monkeypatch.setattr(settings, "multi_tenant_enabled", True)
    set_clerk_jwks_client(_StubJWKClient(auth.public_pem))
    yield auth
    set_clerk_jwks_client(None)


class SupabaseTestAuth(ClerkTestAuth):
    """Supabase-shaped session tokens: iss <url>/auth/v1, aud/role "authenticated", verified OAuth identity by default."""

    URL = "https://testproj.supabase.co"
    ISSUER = URL + "/auth/v1"

    def token(self, sub="sb-user-1", email="test@example.com", verified=True, ttl=300, alg="RS256", key=None, **claims):
        import time
        import jwt

        now = int(time.time())
        payload = {"sub": sub, "email": email, "iss": self.ISSUER, "aud": "authenticated", "role": "authenticated",
                   "iat": now, "exp": now + ttl,
                   "user_metadata": {"email_verified": verified, "full_name": "Test User"},
                   "app_metadata": {"provider": "google"},
                   "amr": [{"method": "oauth", "timestamp": now}] if verified else [{"method": "password", "timestamp": now}]}
        payload.update(claims)
        return jwt.encode(payload, key or self.private_pem, algorithm=alg)

    def headers(self, sub="sb-user-1", email="test@example.com", **kw):
        return {"Authorization": f"Bearer {self.token(sub, email, **kw)}"}


@pytest.fixture
def supabase_auth(monkeypatch):
    from src.auth import supabase_auth as sa
    from src.config import settings

    auth = SupabaseTestAuth()
    monkeypatch.setattr(settings, "supabase_url", auth.URL)
    monkeypatch.setattr(settings, "supabase_jwt_secret", None)
    monkeypatch.setattr(settings, "multi_tenant_enabled", True)
    sa.set_jwks_client(_StubJWKClient(auth.public_pem))
    yield auth
    sa.set_jwks_client(None)


def pytest_collection_modifyitems(config, items):
    """Live third-party calls make the suite slow or hang when that service is (Common
    Crawl stalled a full run). Opt in with RUN_NETWORK_TESTS=1."""
    if os.getenv("RUN_NETWORK_TESTS") == "1":
        return
    skip = pytest.mark.skip(reason="live network test; set RUN_NETWORK_TESTS=1 to run")
    for item in items:
        if "network" in item.keywords:
            item.add_marker(skip)


@pytest.fixture
def legacy_auth_headers():
    """Bearer headers for a real (HS256 legacy) user. Tests used to mint a token for user id 1
    and pass only when an earlier test had happened to create that user."""
    import uuid

    from src.auth.jwt_handler import create_access_token
    from src.database import SessionLocal
    from src.models import User

    with SessionLocal() as db:
        user = User(email=f"legacy-{uuid.uuid4().hex[:10]}@example.com", hashed_password="x",
                    full_name="Legacy Test User", is_active=True)
        db.add(user)
        db.commit()
        user_id = user.id
    return {"Authorization": f"Bearer {create_access_token(data={'sub': str(user_id)})}"}


@pytest.fixture(autouse=True)
def _example_candidate_identity(monkeypatch):
    """ATS integrations read the candidate's email from the environment (no hardcoded
    fallback). Tests use an example identity, never the developer's .env values."""
    monkeypatch.setenv("NEXTRAISE_EMAIL", "candidate@example.com")
    monkeypatch.setenv("GMAIL_ADDRESS", "candidate@example.com")


@pytest.fixture(scope="session", autouse=True)
def _test_database_schema():
    """Create every table once on the isolated test database. Tests that hit the app via
    TestClient(app) without its lifespan would otherwise see an empty schema."""
    init_db()


@pytest.fixture(autouse=True)
def _legacy_single_tenant_auth(request, monkeypatch):
    """Legacy endpoint tests predate global auth and call the API without a token.

    Run them in the backend's single-tenant dev mode (anonymous -> first user), which is
    the documented local-dev behaviour. Tests that use `clerk_auth` or are marked
    `@pytest.mark.multi_tenant` keep strict auth. New Jobify-facing tests must use
    `clerk_auth` and send real tokens.
    """
    if {"clerk_auth", "supabase_auth"} & set(request.fixturenames) or request.node.get_closest_marker("multi_tenant"):
        return
    from src.config import settings

    monkeypatch.setattr(settings, "multi_tenant_enabled", False)
    monkeypatch.setattr(settings, "env", "development")
