"""The portfolio is built from the profile the user saved on the Resume page, and no control character (a NUL from a PDF) is
ever stored in a resume profile or a portfolio."""
import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.database import get_db
from src.jobify import textclean
from src.jobify.resume import file_import
from src.models import Base, ResumeProfile, User


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()
    engine.dispose()


@pytest.fixture
def client(db_session, supabase_auth):
    from main import app

    app.dependency_overrides[get_db] = lambda: db_session
    yield TestClient(app)
    app.dependency_overrides.pop(get_db, None)


def _signed_in(client, supabase_auth, db_session, name="kushall"):
    h = supabase_auth.headers("user_a", "a@example.com")
    client.get("/api/me", headers=h)
    user = db_session.query(User).filter(User.auth_user_id == "user_a").one()
    user.full_name = name
    db_session.commit()
    return h, user


def _resume(db, user, **over):
    data = {
        "basics": {"name": "Kushall Jain", "headline": "Software Engineer, Full Stack", "email": "other@example.com", "phone": "9990000000",
                   "linkedin": "https://linkedin.com/in/someone", "website": "www.someone.dev", "summary": "I build APIs."},
        "skills": [{"id": "s1", "name": "Python"}, {"id": "s2", "name": "FastAPI"}],
        "experience": [
            {"id": "e1", "role": "Engineer", "company": "Acme", "start": "Jan 2022", "end": "", "current": True,
             "bullets": ["Built a REST API", "Cut latency 40%"]},
            {"id": "e2", "role": "Intern", "company": "Beta", "start": "2020", "end": "2021", "bullets": []},
        ],
        "projects": [{"id": "p1", "name": "Gridline", "link": "https://grid.dev", "bullets": ["A thing"]},
                     {"id": "p2", "name": "Local", "link": "not a url", "bullets": []}],
        "education": [{"id": "d1", "degree": "B.Tech", "school": "GLBITM", "start": "2014", "end": "2018", "notes": "CS"}],
    }
    data.update(over)
    db.add(ResumeProfile(user_id=user.id, data=json.dumps(data)))
    db.commit()


def test_regenerate_builds_the_portfolio_from_the_saved_resume(client, supabase_auth, db_session):
    h, user = _signed_in(client, supabase_auth, db_session)
    assert client.get("/api/portfolio", headers=h).json()["identity"]["fullName"] == "kushall"      # the account's bare name
    _resume(db_session, user)
    out = client.post("/api/portfolio/regenerate", headers=h).json()
    ident = out["identity"]
    assert (ident["fullName"], ident["firstName"]) == ("Kushall Jain", "Kushall")                  # bare first name upgraded
    assert ident["jobTitle"] == "Software Engineer, Full Stack" and ident["bio"] == "I build APIs."
    assert {"python", "fastapi"} <= set(ident["skills"])
    assert out["socials"]["linkedin"] == "https://linkedin.com/in/someone" and out["contact"]["website"] == "https://www.someone.dev"
    assert [e["title"] for e in out["experience"]] == ["Engineer", "Intern"]
    assert out["experience"][0]["subtitle"] == "Acme · Jan 2022 – Present"
    assert out["experience"][0]["description"] == "• Built a REST API\n• Cut latency 40%"
    assert out["experience"][1]["subtitle"] == "Beta · 2020 – 2021"
    assert [(p["title"], p["subtitle"]) for p in out["projects"]] == [("Gridline", "https://grid.dev"), ("Local", "")]   # a non-URL link is dropped
    assert out["education"][0]["title"] == "B.Tech" and out["education"][0]["subtitle"] == "GLBITM · 2014 – 2018"


def test_the_resume_email_and_phone_are_never_published(client, supabase_auth, db_session):
    h, user = _signed_in(client, supabase_auth, db_session)
    _resume(db_session, user)
    out = client.post("/api/portfolio/regenerate", headers=h).json()
    assert out["contact"]["email"] == "a@example.com"                   # the account email stays
    blob = json.dumps(out)
    assert "other@example.com" not in blob and "9990000000" not in blob


def test_manual_edits_win_and_only_a_matching_bare_name_is_upgraded(client, supabase_auth, db_session):
    h, user = _signed_in(client, supabase_auth, db_session)
    p = client.get("/api/portfolio", headers=h).json()
    p["identity"].update(fullName="Alex Custom", jobTitle="My own title")
    assert client.put("/api/portfolio", headers=h, json=p).status_code == 200
    _resume(db_session, user)
    ident = client.post("/api/portfolio/regenerate", headers=h).json()["identity"]
    assert ident["fullName"] == "Alex Custom" and ident["jobTitle"] == "My own title"      # nothing the user typed is replaced


