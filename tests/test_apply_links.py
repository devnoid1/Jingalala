"""Apply from a pasted job link: the check, drafts and one-tap sends without a catalog job, and the
owner's report of portals people need. The page is never opened by the check."""

from datetime import datetime, timedelta

import pytest

from src.core.models import Application, User
from src.core.models.apply import ApplyDraft, PortalRequest
from src.jobify.apply import runs
from src.jobify.apply.forms import portals
from tests.test_apply_drafts import _approve, _job, _stub_engines, _user, ws  # noqa: F401  (pytest fixture)
from tests.test_apply_workday_submit import WD_URL, _consent, _stub, vault  # noqa: F401  (pytest fixture)

GH_LINK = "https://job-boards.greenhouse.io/acmerobotics/jobs/4242"


@pytest.mark.parametrize("raw, clean", [
    ("job-boards.greenhouse.io/acme/jobs/1", "https://job-boards.greenhouse.io/acme/jobs/1"),
    ("  https://JOBS.LEVER.CO/acme/abc#apply ", "https://jobs.lever.co/acme/abc"),
    ("https://jobs.ashbyhq.com/acme/1?src=x", "https://jobs.ashbyhq.com/acme/1?src=x"),
    ("http://jobs.lever.co/acme/abc", None),                   # https only
    ("https://user:pw@jobs.lever.co/acme", None),              # no credentials
    ("https://jobs.lever.co:8443/acme", None),                 # no odd port
    ("javascript:alert(1)", None),
    ("https://localhost/x", None),
    ("not a link", None),
    ("", None),
])
def test_clean_link(raw, clean):
    assert portals.clean_link(raw) == clean


def test_unsupported_and_employer_hints():
    assert portals.unsupported_portal("https://careers.smartrecruiters.com/Acme/1") == "smartrecruiters"
    assert portals.unsupported_portal("https://www.linkedin.com/jobs/view/1") == "linkedin"
    assert portals.unsupported_portal("https://notlinkedin.com/jobs/1") is None
    assert portals.employer_hint("https://job-boards.greenhouse.io/acme-robotics/jobs/1") == "Acme Robotics"
    assert portals.employer_hint("https://acme.wd5.myworkdayjobs.com/External/job/1") == "Acme"
    assert portals.employer_hint("https://boards.greenhouse.io/embed/job_app?for=acme") == ""


