"""RAG assistant: isolation between users, what is never indexed, cited-or-silent answers, rate limits, and the API.

A deterministic fake embedder (hashed bag-of-words) stands in for the model server, so these run offline.
"""

import hashlib
import json
import math
import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.config import settings
from src.database import get_db
from src.jobify.services.rag import answer, indexer, store
from src.jobify.services.rag import embeddings as emb
from src.jobify.services.rag.chunking import chunk_text
from src.models import (Application, Base, CompanyFounder, Job, PortfolioCompany, RagChunk, RagQuery, ResumeProfile,
                        User, VCFirm)

DIM = 2048          # large enough that unrelated words almost never share a bucket


def fake_vec(text: str) -> list[float]:
    v = [0.0] * DIM
    for w in re.findall(r"[a-z0-9]+", text.lower()):
        v[int(hashlib.md5(w.encode()).hexdigest(), 16) % DIM] += 1.0
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


def fake_docs(texts):
    return [fake_vec(t) for t in texts]


def fake_query(q):
    return fake_vec(q)


@pytest.fixture(autouse=True)
def offline_models(monkeypatch):
    monkeypatch.setattr(emb, "embed_documents", fake_docs)
    monkeypatch.setattr(emb, "embed_query", fake_query)
    monkeypatch.setattr(settings, "rag_min_score", 0.1)


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    s = sessionmaker(bind=engine)()
    yield s
    s.close()
    engine.dispose()


def user(db, n):
    u = User(email=f"u{n}@example.com", hashed_password="x", credits_balance=50, is_active=True)
    db.add(u)
    db.commit()
    return u


def add_profile(db, u, summary, company="Acme"):
    data = {"basics": {"name": "N", "headline": "Engineer", "summary": summary, "email": f"private{u.id}@example.com",
                       "phone": "+15551230000"},
            "skills": [{"id": "s1", "name": "Python"}],
            "experience": [{"id": "e1", "role": "Backend Engineer", "company": company, "bullets": [summary]}]}
    db.add(ResumeProfile(user_id=u.id, data=json.dumps(data)))
    db.commit()


def hits(db, u, q, scope="all", min_score=0.0):
    return store.search(db, u, fake_query(q), scope=scope, min_score=min_score)


# --- chunking ---------------------------------------------------------------------------------------

def test_chunking_packs_paragraphs_and_caps_pieces():
    assert chunk_text("") == []
    pieces = chunk_text("para one\n\npara two\n\n" + "x" * 2000, max_chars=100)
    assert all(len(p) <= 100 for p in pieces) and len(pieces) <= 6


# --- isolation (the part that must never regress) ---------------------------------------------------

def test_a_user_never_retrieves_another_users_private_chunks(db):
    a, b = user(db, 1), user(db, 2)
    add_profile(db, a, "I led the zebra migration at Quartz Labs")
    add_profile(db, b, "I built ferret analytics for Nimbus")
    indexer.index_user(db, a)
    indexer.index_user(db, b)
    for scope in ("all", "me"):
        got_a = hits(db, a, "zebra migration ferret analytics", scope)
        got_b = hits(db, b, "zebra migration ferret analytics", scope)
        assert got_a and got_b
        assert all("ferret" not in h.content.lower() and "nimbus" not in h.content.lower() for h in got_a)
        assert all("zebra" not in h.content.lower() and "quartz" not in h.content.lower() for h in got_b)
    assert all(h.scope == "user" for h in hits(db, a, "zebra", "me"))


def test_catalog_is_visible_to_everyone_and_me_scope_excludes_it(db):
    a, b = user(db, 1), user(db, 2)
    db.add(Job(job_id="j1", title="Rust Engineer", company="Orbit", description="Build rust services for orbit fleets"))
    db.commit()
    indexer.index_catalog(db, jobs=10, companies=0)
    add_profile(db, a, "python work")
    indexer.index_user(db, a)
    assert any(h.source_type == "job" for h in hits(db, a, "rust orbit", "all"))
    assert any(h.source_type == "job" for h in hits(db, b, "rust orbit", "catalog"))
    assert not any(h.source_type == "job" for h in hits(db, a, "rust orbit", "me"))
    assert not any(h.scope == "user" for h in hits(db, b, "python work", "all"))


def test_search_and_user_writes_require_a_real_user(db):
    with pytest.raises(TypeError):
        store.search(db, None, fake_query("anything"))
    with pytest.raises(TypeError):
        store.upsert_sources(db, "user", None, [store.Source("profile", "x", "t", ["p"])], embed=fake_docs)


