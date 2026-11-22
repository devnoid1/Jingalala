"""Resume upload: POST /api/me/profile/resume suggests profile fields. Local, stores nothing, never invents."""
import asyncio
import io
import zipfile

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.database import get_db
from src.jobify.resume import profile_import_router as resume_router
from src.jobify.resume import file_import as ri
from src.models import Base, CandidateProfile, ResumeProfile
from src.jobify.resume.tailoring.profile import Profile
from src.jobify.resume.tailoring import resume_parse
from src.services import catalog_fetch

RESUME = """Priya Sharma
Bengaluru, India | priya@example.com

Senior Backend Engineer, Acme Corp, 2021 - Present
Built REST APIs with Python, FastAPI and PostgreSQL; deployed on AWS using Docker and Kubernetes.
Software Engineer, Beta Labs, 2018 - 2021
Worked with Django, Redis and Kafka.
5+ years of professional experience in backend development.
Skills: Python, SQL, Git, Go, Express
"""


# ----------------------------------------------------------------------------- parser

def test_parse_realistic_resume():
    r = ri.parse_resume(RESUME)
    assert {"Python", "FastAPI", "PostgreSQL", "AWS", "Docker", "Kubernetes", "Django", "Redis", "Kafka", "SQL", "Git"} <= set(r["skills"])
    assert r["targetRoles"] == ["Backend Engineer", "Software Engineer"]      # seniority dropped, order of appearance
    assert r["yearsOfExperience"] == 5.0
    assert r["locations"] == ["Bengaluru", "India"]


def test_nothing_is_invented_from_prose():
    prose = ("Reactive and scalable systems. Rustic charm. A spark of joy. We reached Node 14 and a go to market plan. "
             "Express interest in a swift reply while spring cleaning. 2015 - 2024 worked a lot in the rest of the team.")
    r = ri.parse_resume(prose)
    assert r["skills"] == []                       # none of those words is a skill in this context
    assert r["yearsOfExperience"] is None          # date ranges are never turned into a number of years
    assert r["targetRoles"] == [] and r["locations"] == []


def test_ambiguous_names_count_only_in_a_list():
    assert "Go" in ri.parse_resume("Skills: Python, Go, Rust")["skills"]
    assert "Rust" in ri.parse_resume("Skills: Python, Go, Rust")["skills"]
    assert "Go" not in ri.parse_resume("Plans to go to market and Go further.")["skills"]
    assert "Express" in ri.parse_resume("Built services with Express.js")["skills"]      # unambiguous form
    assert "Java" not in ri.parse_resume("Wrote JavaScript daily")["skills"]              # JavaScript is not Java
    assert "Scala" not in ri.parse_resume("Highly scalable systems")["skills"]


def test_years_only_from_an_explicit_statement():
    assert ri.parse_resume("Over 7 years of relevant experience in data.")["yearsOfExperience"] == 7.0
    assert ri.parse_resume("Experience: 3.5 years building APIs")["yearsOfExperience"] == 3.5
    assert ri.parse_resume("Jan 2012 - Present, Engineer")["yearsOfExperience"] is None
    assert ri.parse_resume("99 years of experience")["yearsOfExperience"] is None      # implausible: ignored


def test_places_only_count_in_the_header():
    body = "Name\nline\n" + "\n".join(["filler"] * 40) + "\nWorked in Mumbai and London."
    assert ri.parse_resume(body)["locations"] == []


# ----------------------------------------------------------------------------- extraction

def _pdf(text):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    y = 800
    for line in text.splitlines():
        c.drawString(40, y, line)
        y -= 16
    c.save()
    return buf.getvalue()


def _docx(text, part="word/document.xml"):
    paras = "".join(f"<w:p><w:r><w:t>{line}</w:t></w:r></w:p>" for line in text.splitlines())
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(part, f'<?xml version="1.0"?><w:document xmlns:w="x"><w:body>{paras}</w:body></w:document>')
    return buf.getvalue()


