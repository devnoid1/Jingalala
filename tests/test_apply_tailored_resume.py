"""Auto-apply sends the resume the candidate made for that job (Resume page), unless they choose the original."""

import json

from pypdf import PdfReader

from src.core.models import TailoredResume
from src.jobify.apply import candidate as candidate_mod
from src.jobify.apply import runs
from tests.test_apply_drafts import RESUME, _approve, _job, _stub_engines, _user, ws  # noqa: F401  (pytest fixture)

UNITS = [
    {"id": "headline", "label": "Headline", "text": "Backend Engineer, payments"},
    {"id": "summary", "label": "Summary", "text": "Backend engineer who builds billing systems."},
    {"id": "experience:e1", "label": "Backend Engineer, Example Corp", "text": "Built the billing API <v2> & its tests.\n", "sources": [0]},
    {"id": "skills", "label": "Skills", "text": "Python · PostgreSQL"},
]


def _tailor(ws, user, job, units=UNITS):  # noqa: F811
    ws.db.add(TailoredResume(user_id=user.id, job_id=job.id, units=json.dumps(units)))
    ws.db.commit()


def _capture(monkeypatch):
    seen = []
    real = candidate_mod.resume_pdf
    monkeypatch.setattr(candidate_mod, "resume_pdf", lambda data, folder=None: seen.append(data) or real(data, folder))
    return seen


def test_units_are_laid_over_the_profile():
    profile = {**RESUME, "projects": [{"id": "p1", "name": "Side project", "bullets": ["Wrote a CLI."]}],
               "education": [{"id": "d1", "degree": "B.Tech", "school": "Example Institute", "notes": "old"}]}
    out = candidate_mod.apply_units(profile, [*UNITS, {"id": "education:d1", "text": "Thesis on queues."}])
    assert out["basics"]["headline"] == "Backend Engineer, payments" and out["basics"]["name"] == "Asha Rao"
    assert out["experience"][0]["bullets"] == ["Built the billing API <v2> & its tests."]
    assert out["projects"] == [{"id": "p1", "name": "Side project", "bullets": ["Wrote a CLI."]}]   # untouched section kept
    assert [s["name"] for s in out["skills"]] == ["Python", "PostgreSQL"]
    assert out["education"][0]["notes"] == "Thesis on queues."
    assert profile["education"][0]["notes"] == "old"                                            # the saved profile is not changed
    dropped = candidate_mod.apply_units(profile, [*UNITS, {"id": "project:p9", "text": "x"}])
    assert dropped["projects"] == []                                                           # projects the version left out


def test_the_job_resume_is_read_and_sent_unless_the_original_is_chosen(ws, monkeypatch):  # noqa: F811
    h, user = _user(ws)
    job = _job(ws)
    _tailor(ws, user, job)
    seen = _capture(monkeypatch)
    d = ws.client.post("/api/apply/drafts", headers=h, json={"jobId": job.id}).json()
    assert d["resume"] == {"choice": "tailored", "tailoredAvailable": True, "using": "tailored"}
    _stub_engines(monkeypatch)
    runs.prepare(ws.db, d["id"])
    assert seen[-1]["basics"]["headline"] == "Backend Engineer, payments"
    d = _approve(ws, h, ws.client.get(f"/api/apply/drafts/{d['id']}", headers=h).json())

    url = f"/api/apply/drafts/{d['id']}/resume"
    assert ws.client.put(url, headers=h, json={"revision": d["revision"] - 1, "choice": "profile"}).json()["error"]["code"] == "STALE"
    assert ws.client.put(url, headers=h, json={"revision": d["revision"], "choice": "other"}).status_code == 422
    changed = ws.client.put(url, headers=h, json={"revision": d["revision"], "choice": "profile"}).json()
    assert changed["resume"]["using"] == "profile" and changed["status"] == "review" and changed["approvedRevision"] is None
    same = ws.client.put(url, headers=h, json={"revision": changed["revision"], "choice": "profile"}).json()
    assert same["revision"] == changed["revision"]                                             # no change, no new revision

    r = ws.client.post(f"/api/apply/drafts/{d['id']}/approve", headers=h, json={"revision": same["revision"]})
    ws.client.post(f"/api/apply/drafts/{d['id']}/submit", headers=h, json={"revision": r.json()["revision"], "confirm": True})
    assert runs.submit(ws.db, d["id"]) == "submitted"
    assert "headline" not in seen[-1]["basics"] and seen[-1]["skills"] == RESUME["skills"]       # the original was sent


def test_no_job_resume_means_the_original(ws, monkeypatch):  # noqa: F811
    h, user = _user(ws)
    bob, bob_user = _user(ws, "bob")
    job = _job(ws)
    _tailor(ws, bob_user, job)                                    # someone else's version is never used
    _tailor(ws, user, _job(ws, "https://jobs.lever.co/other/1"))  # nor one for another job
    d = ws.client.post("/api/apply/drafts", headers=h, json={"jobId": job.id}).json()
    assert d["resume"] == {"choice": "tailored", "tailoredAvailable": False, "using": "profile"}
    link = ws.client.post("/api/apply/drafts", headers=h, json={"url": "https://jobs.ashbyhq.com/acme/1"}).json()
    assert link["resume"]["tailoredAvailable"] is False
    _tailor(ws, user, _job(ws, "https://jobs.lever.co/empty/1"), units=[{"id": "summary", "text": "  "}])
    assert candidate_mod.tailored_units(ws.db, user.id, ws.db.query(TailoredResume).all()[-1].job_id) == []


def test_pdf_shows_the_jobs_headline_and_lines(tmp_path):
    path = candidate_mod.resume_pdf(candidate_mod.apply_units(RESUME, UNITS), str(tmp_path))
    text = " ".join(page.extract_text() for page in PdfReader(path).pages)
    assert "Backend Engineer, payments" in text and "Built the billing API <v2> & its tests." in text
    assert "PostgreSQL" in text