def test_database_refuses_rows_that_mix_scopes(db):
    u = user(db, 1)
    for scope, uid in (("user", None), ("catalog", u.id), ("other", None)):
        db.add(RagChunk(scope=scope, user_id=uid, source_type="job", source_id="1", content="c", content_hash="h"))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_deleting_one_users_chunks_leaves_everyone_elses_alone(db):
    a, b = user(db, 1), user(db, 2)
    add_profile(db, a, "something private")
    add_profile(db, b, "something else")
    indexer.index_user(db, a)
    indexer.index_user(db, b)
    kept = store.count(db, "user", b)
    assert store.count(db, "user", a) > 0 and kept > 0
    store.delete_user_chunks(db, a)
    assert store.count(db, "user", a) == 0 and store.count(db, "user", b) == kept


# --- what is never indexed ---------------------------------------------------------------------------

def test_founder_emails_bios_and_application_notes_and_contact_lines_are_never_indexed(db):
    u = user(db, 1)
    firm = VCFirm(name="Fund", slug="fund")
    db.add(firm)
    db.flush()
    co = PortfolioCompany(vc_firm_id=firm.id, name="Lattice", slug="lattice", description="Payments for small businesses")
    db.add(co)
    db.flush()
    db.add(CompanyFounder(company_id=co.id, full_name="Asha Menon", title="Founder/CEO", email="asha@lattice.example",
                          bio="Secret personal bio about hobbies", linkedin_url="https://linkedin.com/in/asha"))
    db.add(Application(user_id=u.id, company="Lattice", position="Engineer", kanban_stage="interview",
                       notes="HR said salary is flexible, call 555-0101", source="manual"))
    add_profile(db, u, "Worked on payments")
    db.commit()
    indexer.index_catalog(db, jobs=0, companies=10)
    indexer.index_user(db, u)
    blob = " ".join(r.content + r.title + r.meta for r in db.query(RagChunk).all()).lower()
    assert "asha menon" in blob and "founder/ceo" in blob                      # names and roles are fine
    for secret in ("asha@lattice.example", "secret personal bio", "linkedin.com/in/asha", "salary is flexible",
                   "555-0101", "private1@example.com", "+15551230000"):
        assert secret not in blob


# --- indexing behaviour ------------------------------------------------------------------------------

def test_unchanged_sources_cost_nothing_and_changes_are_reindexed_and_removed_ones_pruned(db):
    u = user(db, 1)
    add_profile(db, u, "first version")
    calls = []

    def counting(texts):
        calls.append(len(texts))
        return fake_docs(texts)

    first = indexer.index_user(db, u, embed=counting)
    n = len(calls)
    assert first["indexed"] > 0 and n > 0
    again = indexer.index_user(db, u, embed=counting)
    assert again["indexed"] == 0 and again["unchanged"] > 0 and len(calls) == n          # no model call
    row = db.query(ResumeProfile).one()
    row.data = row.data.replace("first version", "second version")
    db.commit()
    assert indexer.index_user(db, u, embed=counting)["indexed"] > 0
    db.add(Application(user_id=u.id, company="Zed", position="Dev", kanban_stage="applied"))
    db.commit()
    indexer.index_user(db, u, embed=counting)
    assert store.count(db, "user", u) >= 3
    db.query(Application).delete()
    db.commit()
    assert indexer.index_user(db, u, embed=counting)["removed"] >= 1
    assert not db.query(RagChunk).filter(RagChunk.source_type == "application").count()


# --- answers ----------------------------------------------------------------------------------------

def seeded(db):
    u = user(db, 1)
    add_profile(db, u, "I led the zebra migration at Quartz Labs")
    indexer.index_user(db, u)
    return u


def test_no_relevant_passages_means_the_model_is_not_called(db):
    u = seeded(db)

    def boom(_m):
        raise AssertionError("model must not be called")

    out = answer.ask(db, u, "tell me about quantum gardening", "me", complete=boom)
    assert out["answered"] is False and out["answer"] == answer.NO_ANSWER and out["sources"] == []


def test_a_cited_answer_returns_only_the_sources_it_cites(db):
    u = seeded(db)
    seen = {}

    def model(messages):
        seen["prompt"] = messages[1]["content"]
        return "You led the zebra migration at Quartz Labs [1]."

    out = answer.ask(db, u, "what did I lead zebra migration", "me", complete=model)
    assert out["answered"] and [s["n"] for s in out["sources"]] == [1] and out["sources"][0]["scope"] == "you"
    assert "zebra" in seen["prompt"] and "(your data)" in seen["prompt"]


def test_an_uncited_or_out_of_range_reply_is_replaced_by_i_dont_know(db):
    u = seeded(db)
    for reply in ("You are a wizard.", "Totally grounded I swear [9]", "I don't know."):
        out = answer.ask(db, u, "what did I lead zebra migration", "me", complete=lambda _m, r=reply: r)
        assert out["answered"] is False and out["answer"] == answer.NO_ANSWER and out["sources"] == []


