"""Network storage and auth regressions. No uploads or external services."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Barrier
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import create_engine, event, text as sql_text
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from src.api.customer_app import create_app
from src.core.auth.account_deletion import purge_user
from src.core.config import settings
from src.core.database import engine as app_engine
from src.core.database import get_db, set_sqlite_pragma
from src.core.models.jobs import Job
from src.core.models import Application, Base, NetworkEvidence, NetworkIdentity, NetworkPerson, NetworkSource, User
from src.job_sources import JobRecord, store_jobs
from src.jobify.network import service as network_service
from src.jobify.network.service import delete_source
from src.core.models.network import NetworkImportBatch, NetworkImportSession
from src.jobify.network.expire_imports import purge_expired
from src.jobify.network.import_sessions import ImportBatch, ImportManifest, stage_batch, start

PREFIX = "/api/me/network"


@pytest.fixture
def db():
    postgres_url = os.getenv("NETWORK_TEST_POSTGRES_URL")
    if postgres_url:
        # Opt-in local test DB or CI. Wrap each test in a rollback-only outer transaction
        # so even endpoint commits leave the supplied test schema unchanged.
        engine = create_engine(postgres_url)
        with engine.connect() as conn:
            transaction = conn.begin()
            with Session(conn, join_transaction_mode="create_savepoint") as session:
                yield session
            transaction.rollback()
    else:
        engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})

        event.listen(engine, "connect", set_sqlite_pragma)
        Base.metadata.create_all(engine)
        with Session(engine) as session:
            yield session
    engine.dispose()


@pytest.fixture
def seeded(db):
    alice = User(id=810001, email="alice@example.test", auth_user_id="alice")
    bob = User(id=810002, email="bob@example.test", auth_user_id="bob")
    db.add_all([alice, bob])
    db.flush()
    # Alice's person ID is equal to Bob's user ID. The previous purge implementation
    # would compare the user_id half of Bob's evidence FK with Alice's person PK.
    a_person = NetworkPerson(id=bob.id, user_id=alice.id, name="Current Name", company="Newest Employer")
    a_orphan = NetworkPerson(id=810003, user_id=alice.id, name="One-source Person")
    b_person = NetworkPerson(id=810004, user_id=bob.id, name="Bob’s Contact")
    removed = NetworkSource(id=810005, user_id=alice.id, provider="linkedin")
    retained = NetworkSource(id=810006, user_id=alice.id, provider="csv")
    b_source = NetworkSource(id=810007, user_id=bob.id, provider="csv")
    db.add_all([a_person, a_orphan, b_person, removed, retained, b_source])
    db.flush()
    recent = NetworkEvidence(id=810008, user_id=alice.id, person_id=a_person.id, source_id=removed.id,
                             source_key="alice-1", kind="connection", name="Current Name",
                             company="Newest Employer", observed_at=datetime(2026, 11, 2))
    older = NetworkEvidence(id=810009, user_id=alice.id, person_id=a_person.id, source_id=retained.id,
                            source_key="alice-2", kind="imported", name="Previous Name",
                            company="Earlier Employer", title="Engineer", observed_at=datetime(2026, 11, 1))
    orphan = NetworkEvidence(id=810010, user_id=alice.id, person_id=a_orphan.id, source_id=removed.id,
                             source_key="alice-3", kind="connection", name="One-source Person")
    b_evidence = NetworkEvidence(id=810011, user_id=bob.id, person_id=b_person.id, source_id=b_source.id,
                                 source_key="bob-1", kind="imported", name="Bob’s Contact")
    db.add_all([recent, older, orphan, b_evidence])
    db.flush()
    db.add_all([
        NetworkIdentity(id=810012, user_id=alice.id, evidence_id=recent.id,
                        kind="linkedin_url", value="https://www.linkedin.com/in/sample-alice"),
        NetworkIdentity(id=810013, user_id=bob.id, evidence_id=b_evidence.id,
                        kind="linkedin_url", value="https://www.linkedin.com/in/sample-bob"),
    ])
    db.commit()
    return alice, bob


@pytest.fixture
def app(db, monkeypatch, supabase_auth):
    monkeypatch.setattr(settings, "network_enabled", True)
    api = create_app()
    api.dependency_overrides[get_db] = lambda: db
    return api


def client(app):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver")


@pytest.mark.asyncio
async def test_private_import_session_lifecycle(app, db, seeded, supabase_auth):
    url = f"{PREFIX}/imports"
    alice = supabase_auth.headers("alice", "alice@example.test")
    bob = supabase_auth.headers("bob", "bob@example.test")
    manifest = {"provider": "csv", "file_sha256": "a" * 64, "mapping": {"name": 0}, "delimiter": ",", "row_count": 10}
    async with client(app) as api:
        async def start():
            response = await api.post(url, headers=alice, json=manifest)
            assert response.status_code == 200
            return response.json()["id"]

        assert (await api.post(url, json=manifest)).status_code == 401
        assert (await api.post(url, headers=alice, json={**manifest, "mapping": {"title": 0}})).status_code == 422
        first = await start()
        assert await start() == first
        session = f"{url}/{first}"
        assert (await api.get(session, headers=alice)).json()["manifest"] == manifest
        assert (await api.get(session, headers=bob)).status_code == 404
        assert (await api.delete(session, headers=bob)).status_code == 404
        assert (await api.post(url, headers=alice, json={**manifest, "delimiter": ";"})).status_code == 409
        assert (await api.delete(session, headers=alice)).status_code == 204
        assert (await api.get(session, headers=alice)).status_code == 404
        assert (await api.post(url, headers=alice, json=manifest)).status_code == 409
        state = (await api.get(url, headers=alice)).json()
        assert state == {"generation": 1, "activeSessionId": None}
        manifest["generation"] = state["generation"]
        second = await start()
        assert (await api.post(url, headers=alice, json={**manifest, "generation": 0})).status_code == 409
        db.get(NetworkImportSession, second).expires_at = datetime(2020, 1, 1)
        db.commit()
        assert (await api.get(f"{url}/{second}", headers=alice)).status_code == 404
        assert (await api.post(url, headers=alice, json=manifest)).status_code == 409
        manifest["generation"] = (await api.get(url, headers=alice)).json()["generation"]
        third = await start()
        assert third not in (first, second)
        assert (await api.delete(PREFIX, headers=alice)).status_code == 204
        assert (await api.get(f"{url}/{third}", headers=alice)).status_code == 404
        assert (await api.post(url, headers=alice, json=manifest)).status_code == 409


@pytest.mark.asyncio
async def test_validation_log_omits_contact_values_and_keys(app, seeded, supabase_auth, caplog):
    headers = supabase_auth.headers("alice", "alice@example.test")
    marker = "private-contact@example.test"
    async with client(app) as api:
        response = await api.put(f"{PREFIX}/imports/example/batches/0", headers=headers,
                                 json={"rows": [{marker: marker, "name": [marker]}]})
    assert response.status_code == 422
    assert "Request validation failed" in caplog.text
    assert marker not in caplog.text


@pytest.mark.asyncio
async def test_resume_mapped_batches_and_reject_conflicts(app, db, seeded, supabase_auth):
    alice = supabase_auth.headers("alice", "alice@example.test")
    bob = supabase_auth.headers("bob", "bob@example.test")
    manifest = {"provider": "csv", "file_sha256": "b" * 64, "mapping": {"name": 0, "title": 1},
                "delimiter": ",", "row_count": 2}
    async with client(app) as api:
        url = f"{PREFIX}/imports"
        sid = (await api.post(url, headers=alice, json=manifest)).json()["id"]
        session = f"{url}/{sid}"
        path = f"{session}/batches/1"
        batch = {"rows": [{"name": "Example A", "title": ""}]}
        assert (await api.put(path, headers=bob, json=batch)).status_code == 404
        assert (await api.put(path, headers=alice, json={"rows": [{"name": "A"}]})).status_code == 422
        assert (await api.put(path, headers=alice, json={"rows": [{"name": "A", "title": "", "email": ""}]})).status_code == 422
        assert (await api.put(path, headers=alice, content=b" " * (1024**2 + 1))).status_code == 413
        assert (await api.put(path, headers=alice, json={"rows": batch["rows"] * 2})).status_code == 409
        response = await api.put(path, headers=alice, json=batch)
        assert response.status_code == 200 and "Example A" not in response.text
        progress = response.json()
        assert progress["receivedBatchIndexes"] == [1] and progress["receivedRows"] == 1
        assert (await api.post(url, headers=alice, json=manifest)).json() == progress
        assert (await api.put(path, headers=alice, json={"rows": [{"title": "", "name": "Example A"}]})).json() == progress
        other = {"rows": [{"name": "Example B", "title": ""}]}
        assert (await api.put(path, headers=alice, json=other)).status_code == 409
        first = f"{session}/batches/0"
        assert (await api.put(first, headers=alice, json={"rows": batch["rows"] * 2})).status_code == 409
        assert (await api.get(session, headers=alice)).json() == progress
        assert (await api.put(first, headers=alice, json=other)).json()["receivedBatchIndexes"] == [0, 1]
        assert (await api.get(f"{PREFIX}/contacts", headers=alice)).json()["total"] == 2
        assert (await api.delete(session, headers=alice)).status_code == 204
        assert db.query(NetworkImportBatch).filter_by(session_id=sid).count() == 0
        assert (await api.put(path, headers=alice, json=batch)).status_code == 404


@pytest.mark.asyncio
async def test_expiry_sweep_removes_only_expired_batches(app, db, seeded, supabase_auth):
    manifest = {"provider": "csv", "file_sha256": "c" * 64, "mapping": {"name": 0}, "delimiter": ",", "row_count": 1}
    ids = []
    async with client(app) as api:
        for name in ("alice", "bob"):
            headers = supabase_auth.headers(name, f"{name}@example.test")
            url = f"{PREFIX}/imports"
            sid = (await api.post(url, headers=headers, json=manifest)).json()["id"]
            response = await api.put(f"{url}/{sid}/batches/0", headers=headers, json={"rows": [{"name": "Example"}]})
            assert response.status_code == 200
            ids.append(sid)
        db.get(NetworkImportSession, ids[0]).expires_at = datetime(2020, 1, 1)
        db.commit()
        assert purge_expired(db) == 1
        assert db.get(NetworkImportBatch, (ids[0], 0)) is None
        assert db.get(NetworkImportBatch, (ids[1], 0)) is not None


@pytest.mark.skipif(not os.getenv("NETWORK_TEST_POSTGRES_URL"), reason="requires independent PostgreSQL transactions")
def test_expiry_skips_owner_locked_for_deletion():
    engine = create_engine(os.environ["NETWORK_TEST_POSTGRES_URL"])
    key = uuid4().hex
    try:
        with Session(engine) as setup:
            owner = User(email=f"{key}@example.test", auth_user_id=key)
            setup.add(owner)
            setup.flush()
            uid = owner.id
            setup.add(NetworkImportSession(id=key, user_id=uid, manifest={}, expires_at=datetime(2020, 1, 1)))
            setup.commit()
        with Session(engine) as deleting, Session(engine) as sweeping:
            owner = deleting.query(User).filter_by(id=uid).with_for_update().one()
            sweeping.connection().exec_driver_sql("SET LOCAL statement_timeout = '3s'")
            purge_expired(sweeping)
            assert deleting.get(NetworkImportSession, key) is not None
            purge_user(deleting, owner)
            assert sweeping.get(NetworkImportSession, key) is None
    finally:
        with Session(engine) as cleanup:
            cleanup.query(User).filter_by(auth_user_id=key).delete()
            cleanup.commit()
        engine.dispose()


def test_concurrent_sqlite_replay_counts_once(tmp_path):
    engine = create_engine(f"sqlite:///{(tmp_path / 'batch.db').as_posix()}")
    event.listen(engine, "connect", set_sqlite_pragma)
    try:
        Base.metadata.create_all(engine)
        with Session(engine) as db:
            user = User(id=1, email="example@example.test", auth_user_id="concurrency-test")
            db.add(user)
            db.commit()
            manifest = ImportManifest(provider="csv", file_sha256="d" * 64, mapping={"name": 0}, delimiter=",", row_count=1)
            sid = start(db, user, manifest)["id"]
        barrier = Barrier(2)

        def send():
            with Session(engine) as db:
                user = db.get(User, 1)
                barrier.wait(timeout=5)
                return stage_batch(db, user, sid, 0, ImportBatch(rows=[{"name": "Example"}]))

        with ThreadPoolExecutor(max_workers=2) as pool:
            first, second = [task.result(timeout=15) for task in [pool.submit(send), pool.submit(send)]]
        assert first == second and first["receivedRows"] == 1
        with Session(engine) as db:
            assert db.query(NetworkImportBatch).count() == 1
    finally:
        engine.dispose()


@pytest.mark.parametrize("action", ["person", "source", "directory", "account"])
def test_directory_changes_invalidate_staged_contacts(db, seeded, action):
    from fastapi import HTTPException
    from src.jobify.network.service import delete_directory, delete_person

    alice, bob = seeded
    manifest = ImportManifest(provider="csv", file_sha256="d" * 64, mapping={"name": 0}, delimiter=",", row_count=1)
    batch = ImportBatch(rows=[{"name": "Example"}])
    sid = start(db, alice, manifest)["id"]
    other = start(db, bob, manifest)["id"]
    stage_batch(db, alice, sid, 0, batch)
    stage_batch(db, bob, other, 0, batch)
    if action == "person":
        delete_person(db, alice, 810002)
    elif action == "source":
        delete_source(db, alice, 810005)
    elif action == "directory":
        delete_directory(db, alice)
    else:
        purge_user(db, alice)
    assert db.get(NetworkImportBatch, (sid, 0)) is None
    assert db.get(NetworkImportBatch, (other, 0)) is not None
    if action != "account":
        with pytest.raises(HTTPException) as exc:
            stage_batch(db, alice, sid, 0, batch)
        assert exc.value.status_code == 404


def test_app_sqlite_engine_enforces_foreign_keys():
    if app_engine.dialect.name != "sqlite":
        pytest.skip("SQLite engine configuration")
    with app_engine.connect() as conn:
        assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1


@pytest.mark.asyncio
async def test_flag_and_authentication(app, monkeypatch, supabase_auth):
    async with client(app) as api:
        assert (await api.get(f"{PREFIX}/contacts")).status_code == 401
        monkeypatch.setattr(settings, "network_enabled", False)
        headers = supabase_auth.headers("alice", "alice@example.test")
        assert (await api.get(f"{PREFIX}/contacts", headers=headers)).status_code == 404


@pytest.mark.asyncio
async def test_source_filter_uses_surviving_owned_evidence(app, db, seeded, supabase_auth):
    alice, _ = seeded
    db.add(NetworkEvidence(user_id=alice.id, person_id=810002, source_id=810005, source_key="second",
                           name="Current Name", kind="connection"))
    db.commit()
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        url = f"{PREFIX}/contacts/search?pageSize=1"
        async def search(**filters):
            response = await api.post(url, headers=headers, json=filters)
            assert response.status_code == 200
            return response.json()

        assert (await search(source="linkedin"))["total"] == 2
        csv = await search(source="csv")
        assert csv["total"] == 1 and csv["items"][0]["id"] == 810002
        assert (await search(source="linkedin", search="current", company="Newest Employer"))["total"] == 1
        assert (await api.post(url, headers=headers, json={"source": "unknown"})).status_code == 422
        assert (await api.delete(f"{PREFIX}/sources/810005", headers=headers)).status_code == 204
        assert (await search(source="linkedin"))["total"] == 0
        assert (await search(source="csv"))["total"] == 1


@pytest.mark.asyncio
async def test_private_alias_lifecycle(app, db, seeded, supabase_auth):
    alice, bob = seeded
    for owner in (alice, bob):
        db.add(NetworkPerson(user_id=owner.id, name="Example Employee", company="Example Incorporated"))
    db.commit()
    alice_headers = supabase_auth.headers("alice", "alice@example.test")
    bob_headers = supabase_auth.headers("bob", "bob@example.test")
    url = f"{PREFIX}/company-aliases"
    pair = {"first": "Example Inc.", "second": "Example Incorporated"}
    async with client(app) as api:
        async def find(headers, **opts):
            response = await api.post(f"{PREFIX}/contacts/search", headers=headers,
                                      json={"company": pair["first"], "includeAliases": True, **opts})
            assert response.status_code == 200
            return response.json()

        assert (await api.post(url, json=pair)).status_code == 401
        assert (await api.post(url, headers=alice_headers, json={"first": " Corp", "second": "corp"})).status_code == 422
        saved = (await api.post(url, headers=alice_headers, json=pair)).json()
        alias_url = f"{url}/{saved['id']}"
        reversed_pair = {"first": pair["second"], "second": pair["first"].upper()}
        assert (await api.post(url, headers=alice_headers, json=reversed_pair)).json() == saved
        assert (await api.get(url, headers=alice_headers)).json()["items"] == [saved]
        assert (await api.get(url, headers=bob_headers)).json()["total"] == 0
        assert (await api.delete(alias_url, headers=bob_headers)).status_code == 404
        assert (await find(bob_headers))["total"] == 0
        assert (await find(alice_headers, includeAliases=False))["total"] == 0
        assert (await find(alice_headers))["items"][0]["companyAlias"]["kind"] == "personal"
        assert (await api.delete(alias_url, headers=alice_headers)).status_code == 204
        assert (await find(alice_headers))["total"] == 0
        await api.post(url, headers=alice_headers, json=pair)
        await api.post(url, headers=bob_headers, json=pair)
        assert (await api.delete(PREFIX, headers=alice_headers)).status_code == 204
        assert (await api.get(url, headers=alice_headers)).json()["total"] == 0
        assert (await find(bob_headers))["total"] == 1


@pytest.mark.asyncio
async def test_verified_company_aliases_are_optional_bidirectional_and_private(app, db, seeded, supabase_auth):
    alice, bob = seeded
    companies = ["IBM", "International Business Machines Corporation", "IBM India", "IBM Research"]
    for i, company in enumerate(companies):
        db.add(NetworkPerson(user_id=alice.id, name=f"Example {i}", company=company))
    db.add(NetworkPerson(user_id=bob.id, name="Other owner", company="IBM"))
    db.commit()
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        async def search(company, **extra):
            response = await api.post(f"{PREFIX}/contacts/search", headers=headers, json={"company": company, **extra})
            assert response.status_code == 200
            return response.json()

        assert (await search("ibm"))["total"] == 1
        for query, exact, alias in [(" ibm ", companies[0], companies[1]), (companies[1], companies[1], companies[0])]:
            data = await search(query, includeAliases=True)
            assert data["total"] == 2
            items = {row["company"]: row for row in data["items"]}
            assert "companyAlias" not in items[exact]
            assert items[alias]["companyAlias"]["sourceUrl"] == "https://www.ibm.com/legal/copyright-trademark"
        assert (await search("IBM India", includeAliases=True))["total"] == 1
        assert (await search("ibm", includeAliases=True, source="linkedin"))["total"] == 0


@pytest.mark.asyncio
async def test_catalog_domain_search_requires_unambiguous_active_evidence(app, db, seeded, supabase_auth):
    alice, bob = seeded
    company = "Newest Employer"
    db.add(NetworkPerson(user_id=bob.id, name="Another owner", company=company))
    def posting(source, website, employer=company, **kwargs):
        return Job(job_id=str(uuid4()), title="Engineer", company=employer, source=source,
                   company_website=website, **kwargs)

    db.add_all([
        posting("jsearch", "HTTPS://WWW.EXAMPLE.TEST/", url="https://apply.test"),
        posting("jobdataapi", "example.test", company.upper()),
        posting("jsearch", "example.test", "Former employer", expired_at=datetime(2025, 1, 1)),
        posting("manual", "untrusted.test"), posting("jsearch", "jobs.lever.co"),
    ])
    db.commit()
    headers = supabase_auth.headers("alice", alice.email)
    async with client(app) as api:
        async def search(domain, **extra):
            response = await api.post(f"{PREFIX}/contacts/search", headers=headers, json={"company": domain, **extra})
            assert response.status_code == 200
            return response.json()

        match = await search("HTTPS://WWW.Example.test:443/")
        assert match["total"] == 1
        evidence = match["items"][0]["companyDomain"]
        assert evidence["domain"] == "example.test"
        assert db.get(Job, int(evidence["jobId"])).company.casefold() == company.casefold()
        assert match["items"][0]["company"] == company
        for domain in (
            "apply.test", "untrusted.test", "jobs.lever.co", "example.test.evil.test", "https://[.test",
            "https://example.test:444/", "https://user@example.test/", "https://example.test/jobs",
        ):
            assert (await search(domain))["total"] == 0
        assert (await search("example.test", search="absent"))["total"] == 0
        conflict = posting("aidevboard", "http://example.test:80/", "Different employer")
        db.add(conflict)
        db.commit()
        assert (await search("example.test"))["total"] == 0

        expired = JobRecord(
            job_id=conflict.job_id, source=conflict.source, title=conflict.title, company=conflict.company,
            expired_at=datetime(2025, 2, 1),
        )
        assert store_jobs(db, [expired]) == 0
        assert (await search("example.test"))["total"] == 1


@pytest.mark.asyncio
async def test_contact_search_combines_filters_and_scopes_results(app, seeded, supabase_auth):
    headers = supabase_auth.headers("alice", "alice@example.test")
    url = f"{PREFIX}/contacts/search?pageSize=1"
    async with client(app) as api:
        result = await api.post(url, headers=headers, json={"search": "CURRENT   employer", "company": " newest EMPLOYER "})
        assert result.status_code == 200
        assert result.headers["Cache-Control"] == "no-store"
        assert result.json()["total"] == 1
        assert result.json()["items"][0]["id"] == 810002
        for filters in ({"search": "Bob"}, {"search": "%"}, {"company": "Newest"}, {"search": "_"}):
            assert (await api.post(url, headers=headers, json=filters)).json()["total"] == 0
        assert (await api.post(url, headers=headers, json={"search": "a" * 121})).status_code == 422
        assert (await api.post(url, headers=headers, json={"company": "Example\x00Labs"})).status_code == 422
        beyond_last = await api.post(f"{url}&page=9223372036854775807", headers=headers, json={"search": "Current"})
        assert beyond_last.status_code == 200
        assert beyond_last.json()["items"] == [] and beyond_last.json()["total"] == 1
        assert (await api.post(url, json={"search": "Current"})).status_code == 401


@pytest.mark.asyncio
async def test_contact_search_folds_unicode_in_all_fields(app, db, seeded, supabase_auth):
    person = db.get(NetworkPerson, 810002)
    person.name = "\u00c1lvaro Silva"
    person.company = "Caf\u00e9 Stra\u00dfe"
    person.title = "Ing\u00e9nieur"
    db.commit()

    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        url = f"{PREFIX}/contacts/search"
        response = await api.post(
            url, headers=headers, json={"search": "\u00e1LVARO ING\u00c9NIEUR", "company": "CAFE\u0301 STRASSE"},
        )
        assert response.status_code == 200
        assert [item["id"] for item in response.json()["items"]] == [810002]
        company_word = await api.post(url, headers=headers, json={"search": "cafe\u0301"})
        assert company_word.status_code == 200 and company_word.json()["total"] == 1


@pytest.mark.asyncio
async def test_alias_save_database_errors_omit_private_names(app, seeded, supabase_auth, monkeypatch, caplog):
    def failing_save(db, user, first, second):
        db.execute(
            sql_text("SELECT :first, :second FROM network_alias_missing_table"),
            {"first": first, "second": second},
        )

    monkeypatch.setattr(network_service, "save_alias", failing_save)
    names = {"first": "Synthetic Private Employer A", "second": "Synthetic Private Employer B"}
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        response = await api.post(f"{PREFIX}/company-aliases", headers=headers, json=names)

    assert response.status_code == 500
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json()["detail"] == "Could not save private alias"
    assert "Private company alias save failed" in caplog.text
    for name in names.values():
        assert name not in caplog.text and name not in response.text


@pytest.mark.asyncio
async def test_contact_search_database_errors_omit_private_filters(app, seeded, supabase_auth, monkeypatch, caplog):
    def failing_query(db, user, page, page_size, search, company, source, include_aliases, *filters, **options):
        db.execute(sql_text("SELECT :term FROM network_search_missing_table"), {"term": search})

    monkeypatch.setattr(network_service, "list_people", failing_query)
    marker = "synthetic-private-search"
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        response = await api.post(f"{PREFIX}/contacts/search", headers=headers, json={"search": marker})
    assert response.status_code == 500
    assert response.headers["Cache-Control"] == "no-store"
    assert "Saved contact search failed" in caplog.text
    assert marker not in caplog.text and marker not in response.text


@pytest.mark.asyncio
async def test_directory_is_scoped_and_not_cacheable(app, seeded, supabase_auth):
    async with client(app) as api:
        headers = supabase_auth.headers("alice", "alice@example.test")
        response = await api.get(f"{PREFIX}/contacts?pageSize=1", headers=headers)
        assert response.status_code == 200
        assert response.headers["Cache-Control"] == "no-store"
        assert response.json()["total"] == 2
        assert response.json()["items"][0]["id"] == 810002
        detail = await api.get(f"{PREFIX}/contacts/810002?pageSize=1", headers=headers)
        assert detail.headers["Cache-Control"] == "no-store"
        assert detail.json()["evidence"]["total"] == 2
        latest = detail.json()["evidence"]["items"][0]
        assert (latest["sourceId"], latest["sourceProvider"]) == (810005, "linkedin")
        assert latest["observedAt"] == "2026-11-02T00:00:00Z"
        assert latest["importedAt"].endswith("Z")
        second_page = (await api.get(f"{PREFIX}/contacts/810002?page=2&pageSize=1", headers=headers)).json()
        assert second_page["evidence"]["items"][0]["sourceProvider"] == "csv"
        sources = await api.get(f"{PREFIX}/sources", headers=headers)
        assert {source["id"] for source in sources.json()["items"]} == {810005, 810006}
        assert (await api.get(f"{PREFIX}/contacts/810004", headers=headers)).status_code == 404
        assert (await api.delete(f"{PREFIX}/contacts/810004", headers=headers)).status_code == 404
        assert (await api.delete(f"{PREFIX}/sources/810007", headers=headers)).status_code == 404


@pytest.mark.asyncio
async def test_source_deletion_rebuilds_projection_and_clears_supported_key(app, db, seeded, supabase_auth):
    async with client(app) as api:
        headers = supabase_auth.headers("alice", "alice@example.test")
        response = await api.delete(f"{PREFIX}/sources/810005", headers=headers)
        assert response.status_code == 204
        assert response.headers["Cache-Control"] == "no-store"
        detail = (await api.get(f"{PREFIX}/contacts/810002", headers=headers)).json()
        assert detail["name"] == "Previous Name"
        assert detail["company"] == "Earlier Employer"
        assert detail["title"] == "Engineer"
        assert detail["evidence"]["total"] == 1
        assert detail["evidence"]["items"][0]["sourceProvider"] == "csv"
        assert (await api.get(f"{PREFIX}/contacts/810003", headers=headers)).status_code == 404
        assert db.get(NetworkIdentity, 810012) is None
        assert db.get(NetworkIdentity, 810013) is not None


@pytest.mark.asyncio
async def test_sources_report_how_many_people_each_import_holds_for_the_owner_only(app, db, seeded, supabase_auth):
    alice, _ = seeded
    # the same person seen twice in one import still counts once
    db.add(NetworkEvidence(user_id=alice.id, person_id=810002, source_id=810005, source_key="alice-again",
                           name="Current Name", kind="connection"))
    db.commit()
    async with client(app) as api:
        mine = supabase_auth.headers("alice", "alice@example.test")
        listed = (await api.get(f"{PREFIX}/sources", headers=mine)).json()
        by_provider = {item["provider"]: item for item in listed["items"]}
        assert listed["total"] == 2
        assert by_provider["linkedin"]["contacts"] == 2 and by_provider["csv"]["contacts"] == 1
        assert {"id", "provider", "createdAt", "contacts"} == set(by_provider["csv"])
        bobs = (await api.get(f"{PREFIX}/sources", headers=supabase_auth.headers("bob", "bob@example.test"))).json()
        assert [(item["id"], item["contacts"]) for item in bobs["items"]] == [(810007, 1)]
        assert (await api.delete(f"{PREFIX}/sources/810005", headers=mine)).status_code == 204
        after = (await api.get(f"{PREFIX}/sources", headers=mine)).json()
        assert [(item["provider"], item["contacts"]) for item in after["items"]] == [("csv", 1)]


@pytest.mark.asyncio
async def test_referral_context_resolves_employer_on_the_server_and_hides_other_users_applications(app, db, seeded, supabase_auth):
    alice, bob = seeded
    job = Job(job_id="ctx-1", title="Staff Engineer", company="Acme Robotics", url="https://jobs.example.test/1")
    odd = Job(job_id="ctx-2", title="Analyst", company="Beta", url="javascript:alert(1)")
    db.add_all([job, odd])
    db.flush()
    mine = Application(user_id=alice.id, job_id=job.id, company="Acme (my note)", position="Staff Engineer II")
    manual = Application(user_id=alice.id, company="Gamma Ltd", position="Designer")
    theirs = Application(user_id=bob.id, job_id=job.id, company="Bob Secret Co", position="Secret Role")
    db.add_all([mine, manual, theirs])
    db.commit()
    before = db.query(Application).count()
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        get = lambda **query: api.get(f"{PREFIX}/context", headers=headers, params=query)
        by_job = await get(jobId=job.id)
        assert by_job.status_code == 200 and by_job.headers["Cache-Control"] == "no-store"
        assert by_job.json() == {"company": "Acme Robotics", "title": "Staff Engineer",
                                 "url": "https://jobs.example.test/1", "jobId": job.id, "applicationId": None}
        by_app = (await get(applicationId=mine.id)).json()
        assert (by_app["company"], by_app["title"], by_app["jobId"], by_app["applicationId"]) ==             ("Acme (my note)", "Staff Engineer II", job.id, mine.id)            # her own wording wins, the link comes from the job
        assert (await get(applicationId=manual.id)).json() == {
            "company": "Gamma Ltd", "title": "Designer", "url": "", "jobId": None, "applicationId": manual.id}
        assert (await get(jobId=odd.id)).json()["url"] == ""                    # only web links are ever returned
        # another user's application looks exactly like one that does not exist, and leaks nothing
        stranger, missing = await get(applicationId=theirs.id), await get(applicationId=999999)
        assert stranger.status_code == missing.status_code == 404
        assert stranger.json()["error"]["code"] == missing.json()["error"]["code"]
        assert stranger.json()["error"]["message"] == missing.json()["error"]["message"]
        assert "Bob Secret" not in stranger.text
        assert (await get(jobId=999999)).status_code == 404
        # exactly one of the two ids, and only sane ones
        for query in ({}, {"jobId": job.id, "applicationId": mine.id}, {"jobId": 0}, {"jobId": "x"}, {"jobId": 2**31}):
            assert (await get(**query)).status_code == 422, query
        assert (await api.get(f"{PREFIX}/context", params={"jobId": job.id})).status_code == 401
    assert db.query(Application).count() == before                              # a read: nothing was created or changed
    db.refresh(mine)
    assert (mine.company, mine.position, mine.user_id) == ("Acme (my note)", "Staff Engineer II", alice.id)


@pytest.mark.asyncio
async def test_contact_and_directory_deletes_preserve_other_users(app, db, seeded, supabase_auth):
    async with client(app) as api:
        headers = supabase_auth.headers("alice", "alice@example.test")
        assert (await api.delete(f"{PREFIX}/contacts/810002", headers=headers)).status_code == 204
        assert db.get(NetworkEvidence, 810008) is None
        assert db.get(NetworkIdentity, 810012) is None
        assert db.get(NetworkSource, 810005) is not None
        assert (await api.delete(PREFIX, headers=headers)).status_code == 204
        assert (await api.delete(PREFIX, headers=headers)).status_code == 204
        assert (await api.get(f"{PREFIX}/contacts", headers=headers)).json()["total"] == 0
        assert (await api.get(f"{PREFIX}/sources", headers=headers)).json()["total"] == 0
        assert db.get(NetworkIdentity, 810013) is not None


@pytest.mark.parametrize("person_id,source_id", [(810004, 810005), (810002, 810007)])
def test_database_rejects_cross_owner_evidence(db, seeded, person_id, source_id):
    alice, _ = seeded
    db.add(NetworkEvidence(user_id=alice.id, person_id=person_id, source_id=source_id,
                           source_key="bad", kind="imported", name="Invalid"))
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()


def test_database_rejects_cross_owner_identity(db, seeded):
    alice, _ = seeded
    db.add(NetworkIdentity(user_id=alice.id, evidence_id=810011, kind="linkedin_url", value="invalid"))
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()


def test_account_purge_does_not_confuse_composite_fk_with_other_users_person_id(db, seeded):
    alice, bob = seeded
    purge_user(db, alice)
    assert db.get(User, 810001) is None
    assert db.get(NetworkPerson, bob.id) is None
    assert db.get(NetworkSource, 810005) is None
    assert db.get(NetworkEvidence, 810008) is None
    assert db.get(NetworkIdentity, 810012) is None
    assert db.get(NetworkPerson, 810004) is not None
    assert db.get(NetworkEvidence, 810011) is not None
    assert db.get(NetworkIdentity, 810013) is not None


def test_purge_locks_user_before_any_delete(db, seeded):
    alice, _ = seeded
    db.refresh(alice)
    statements = []

    def record(state):
        statements.append(str(state.statement.compile(dialect=postgresql.dialect())))

    event.listen(db, "do_orm_execute", record)
    try:
        purge_user(db, alice)
    finally:
        event.remove(db, "do_orm_execute", record)
    first_delete = next(i for i, statement in enumerate(statements) if statement.startswith("DELETE"))
    assert any("FROM users" in statement and "FOR UPDATE" in statement for statement in statements[:first_delete])


@pytest.mark.parametrize("matching_title", [None, "Senior Engineer"])
def test_source_deletion_keeps_title_tied_to_selected_employer(db, seeded, matching_title):
    alice, _ = seeded
    db.add(NetworkEvidence(user_id=alice.id, person_id=810002, source_id=810006, source_key="new-employer",
                           kind="imported", name="Previous Name", company="Another Employer",
                           observed_at=datetime(2026, 11, 4)))
    if matching_title:
        db.add(NetworkEvidence(user_id=alice.id, person_id=810002, source_id=810006, source_key="matching-title",
                               kind="imported", name="Previous Name", company=" another employer ",
                               title=matching_title, observed_at=datetime(2026, 11, 3)))
    db.commit()

    delete_source(db, alice, 810005)

    person = db.get(NetworkPerson, 810002)
    assert person.company == "Another Employer"
    assert person.title == matching_title


@pytest.mark.asyncio
async def test_authoritative_preview_and_incomplete_batches(app, db, seeded, supabase_auth):
    alice = supabase_auth.headers("alice", "alice@example.test")
    bob = supabase_auth.headers("bob", "bob@example.test")
    manifest = {
        "provider": "csv",
        "file_sha256": "e" * 64,
        "mapping": {"name": 0, "title": 1, "linkedin": 2},
        "delimiter": ",",
        "row_count": 3,
    }
    async with client(app) as api:
        url = f"{PREFIX}/imports"
        sid = (await api.post(url, headers=alice, json=manifest)).json()["id"]
        session = f"{url}/{sid}"

        # Bob cannot access Alice's session preview or commit
        assert (await api.post(f"{session}/preview", headers=bob)).status_code == 404
        confirmation = {"previewVersion": "0" * 64}
        assert (await api.post(f"{session}/commit", headers=bob, json=confirmation)).status_code == 404

        # Cannot preview or commit before all batches are uploaded
        assert (await api.post(f"{session}/preview", headers=alice)).status_code == 409
        assert (await api.post(f"{session}/commit", headers=alice, json=confirmation)).status_code == 409

        # Upload batch 0 with 2 rows and batch 1 with 1 row
        b0 = {"rows": [
            {"name": "Charlie Bucket", "title": "Inventor", "linkedin": "https://www.linkedin.com/in/charlie-bucket"},
            {"name": "Current Name", "title": "Lead", "linkedin": "https://www.linkedin.com/in/sample-alice"},
        ]}
        b1 = {"rows": [
            {"name": "N" * 256, "title": "Oversized Name", "linkedin": ""},
        ]}
        assert (await api.put(f"{session}/batches/0", headers=alice, json=b0)).status_code == 200
        assert (await api.put(f"{session}/batches/1", headers=alice, json=b1)).status_code == 200

        # Authoritative preview
        response = await api.post(f"{session}/preview", headers=alice)
        assert response.status_code == 200
        preview = response.json()
        assert preview["totalRows"] == 3
        assert preview["validRows"] == 2
        assert preview["invalidRows"] == 1
        assert preview["newContacts"] == 1
        assert preview["existingMatches"] == 1
        assert preview["duplicatesInFile"] == 0
        assert preview["previewVersion"]
        assert len(preview["previewVersion"]) == 64

        # Verify DB is not modified by preview
        assert db.query(NetworkPerson).filter_by(user_id=810001).count() == 2


@pytest.mark.asyncio
async def test_atomic_commit_resolves_identities_and_cleans_staging(app, db, seeded, supabase_auth):
    alice = supabase_auth.headers("alice", "alice@example.test")
    manifest = {
        "provider": "csv",
        "file_sha256": "f" * 64,
        "mapping": {"name": 0, "title": 1, "linkedin": 2, "company": 3},
        "delimiter": ",",
        "row_count": 3,
    }
    async with client(app) as api:
        url = f"{PREFIX}/imports"
        sid = (await api.post(url, headers=alice, json=manifest)).json()["id"]
        session = f"{url}/{sid}"

        b0 = {"rows": [
            {"name": "Charlie Bucket", "title": "Inventor", "company": "", "linkedin": "https://www.linkedin.com/in/charlie-bucket"},
            {"name": "Current Name", "title": "Lead", "company": "Different Employer", "linkedin": "https://www.linkedin.com/in/sample-alice"},
        ]}
        b1 = {"rows": [
            {"name": "", "title": "Missing Name", "company": "", "linkedin": ""},
        ]}
        await api.put(f"{session}/batches/0", headers=alice, json=b0)
        await api.put(f"{session}/batches/1", headers=alice, json=b1)

        preview = (await api.post(f"{session}/preview", headers=alice)).json()
        valid_version = preview["previewVersion"]
        assert (await api.post(f"{session}/commit", headers=alice)).status_code == 422

        # Wrong preview version returns 409
        bad = await api.post(f"{session}/commit", headers=alice, json={"previewVersion": "0" * 64})
        assert bad.status_code == 409

        # Successful commit
        res = await api.post(f"{session}/commit", headers=alice, json={"previewVersion": valid_version})
        assert res.status_code == 200
        commit_data = res.json()
        assert commit_data["ok"] is True
        assert commit_data["created"] == 1
        assert commit_data["matched"] == 1
        assert commit_data["skipped"] == 0
        assert commit_data["invalid"] == 1
        assert commit_data["total"] == 3
        assert commit_data["created"] + commit_data["matched"] + commit_data["skipped"] + commit_data["invalid"] == commit_data["total"]

        # A fresh ORM read gets the same receipt and another owner cannot replay it.
        db.expire_all()
        repeat = await api.post(f"{session}/commit", headers=alice, json={"previewVersion": valid_version})
        assert repeat.status_code == 200
        assert repeat.json() == commit_data
        bob = supabase_auth.headers("bob", "bob@example.test")
        assert (await api.post(f"{session}/commit", headers=bob, json={"previewVersion": valid_version})).status_code == 404

        # Session and staged batches are deleted
        assert db.get(NetworkImportSession, sid) is None
        assert db.query(NetworkImportBatch).filter_by(session_id=sid).count() == 0

        # Alice's contacts increased from 2 to 3
        people = db.query(NetworkPerson).filter_by(user_id=810001).all()
        assert len(people) == 3
        charlie = next((p for p in people if p.name == "Charlie Bucket"), None)
        assert charlie is not None
        assert charlie.title == "Inventor"
        matched = db.get(NetworkPerson, 810002)
        assert (matched.company, matched.title) == ("Newest Employer", None)

        # Evidence was created and linked to the source
        evidences = db.query(NetworkEvidence).filter_by(user_id=810001, source_id=commit_data["sourceId"]).all()
        assert len(evidences) == 2  # 2 valid rows
        charlie_ev = next(e for e in evidences if e.person_id == charlie.id)
        assert charlie_ev.kind == "imported"
        assert charlie_ev.profile_url == "https://www.linkedin.com/in/charlie-bucket"

        # Identity was inserted for Charlie
        identity = db.query(NetworkIdentity).filter_by(user_id=810001, evidence_id=charlie_ev.id).one()
        assert identity.kind == "linkedin_url"
        assert identity.value == "https://www.linkedin.com/in/charlie-bucket"
        assert (await api.delete(f"{PREFIX}/sources/{commit_data['sourceId']}", headers=alice)).status_code == 204
        retry = await api.post(f"{session}/commit", headers=alice, json={"previewVersion": valid_version})
        assert retry.status_code == 404


@pytest.mark.asyncio
async def test_commit_deduplicates_within_file_and_never_merges_without_identity(app, db, seeded, supabase_auth):
    alice = supabase_auth.headers("alice", "alice@example.test")
    manifest = {
        "provider": "linkedin",
        "file_sha256": "0" * 64,
        "mapping": {"name": 0, "company": 1, "linkedin": 2},
        "delimiter": ",",
        "row_count": 6,
    }
    async with client(app) as api:
        url = f"{PREFIX}/imports"
        sid = (await api.post(url, headers=alice, json=manifest)).json()["id"]
        session = f"{url}/{sid}"

        batch = {"rows": [
            {"name": "Same Person", "company": "Co A", "linkedin": "https://www.linkedin.com/in/same-person"},
            {"name": "Same Person Update", "company": "Co B", "linkedin": "https://www.linkedin.com/in/same%2Dperson"},
            {"name": "No Identity John", "company": "Co C", "linkedin": ""},
            {"name": "No Identity John", "company": "Co C", "linkedin": ""},
        ]}
        batch["rows"].append(
            {"name": "Existing Contact", "company": "Co D", "linkedin": "https://www.linkedin.com/in/sample-alice"},
        )
        assert (await api.put(f"{session}/batches/0", headers=alice, json=batch)).status_code == 200
        assert (await api.put(f"{session}/batches/1", headers=alice, json={"rows": [
            {"name": "Duplicate Existing", "company": "Co E", "linkedin": "https://www.linkedin.com/in/sample%2Dalice"},
        ]})).status_code == 200

        preview = (await api.post(f"{session}/preview", headers=alice)).json()
        assert preview["totalRows"] == 6
        assert preview["validRows"] == 6
        assert preview["invalidRows"] == 0
        assert preview["newContacts"] == 3  # 1 for same-person + 2 distinct for no-identity rows
        assert preview["duplicatesInFile"] == 2
        assert preview["existingMatches"] == 1

        res = await api.post(f"{session}/commit", headers=alice, json={"previewVersion": preview["previewVersion"]})
        assert res.status_code == 200
        data = res.json()
        assert data["created"] == 3
        assert data["skipped"] == 2
        assert data["matched"] == 1
        assert data["invalid"] == 0
        assert data["total"] == 6
        assert data["issues"] == [
            {"row": 2, "reason": "duplicate_in_file"},
            {"row": 6, "reason": "duplicate_in_file"},
        ]

        evidence = db.query(NetworkEvidence).filter_by(user_id=810001, source_id=data["sourceId"]).all()
        assert {row.source_key for row in evidence} == {"1", "3", "4", "5"}
        assert all(row.kind == "connection" for row in evidence)
        evidence_ids = [row.id for row in evidence]
        claims = db.query(NetworkIdentity).filter(NetworkIdentity.evidence_id.in_(evidence_ids)).all()
        assert sorted(claim.value for claim in claims) == [
            "https://www.linkedin.com/in/same-person",
            "https://www.linkedin.com/in/sample-alice",
        ]


@pytest.mark.asyncio
async def test_import_reports_conflicted_and_invalid_rows_without_contact_data(app, db, seeded, supabase_auth):
    profile = "https://www.linkedin.com/in/%73ample-alice"
    saved_alias = "https://www.linkedin.com/in/sample%2Dalice"
    db.add(NetworkIdentity(user_id=810001, evidence_id=810010, kind="linkedin_url", value=saved_alias))
    db.commit()
    headers = supabase_auth.headers("alice", "alice@example.test")
    manifest = {"provider": "csv", "file_sha256": "1" * 64, "mapping": {"name": 0, "linkedin": 1},
                "delimiter": ",", "row_count": 3}
    async with client(app) as api:
        url = f"{PREFIX}/imports"
        sid = (await api.post(url, headers=headers, json=manifest)).json()["id"]
        session = f"{url}/{sid}"
        assert (await api.put(f"{session}/batches/0", headers=headers, json={"rows": [
            {"name": "Private conflict example", "linkedin": profile},
            {"name": "", "linkedin": ""},
            {"name": "Unrelated new contact", "linkedin": ""},
        ]})).status_code == 200
        preview = (await api.post(f"{session}/preview", headers=headers)).json()
        assert (preview["conflictingRows"], preview["invalidRows"], preview["newContacts"]) == (1, 1, 1)
        if db.get_bind().dialect.name == "postgresql":
            db.execute(sql_text("SET LOCAL TIME ZONE 'Asia/Kolkata'"))
        before_commit = datetime.now(UTC)
        response = await api.post(f"{session}/commit", headers=headers,
                                  json={"previewVersion": preview["previewVersion"]})
        assert response.status_code == 200
        result = response.json()
        assert (result["created"], result["matched"], result["skipped"], result["invalid"], result["total"]) == (1, 0, 1, 1, 3)
        assert result["importedAt"].endswith("Z")
        imported_at = datetime.fromisoformat(result["importedAt"])
        assert before_commit <= imported_at <= datetime.now(UTC)
        assert result["issues"] == [{"row": 1, "reason": "identity_conflict"}, {"row": 2, "reason": "missing_name"}]
        assert "Private conflict example" not in response.text and profile not in response.text
        evidence = db.query(NetworkEvidence).filter_by(source_id=result["sourceId"]).one()
        assert evidence.imported_at == imported_at.replace(tzinfo=None)


@pytest.mark.asyncio
async def test_the_contact_cap_is_shown_in_the_preview_and_enforced_at_commit(app, db, seeded, supabase_auth, monkeypatch):
    headers = supabase_auth.headers("alice", "alice@example.test")
    monkeypatch.setattr(settings, "network_max_contacts", 3)                  # Alice already has 2 saved contacts
    manifest = {"provider": "csv", "file_sha256": "9" * 64, "mapping": {"name": 0}, "delimiter": ",", "row_count": 2}
    async with client(app) as api:
        sid = (await api.post(f"{PREFIX}/imports", headers=headers, json=manifest)).json()["id"]
        await api.put(f"{PREFIX}/imports/{sid}/batches/0", headers=headers, json={"rows": [{"name": "New One"}, {"name": "New Two"}]})
        preview = (await api.post(f"{PREFIX}/imports/{sid}/preview", headers=headers)).json()
        assert (preview["savedContacts"], preview["contactLimit"], preview["overLimit"]) == (2, 3, True)
        refused = await api.post(f"{PREFIX}/imports/{sid}/commit", headers=headers, json={"previewVersion": preview["previewVersion"]})
        assert refused.status_code == 409 and "past 3 saved contacts" in refused.json()["error"]["message"]
        assert (await api.get(f"{PREFIX}/contacts", headers=headers)).json()["total"] == 2          # nothing was written
        monkeypatch.setattr(settings, "network_max_contacts", 4)
        again = (await api.post(f"{PREFIX}/imports/{sid}/preview", headers=headers)).json()
        assert again["overLimit"] is False
        done = await api.post(f"{PREFIX}/imports/{sid}/commit", headers=headers, json={"previewVersion": again["previewVersion"]})
        assert done.status_code == 200 and done.json()["created"] == 2


@pytest.mark.parametrize("provider", ["google", "outlook", "vcard"])
@pytest.mark.asyncio
async def test_contact_export_presets_use_the_same_checks_commit_and_delete(app, db, seeded, supabase_auth, provider):
    headers = supabase_auth.headers("alice", "alice@example.test")
    manifest = {"provider": provider, "file_sha256": "7" * 64, "mapping": {"firstName": 0, "lastName": 1, "company": 2, "email": 3},
                "delimiter": ",", "row_count": 1}
    async with client(app) as api:
        sid = (await api.post(f"{PREFIX}/imports", headers=headers, json=manifest)).json()["id"]
        bad = await api.put(f"{PREFIX}/imports/{sid}/batches/0", headers=headers, json={"rows": [{"firstName": "A", "phone": "1"}]})
        assert bad.status_code == 422                                          # unmapped or unknown fields refused as before
        await api.put(f"{PREFIX}/imports/{sid}/batches/0", headers=headers,
                      json={"rows": [{"firstName": "Preset", "lastName": "Person", "company": "Acme", "email": "p@example.test"}]})
        version = (await api.post(f"{PREFIX}/imports/{sid}/preview", headers=headers)).json()["previewVersion"]
        result = (await api.post(f"{PREFIX}/imports/{sid}/commit", headers=headers, json={"previewVersion": version})).json()
        assert result["created"] == 1
        source = next(s for s in (await api.get(f"{PREFIX}/sources", headers=headers)).json()["items"] if s["id"] == result["sourceId"])
        assert source["provider"] == provider and source["contacts"] == 1
        found = (await api.post(f"{PREFIX}/contacts/search", headers=headers, json={"source": provider})).json()
        assert [p["name"] for p in found["items"]] == ["Preset Person"]
        evidence = db.query(NetworkEvidence).filter_by(source_id=result["sourceId"]).one()
        assert evidence.kind == "imported" and not hasattr(evidence, "email")    # the email column is still never saved
        assert (await api.delete(f"{PREFIX}/sources/{result['sourceId']}", headers=headers)).status_code == 204
        assert (await api.post(f"{PREFIX}/contacts/search", headers=headers, json={"search": "Preset"})).json()["total"] == 0
        assert (await api.post(f"{PREFIX}/imports", headers=headers, json={**manifest, "provider": "facebook"})).status_code == 422


def test_large_imports_refresh_planner_statistics_mid_commit_and_after(db, seeded, monkeypatch):
    from src.jobify.network import import_sessions as sessions
    alice, _ = seeded
    calls = []
    monkeypatch.setattr(sessions, "_refresh_statistics", lambda session: calls.append(session is db))
    rows = 2500
    manifest = ImportManifest(provider="csv", file_sha256="5" * 64, delimiter=",", row_count=rows, mapping={"name": 0}, generation=0)
    sid = start(db, alice, manifest)["id"]
    for index, offset in enumerate(range(0, rows, 1000)):
        stage_batch(db, alice, sid, index, ImportBatch(rows=[{"name": f"Stats Person {n}"} for n in range(offset, min(offset + 1000, rows))]))
    version = sessions.compute_preview(db, alice, sid)["previewVersion"]
    assert sessions.commit_import(db, alice, sid, version)["created"] == rows
    assert calls == [True, True]                     # once after the first chunk, once after committing


def test_the_statistics_refresh_is_a_no_op_off_postgresql_and_never_raises(db, monkeypatch):
    from src.jobify.network import import_sessions as sessions
    sessions._refresh_statistics(db)                 # SQLite: nothing to do
    class Bind:
        class dialect:
            name = "postgresql"
    monkeypatch.setattr(db, "get_bind", lambda *a, **k: Bind())
    monkeypatch.setattr(db, "execute", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("must be owner")))
    sessions._refresh_statistics(db)                 # a refused ANALYZE is logged and swallowed
