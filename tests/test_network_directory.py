"""Network storage and auth regressions. No uploads or external services."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from threading import Barrier
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from src.api.customer_app import create_app
from src.core.auth.account_deletion import purge_user
from src.core.config import settings
from src.core.database import engine as app_engine
from src.core.database import get_db, set_sqlite_pragma
from src.core.models import Base, NetworkEvidence, NetworkIdentity, NetworkPerson, NetworkSource, User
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
async def test_directory_is_scoped_and_not_cacheable(app, seeded, supabase_auth):
    async with client(app) as api:
        headers = supabase_auth.headers("alice", "alice@example.test")
        response = await api.get(f"{PREFIX}/contacts?pageSize=1", headers=headers)
        assert response.status_code == 200
        assert response.headers["Cache-Control"] == "no-store"
        assert response.json()["total"] == 2
        assert response.json()["items"][0]["id"] == 810002
        detail = await api.get(f"{PREFIX}/contacts/810002?pageSize=1", headers=headers)
        assert detail.json()["evidence"]["total"] == 2
        assert detail.json()["evidence"]["items"][0]["sourceId"] == 810005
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
        assert (await api.get(f"{PREFIX}/contacts/810003", headers=headers)).status_code == 404
        assert db.get(NetworkIdentity, 810012) is None
        assert db.get(NetworkIdentity, 810013) is not None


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