def test_the_prompt_contains_only_the_askers_data(db):
    a, b = user(db, 1), user(db, 2)
    add_profile(db, a, "I led the zebra migration at Quartz Labs")
    add_profile(db, b, "I built ferret analytics for Nimbus")
    indexer.index_user(db, a)
    indexer.index_user(db, b)
    seen = {}

    def model(messages):
        seen["prompt"] = messages[1]["content"]
        return "answer [1]"

    answer.ask(db, b, "zebra migration ferret analytics", "all", complete=model)
    passages = seen["prompt"].split("\n\nQuestion:")[0].lower()      # the question itself may mention anything
    assert "ferret" in passages and "zebra" not in passages and "quartz" not in passages


def test_first_question_indexes_the_users_own_data(db):
    a = user(db, 1)
    add_profile(db, a, "I led the zebra migration")
    assert store.count(db, "user", a) == 0
    out = answer.ask(db, a, "what did I lead zebra migration", "me", complete=lambda _m: "zebra migration [1]")
    assert store.count(db, "user", a) > 0 and out["answered"]


def test_rate_limit_returns_429_before_any_model_work(db, monkeypatch):
    a = seeded(db)
    monkeypatch.setattr(settings, "rag_rate_per_minute", 2)
    for _ in range(2):
        answer.ask(db, a, "what did I lead zebra migration", "me", complete=lambda _m: "zebra [1]")
    with pytest.raises(Exception) as exc:
        answer.ask(db, a, "what did I lead zebra migration", "me", complete=lambda _m: "zebra [1]")
    assert getattr(exc.value, "status_code", None) == 429


def test_the_query_log_keeps_counts_but_never_the_question(db):
    a = seeded(db)
    answer.ask(db, a, "what did I lead zebra migration SECRET-QUESTION-TEXT", "me", complete=lambda _m: "zebra [1]")
    row = db.query(RagQuery).one()
    assert row.answered and row.sources_used == 1
    assert "SECRET" not in json.dumps({c.name: str(getattr(row, c.name)) for c in RagQuery.__table__.columns})


# --- HTTP API ---------------------------------------------------------------------------------------

@pytest.fixture
def client(db, supabase_auth):
    from main import app

    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.pop(get_db, None)


def test_api_requires_auth_and_reports_unavailable_when_not_configured(client, supabase_auth, monkeypatch):
    assert client.post("/api/rag/ask", json={"question": "hello there"}).status_code == 401
    monkeypatch.setattr(settings, "rag_base_url", "")
    monkeypatch.setattr(settings, "chat_custom_base_url", "")
    h = supabase_auth.headers("user_a", "a@example.com")
    r = client.post("/api/rag/ask", headers=h, json={"question": "hello there"})
    assert r.status_code == 503 and r.json()["error"]["code"] == "RAG_UNAVAILABLE"
    assert client.get("/api/rag/status", headers=h).json()["configured"] is False


def test_api_answers_from_the_callers_data_only(client, db, supabase_auth, monkeypatch):
    monkeypatch.setattr(settings, "rag_base_url", "http://fake")
    monkeypatch.setattr(answer, "chat_complete", lambda m: "zebra migration [1]")
    a, b = user(db, 1), user(db, 2)
    a.email, b.email = "a@example.com", "b@example.com"
    db.commit()
    add_profile(db, a, "I led the zebra migration at Quartz Labs")
    add_profile(db, b, "I built ferret analytics for Nimbus")
    q = {"question": "zebra migration Quartz Labs ferret analytics Nimbus", "scope": "me"}
    ra = client.post("/api/rag/ask", headers=supabase_auth.headers("user_a", "a@example.com"), json=q)
    rb = client.post("/api/rag/ask", headers=supabase_auth.headers("user_b", "b@example.com"), json=q)
    assert ra.status_code == 200 and rb.status_code == 200
    snippets_a = " ".join(s["snippet"] for s in ra.json()["sources"]).lower()
    snippets_b = " ".join(s["snippet"] for s in rb.json()["sources"]).lower()
    assert "zebra" in snippets_a and "ferret" not in snippets_a
    assert "ferret" in snippets_b and "zebra" not in snippets_b


def test_api_validates_the_question(client, supabase_auth, monkeypatch):
    monkeypatch.setattr(settings, "rag_base_url", "http://fake")
    h = supabase_auth.headers("user_a", "a@example.com")
    assert client.post("/api/rag/ask", headers=h, json={"question": "hi"}).status_code == 422
    assert client.post("/api/rag/ask", headers=h, json={"question": "x" * 501}).status_code == 422
    assert client.post("/api/rag/ask", headers=h, json={"question": "valid question", "scope": "everyone"}).status_code == 422