def test_pdf_docx_and_txt_all_parse():
    for name, data in (("cv.pdf", _pdf(RESUME)), ("cv.docx", _docx(RESUME)), ("cv.txt", RESUME.encode())):
        text, pages = ri.extract_text(name, data)
        assert "FastAPI" in text and pages >= 1, name
        assert "Kafka" in ri.parse_resume(text)["skills"], name
        profile = resume_parse.parse(text)
        assert profile.basics.name == "Priya Sharma", name
        assert profile.experience and any("Built REST APIs" in bullet for bullet in profile.experience[0].bullets), name


def test_two_column_pdf_keeps_experience_and_wrapped_bullet_together():
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for y, line in ((800, "Priya Sharma"), (780, "priya@example.com | Bengaluru, India"),
                    (740, "SKILLS"), (720, "Python, FastAPI, PostgreSQL, AWS")):
        c.drawString(40, y, line)
    c.drawString(320, 800, "EXPERIENCE")
    c.drawString(320, 780, "Backend Engineer, Acme Corp")
    c.drawString(320, 760, "2021 - Present")
    c.drawString(320, 740, "- Reduced payment failures by 42% across 12 services using")
    c.drawString(340, 724, "Kafka and PostgreSQL, saving 120 support hours every month.")
    c.save()

    text, _ = ri.extract_text("cv.pdf", buf.getvalue())
    profile = resume_parse.parse(text)

    assert profile.basics.name == "Priya Sharma"
    assert profile.experience[0].company == "Acme Corp"
    assert profile.experience[0].bullets == [
        "Reduced payment failures by 42% across 12 services using Kafka and PostgreSQL, saving 120 support hours every month."
    ]


@pytest.mark.parametrize("name,data,status", [
    ("cv.pdf", b"", 422),                                       # empty
    ("cv.pdf", b"not a pdf at all, just words " * 5, 415),      # content/extension mismatch
    ("cv.exe", b"MZ\x90\x00" + b"\x00" * 100, 415),             # unsupported
    ("cv.txt", b"\x00\x01\x02binary" * 50, 415),                # binary pretending to be text
    ("cv.pdf", b"%PDF-1.4 garbage that is not a real pdf", 422),
    ("cv.docx", _docx("x" * 100, part="word/other.xml"), 415),  # a zip without a Word document part
    ("cv.txt", b"x" * (ri.MAX_BYTES + 1), 413),                 # too big
], ids=["empty", "pdf-extension-text-body", "exe", "binary-as-text", "broken-pdf", "zip-without-word-part", "too-big"])
def test_bad_files_get_a_clean_error(name, data, status):
    with pytest.raises(ri.ResumeError) as e:
        ri.extract_text(name, data)
    assert e.value.status == status


def test_extension_must_agree_with_the_bytes():
    with pytest.raises(ri.ResumeError) as e:
        ri.extract_text("cv.docx", _pdf(RESUME))
    assert e.value.status == 415


def test_password_protected_pdf_is_rejected():
    from pypdf import PdfReader, PdfWriter

    w = PdfWriter()
    for p in PdfReader(io.BytesIO(_pdf(RESUME))).pages:
        w.add_page(p)
    w.encrypt("secret")
    buf = io.BytesIO()
    w.write(buf)
    with pytest.raises(ri.ResumeError) as e:
        ri.extract_text("cv.pdf", buf.getvalue())
    assert "password" in str(e.value).lower()


def test_docx_with_an_oversized_document_part_is_refused(monkeypatch):
    monkeypatch.setattr(ri, "MAX_DOCX_PART_BYTES", 50)       # stands in for a zip bomb: uncompressed size is checked first
    with pytest.raises(ri.ResumeError) as e:
        ri.extract_text("cv.docx", _docx(RESUME))
    assert e.value.status == 413