def test_check_needs_sign_in_and_a_real_link(ws):  # noqa: F811
    assert ws.client.post("/api/apply/links/check", json={"url": GH_LINK}).status_code == 401
    h, _ = _user(ws)
    r = ws.client.post("/api/apply/links/check", headers=h, json={"url": "ftp://x"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "BAD_LINK"


def test_check_names_the_flow_and_the_catalog_job(ws):  # noqa: F811
    h, _ = _user(ws)
    got = ws.client.post("/api/apply/links/check", headers=h, json={"url": GH_LINK}).json()
    assert got["supported"] and got["flow"] == "review" and got["portalName"] == "Greenhouse"
    assert got["company"] == "Acmerobotics" and got["jobId"] is None
    job = _job(ws)                                              # the catalog's Northwind posting
    got = ws.client.post("/api/apply/links/check", headers=h, json={"url": job.url + "/"}).json()
    assert got["jobId"] == job.id and got["company"] == "Northwind Labs" and got["title"] == "Backend Engineer"
    wd = ws.client.post("/api/apply/links/check", headers=h, json={"url": WD_URL}).json()
    assert wd["flow"] == "one_tap" and wd["portalName"] == "Workday"
    assert ws.db.query(PortalRequest).count() == 0 and ws.queued == []


def test_unsupported_links_log_the_host_only_once_a_day(ws):  # noqa: F811
    h, user = _user(ws)
    bob, _ = _user(ws, "bob")
    url = "https://careers.smartrecruiters.com/Acme/7431-data-engineer?utm_source=secret"
    got = ws.client.post("/api/apply/links/check", headers=h, json={"url": url}).json()
    assert not got["supported"] and got["portal"] == "smartrecruiters" and got["portalName"] == "SmartRecruiters"
    ws.client.post("/api/apply/links/check", headers=h, json={"url": url})
    ws.client.post("/api/apply/links/check", headers=bob, json={"url": url})
    other = ws.client.post("/api/apply/links/check", headers=h, json={"url": "https://jobs.example.org/42"}).json()
    assert other["portal"] is None and other["portalName"] is None
    rows = ws.db.query(PortalRequest).all()
    assert sorted(r.host for r in rows) == ["careers.smartrecruiters.com", "careers.smartrecruiters.com", "jobs.example.org"]
    assert all("secret" not in r.host and "7431" not in r.host for r in rows)
    rows[0].created_at = datetime.utcnow() - timedelta(days=2)
    ws.db.commit()

    assert ws.client.get("/api/apply/portal-requests", headers=h).status_code in (403, 404)   # owner only
    user.is_superuser = True
    ws.db.commit()
    report = ws.client.get("/api/apply/portal-requests", headers=h).json()["items"]
    assert report[0] == {**report[0], "host": "careers.smartrecruiters.com", "portalName": "SmartRecruiters",
                         "requests": 2, "users": 2}
    assert report[1]["host"] == "jobs.example.org" and report[1]["users"] == 1


def test_draft_from_a_link_without_a_catalog_job(ws, monkeypatch):  # noqa: F811
    h, user = _user(ws)
    bad = ws.client.post("/api/apply/drafts", headers=h, json={"jobId": 1, "url": GH_LINK})
    assert bad.status_code == 422
    assert ws.client.post("/api/apply/drafts", headers=h, json={}).status_code == 422
    assert ws.client.post("/api/apply/drafts", headers=h, json={"url": "https://jobs.example.org/42"}).json()["error"]["code"] == "UNSUPPORTED_PORTAL"
    assert ws.client.post("/api/apply/drafts", headers=h, json={"url": "http://x"}).json()["error"]["code"] == "BAD_LINK"

    d = ws.client.post("/api/apply/drafts", headers=h, json={"url": GH_LINK + "#top"}).json()
    assert d["status"] == "reading" and d["jobId"] is None and d["url"] == GH_LINK and d["company"] == "Acmerobotics"
    assert ws.client.post("/api/apply/drafts", headers=h, json={"url": GH_LINK}).json()["id"] == d["id"]   # reused
    check = ws.client.post("/api/apply/links/check", headers=h, json={"url": GH_LINK}).json()
    assert check["draftId"] == d["id"] and check["draftStatus"] == "reading"

    _stub_engines(monkeypatch)
    runs.prepare(ws.db, d["id"])
    d = _approve(ws, h, ws.client.get(f"/api/apply/drafts/{d['id']}", headers=h).json())
    ws.client.post(f"/api/apply/drafts/{d['id']}/submit", headers=h, json={"revision": d["revision"], "confirm": True})
    assert runs.submit(ws.db, d["id"]) == "submitted"
    card = ws.db.query(Application).filter_by(user_id=user.id, source="auto_apply").one()
    assert card.job_id is None and card.company == "Acmerobotics" and GH_LINK in card.notes
    again = ws.client.post("/api/apply/drafts", headers=h, json={"url": GH_LINK})
    assert again.json()["error"]["code"] == "ALREADY_APPLIED"


def test_a_link_to_a_catalog_job_uses_that_job(ws):  # noqa: F811
    h, _ = _user(ws)
    job = _job(ws)
    d = ws.client.post("/api/apply/drafts", headers=h, json={"url": job.url}).json()
    assert d["jobId"] == job.id and d["company"] == "Northwind Labs"
    assert ws.client.post("/api/apply/drafts", headers=h, json={"jobId": job.id}).json()["id"] == d["id"]


def test_workday_one_tap_from_a_link(ws, vault, monkeypatch):  # noqa: F811
    h, user = _user(ws)
    _consent(ws, h)
    r = ws.client.post("/api/apply/workday", headers=h, json={"url": WD_URL, "confirm": True})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["status"] == "submitting" and d["jobId"] is None and d["company"] == "Northwind"
    assert ws.client.post("/api/apply/workday", headers=h, json={"url": WD_URL, "confirm": True}).json()["id"] == d["id"]
    _stub(monkeypatch, {"status": "submitted", "receipt": {"url": "x", "text": "Thank you for applying"},
                        "clicked": True, "account": "verified", "pages": 2})
    assert runs.submit(ws.db, d["id"]) == "submitted"
    assert ws.db.query(Application).filter_by(user_id=user.id, source="auto_apply").one().company == "Northwind"
    assert ws.db.query(ApplyDraft).one().title is None


def test_link_drafts_are_private(ws):  # noqa: F811
    h, _ = _user(ws)
    bob, _ = _user(ws, "bob")
    d = ws.client.post("/api/apply/drafts", headers=h, json={"url": GH_LINK}).json()
    assert ws.client.get(f"/api/apply/drafts/{d['id']}", headers=bob).status_code == 404
    assert ws.client.post("/api/apply/links/check", headers=bob, json={"url": GH_LINK}).json()["draftId"] is None
    assert ws.db.query(User).count() == 2
