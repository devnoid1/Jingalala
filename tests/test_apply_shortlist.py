"""Saved-job previews read forms without charging or dispatching submissions."""

from datetime import datetime, timedelta

from src.core.models import CreditTransaction, UserJob
from src.core.models.apply import ApplyDraft
from src.jobify.apply import runs
from tests.test_apply_drafts import _job, _stub_engines, _user, ws  # noqa: F401

LIST = "/api/apply/shortlist"
PREPARE = f"{LIST}/previews"


def _save(workspace, owner, slug, *, platform="greenhouse", applied=False, expired=False):
    template = {
        "greenhouse": "https://job-boards.greenhouse.io/{slug}/jobs/1",
        "lever": "https://jobs.lever.co/{slug}/one",
        "workday": "https://{slug}.wd5.myworkdayjobs.com/site/job/example",
    }
    job = _job(workspace, template[platform].format(slug=slug))
    now = datetime.utcnow()
    if expired:
        job.expired_at = now
    workspace.db.add(UserJob(user_id=owner.id, job_id=job.id, saved_at=now, applied_at=now if applied else None))
    workspace.db.commit()
    return job.id


def test_shortlist_contains_only_owned_active_supported_saved_jobs(ws):  # noqa: F811
    headers, owner = _user(ws)
    _, other = _user(ws, "bob")
    visible = _save(ws, owner, "northwind")
    _save(ws, other, "southwind")
    _save(ws, owner, "eastwind", expired=True)
    _save(ws, owner, "westwind", applied=True)
    _save(ws, owner, "pine", platform="workday")
    _job(ws, "https://jobs.lever.co/unsaved/one")
    assert ws.client.get(LIST).status_code == 401
    data = ws.client.get(LIST, headers=headers).json()
    assert [item["jobId"] for item in data["items"]] == [visible]
    assert data["maxSelection"] == 3 and data["consentGranted"] is True


def test_preparing_saved_jobs_is_free_and_reuses_existing_previews(ws, monkeypatch):  # noqa: F811
    headers, owner = _user(ws)
    first = _save(ws, owner, "northwind")
    second = _save(ws, owner, "southwind", platform="lever")
    payload = {"jobIds": [first, second]}
    assert ws.client.post(PREPARE, json=payload).status_code == 401
    assert ws.client.post(PREPARE, headers=headers, json={"jobIds": [first, first]}).status_code == 422
    assert ws.client.post(PREPARE, headers=headers, json={"jobIds": [first, second, 100, 101]}).status_code == 422
    result = ws.client.post(PREPARE, headers=headers, json=payload).json()["items"]
    assert [item["draftStatus"] for item in result] == ["reading", "reading"]
    assert ws.client.post(PREPARE, headers=headers, json=payload).json()["items"] == result
    assert ws.queued == [("src.tasks.prepare_apply_draft", [item["draftId"]]) for item in result]
    _stub_engines(monkeypatch)
    assert runs.prepare(ws.db, result[0]["draftId"]) == "review"
    listed = ws.client.get(LIST, headers=headers).json()["items"]
    assert {item["jobId"]: item["draftStatus"] for item in listed} == {first: "review", second: "reading"}
    assert ws.db.query(CreditTransaction).filter_by(user_id=owner.id, action="auto_apply").count() == 0
    ws.db.refresh(owner)
    assert owner.credits_balance == 50


def test_partial_preview_results_respect_privacy_and_inflight_limit(ws):  # noqa: F811
    headers, owner = _user(ws)
    _, other = _user(ws, "bob")
    ids = [_save(ws, owner, f"company-{i}") for i in range(4)]
    foreign = _save(ws, other, "private")
    unsaved = _job(ws, "https://jobs.lever.co/unsaved/one").id
    first = ws.client.post(PREPARE, headers=headers, json={"jobIds": [foreign, ids[0], unsaved]}).json()["items"]
    assert first[0]["error"]["code"] == "NOT_SAVED"
    assert first[1]["draftStatus"] == "reading"
    assert first[2]["error"] == first[0]["error"]
    results = ws.client.post(PREPARE, headers=headers, json={"jobIds": ids[1:]}).json()["items"]
    assert [item["draftStatus"] for item in results[:2]] == ["reading", "reading"]
    assert results[2]["error"]["code"] == "TOO_MANY"
    assert len(ws.queued) == 3


def test_timed_out_preview_frees_its_slot_and_a_late_task_skips_it(ws):  # noqa: F811
    headers, owner = _user(ws)
    ids = [_save(ws, owner, f"company-{i}") for i in range(4)]
    prepared = ws.client.post(PREPARE, headers=headers, json={"jobIds": ids[:3]}).json()["items"]
    stale_id = prepared[0]["draftId"]
    old = ws.db.get(ApplyDraft, stale_id)
    old.updated_at = datetime.utcnow() - timedelta(minutes=11)
    ws.db.commit()
    assert ws.client.post(PREPARE, headers=headers, json={"jobIds": [ids[-1]]}).json()["items"][0]["draftStatus"] == "reading"
    assert runs.prepare(ws.db, stale_id) == "skipped"
    assert ws.client.get(f"/api/apply/drafts/{stale_id}", headers=headers).json()["status"] == "failed"


def test_saved_job_reuses_existing_preview_started_from_pasted_link(ws):  # noqa: F811
    headers, owner = _user(ws)
    pasted = ws.client.post("/api/apply/drafts", headers=headers,
                            json={"url": "https://boards.greenhouse.io/northwind?gh_jid=1"}).json()
    saved = _save(ws, owner, "northwind")
    card = ws.client.get(LIST, headers=headers).json()["items"][0]
    assert card["jobId"] == saved and card["draftId"] == pasted["id"]
    assert ws.client.post(PREPARE, headers=headers, json={"jobIds": [saved]}).json()["items"][0]["draftId"] == pasted["id"]
    assert ws.queued == [("src.tasks.prepare_apply_draft", [pasted["id"]])]