def test_docx_xml_is_never_parsed_as_xml():
    # a doctype/entity payload must be inert text, not expanded
    payload = ('<?xml version="1.0"?><!DOCTYPE d [<!ENTITY a "AAAA">]><w:document xmlns:w="x"><w:body><w:p><w:r>'
               "<w:t>Skills: Python, Django and a long enough line to read &a;</w:t></w:r></w:p></w:body></w:document>")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", payload)
    text, _ = ri.extract_text("cv.docx", buf.getvalue())
    assert "&a;" in text and "AAAA" not in text


# ----------------------------------------------------------------------------- endpoint

@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()
    engine.dispose()


@pytest.fixture
def asgi_app(db, monkeypatch):
    from main import app

    monkeypatch.setattr(resume_router, "_within_limit", lambda uid: True)
    monkeypatch.setattr(catalog_fetch, "request_fetch", lambda *args, **kwargs: {})
    app.dependency_overrides[get_db] = lambda: db
    yield app
    app.dependency_overrides.pop(get_db, None)


def _request(app, method, path, *, headers=None, files=None):
    async def send():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            return await client.request(method, path, headers=headers, files=files)

    return asyncio.run(send())


def _post(app, headers, name, data, ctype="application/octet-stream"):
    return _request(app, "POST", "/api/me/profile/resume", headers=headers, files={"file": (name, data, ctype)})


def test_endpoint_returns_suggestions_and_persists_structured_resume_and_matching_profile(asgi_app, db, supabase_auth):
    h = supabase_auth.headers("user_resume", "resume@example.com")
    res = _post(asgi_app, h, "priya.pdf", _pdf(RESUME), "application/pdf")
    assert res.status_code == 200, res.text
    body = res.json()
    assert "FastAPI" in body["skills"] and body["targetRoles"][0] == "Backend Engineer" and body["yearsOfExperience"] == 5.0
    assert body["source"] == {"pages": 1, "characters": body["source"]["characters"]}   # no filename or content echoed back
    assert "priya" not in res.text.lower() and "priya@example.com" not in res.text
    assert body["resumeProfileSaved"] is True
    assert "scores" in body["insights"]
    stored = db.query(ResumeProfile).one()
    profile = Profile.model_validate_json(stored.data)
    assert profile.basics.name == "Priya Sharma"
    assert any("Built REST APIs" in bullet for role in profile.experience for bullet in role.bullets)
    matching = db.query(CandidateProfile).one()
    assert "FastAPI" in matching.skills
    assert "Backend Engineer" in matching.target_roles
    assert matching.years_of_experience == 5
    assert body["yearsOfExperience"] == matching.years_of_experience


def test_endpoint_requires_a_login(asgi_app):
    res = _request(asgi_app, "POST", "/api/me/profile/resume", files={"file": ("cv.txt", b"x" * 100, "text/plain")})
    assert res.status_code == 401


@pytest.mark.parametrize("name,data,status", [
    ("cv.exe", b"MZ" + b"\x00" * 100, 415),
    ("cv.pdf", b"%PDF-1.4 not really", 422),
    ("cv.txt", b"x" * (ri.MAX_BYTES + 5), 413),
], ids=["exe", "broken-pdf", "too-big"])
def test_endpoint_rejects_bad_uploads_with_the_error_envelope(asgi_app, supabase_auth, name, data, status):
    res = _post(asgi_app, supabase_auth.headers("user_bad", "bad@example.com"), name, data)
    assert res.status_code == status
    assert res.json()["error"]["message"]


def test_endpoint_rate_limit(asgi_app, supabase_auth, monkeypatch):
    monkeypatch.setattr(resume_router, "_within_limit", lambda uid: False)
    res = _post(asgi_app, supabase_auth.headers("user_rl", "rl@example.com"), "cv.txt", RESUME.encode(), "text/plain")
    assert res.status_code == 429


def test_the_limiter_fails_open_when_redis_is_down(monkeypatch):
    import redis

    def boom(*a, **k):
        raise ConnectionError("redis down")

    monkeypatch.setattr(redis.Redis, "from_url", staticmethod(boom))
    assert resume_router._within_limit(1) is True