def test_an_unrelated_resume_name_does_not_replace_the_account_name(client, supabase_auth, db_session):
    h, user = _signed_in(client, supabase_auth, db_session, name="Sam")
    client.get("/api/portfolio", headers=h)
    _resume(db_session, user, basics={"name": "Kushall Jain", "headline": "", "summary": ""})
    assert client.post("/api/portfolio/regenerate", headers=h).json()["identity"]["fullName"] == "Sam"


def test_regenerate_is_idempotent_with_a_saved_resume(client, supabase_auth, db_session):
    h, user = _signed_in(client, supabase_auth, db_session)
    _resume(db_session, user)
    client.post("/api/portfolio/regenerate", headers=h)
    again = client.post("/api/portfolio/regenerate", headers=h).json()
    assert len(again["experience"]) == 2 and len(again["projects"]) == 2 and len(again["education"]) == 1


def test_a_missing_or_broken_resume_changes_nothing(client, supabase_auth, db_session):
    h, user = _signed_in(client, supabase_auth, db_session)
    assert client.post("/api/portfolio/regenerate", headers=h).json()["experience"] == []
    db_session.add(ResumeProfile(user_id=user.id, data="{not json"))
    db_session.commit()
    out = client.post("/api/portfolio/regenerate", headers=h)
    assert out.status_code == 200 and out.json()["experience"] == []


def test_a_nul_in_the_resume_never_reaches_the_portfolio(client, supabase_auth, db_session):
    h, user = _signed_in(client, supabase_auth, db_session)
    _resume(db_session, user, experience=[{"id": "e1", "role": "Engineer", "company": "Acme", "bullets": ["T\x00r\x00a\x00ced the pipeline"]}])
    out = client.post("/api/portfolio/regenerate", headers=h).json()
    assert "\x00" not in json.dumps(out) and "\\u0000" not in json.dumps(out)
    assert out["experience"][0]["description"] == "• Traced the pipeline"


def test_saving_a_portfolio_or_a_resume_profile_strips_control_characters(client, supabase_auth, db_session):
    h, user = _signed_in(client, supabase_auth, db_session)
    p = client.get("/api/portfolio", headers=h).json()
    p["identity"]["tagline"] = "Hel\x00lo\x0c world\tok"
    saved = client.put("/api/portfolio", headers=h, json=p).json()
    assert saved["identity"]["tagline"] == "Hello world\tok"

    profile = client.get("/api/me/resume-profile", headers=h).json()["profile"]
    profile["basics"]["name"] = "Kus\x00hall Jain"
    profile["experience"] = [{"id": "e1", "role": "Eng", "company": "Acme", "bullets": ["Wr\x00ote it\x7f"]}]
    r = client.put("/api/me/resume-profile", headers=h, json=profile)
    assert r.status_code == 200, r.text
    stored = db_session.query(ResumeProfile).filter_by(user_id=user.id).one().data
    assert "\\u0000" not in stored and "\\u007f" not in stored and "Kushall Jain" in stored and "Wrote it" in stored


# --- extraction and the cleaning helpers ---------------------------------------------------------------------------

def test_textclean_helpers():
    assert textclean.strip_nul("a\x00b\x01c") == "ab\x01c"                  # NUL only: the parser reads other controls as bullets
    assert textclean.clean_text("a\x00b\x01c\x0cd\x7fe\x85f\tg\nh\ri") == "abcdef\tg\nh\ri"
    assert textclean.clean_data({"a": ["x\x00", {"b": "y\x01"}, 3, None, True], "n": 5}) == {"a": ["x", {"b": "y"}, 3, None, True], "n": 5}


def _docx(text: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("word/document.xml", f"<w:document><w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>")
    return buf.getvalue()


def test_extraction_removes_nul_from_docx_and_txt():
    body = "Experienced engineer with a long history of building reliable software systems."
    nul = "\x00".join(body)                                             # "E\x00x\x00p..." as a UTF-16 font extraction gives
    text, _ = file_import.extract_text("cv.docx", _docx(nul))
    assert "\x00" not in text and body in text
    # a NUL deep inside a .txt (after the first 4 KB the plain-text sniff checks) is stripped, not stored
    raw = (body + "\n" * 4).encode() * 60 + b"tail\x00end"
    text, _ = file_import.extract_text("cv.txt", raw)
    assert "\x00" not in text and text.endswith("tailend")


def test_extraction_removes_nul_from_pdf_text(monkeypatch):
    class Page:
        def extract_text(self):
            return "\x00".join("Experienced engineer with a long history of reliable systems.")

    class Reader:
        is_encrypted = False
        pages = [Page()]

        def __init__(self, *_a, **_k):
            pass

    import pypdf
    monkeypatch.setattr(pypdf, "PdfReader", Reader)
    text, pages = file_import.extract_text("cv.pdf", b"%PDF-1.4 fake")
    assert pages == 1 and "\x00" not in text and text.startswith("Experienced engineer")
