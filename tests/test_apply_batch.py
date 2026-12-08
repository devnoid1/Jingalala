"""Reviewed batch submissions reuse approval, policy and one-send semantics."""

import pytest

from src.core.models import CreditTransaction
from src.jobify.apply import runs
from src.services import task_dispatch
from tests.test_apply_drafts import _approve, _job, _stub_engines, _user, ws  # noqa: F401

PATH = "/api/apply/drafts/batch-submit"


def _approved_draft(workspace, monkeypatch, headers, slug):
    job = _job(workspace, f"https://job-boards.greenhouse.io/{slug}/jobs/1")
    job.company = slug
    workspace.db.commit()
    created = workspace.client.post("/api/apply/drafts", headers=headers, json={"jobId": job.id}).json()
    _stub_engines(monkeypatch)
    runs.prepare(workspace.db, created["id"])
    draft = workspace.client.get(f"/api/apply/drafts/{created['id']}", headers=headers).json()
    return _approve(workspace, headers, draft)


def _payload(*drafts, confirm=True, credits=None):
    return {
        "items": [{"draftId": draft["id"], "revision": draft["revision"]} for draft in drafts],
        "expectedCredits": credits if credits is not None else sum(draft["cost"] for draft in drafts),
        "confirm": confirm,
    }


def _ledger(workspace, user):
    return (workspace.db.query(CreditTransaction).filter_by(user_id=user.id)
            .filter(CreditTransaction.action.in_(("auto_apply", "auto_apply_refund")))
            .order_by(CreditTransaction.id).all())


def _send_ids(workspace):
    return [ids[0] for task, ids in workspace.queued if task == "src.tasks.submit_apply_draft"]


def test_batch_charges_each_approved_draft_once_and_can_be_replayed(ws, monkeypatch):  # noqa: F811
    headers, user = _user(ws)
    first = _approved_draft(ws, monkeypatch, headers, "northwind")
    second = _approved_draft(ws, monkeypatch, headers, "southwind")
    payload = _payload(first, second)

    result = ws.client.post(PATH, headers=headers, json=payload)
    assert result.json() == {"items": [
        {"draftId": first["id"], "status": "queued"},
        {"draftId": second["id"], "status": "queued"},
    ], "creditsReserved": 20}
    assert runs.submit(ws.db, first["id"]) == "submitted"

    replay = ws.client.post(PATH, headers=headers, json=payload)
    assert [item["status"] for item in replay.json()["items"]] == ["already_started", "already_started"]
    assert replay.json()["creditsReserved"] == 0
    assert _send_ids(ws) == [first["id"], second["id"]]
    assert [(row.amount, row.reference_id) for row in _ledger(ws, user)] == [
        (-10, f"apply_draft:{first['id']}"),
        (-10, f"apply_draft:{second['id']}"),
    ]
    ws.db.refresh(user)
    assert user.credits_balance == 30


@pytest.mark.parametrize(("failure", "status", "code"), [
    ("stale", 409, "NOT_APPROVED"),
    ("daily_cap", 409, "DAILY_CAP"),
    ("balance", 402, "CREDITS_REQUIRED"),
    ("foreign", 404, "NOT_FOUND"),
])
def test_batch_rejects_the_whole_selection_before_dispatch(ws, monkeypatch, failure, status, code):  # noqa: F811
    headers, user = _user(ws, credits=15 if failure == "balance" else 50)
    first = _approved_draft(ws, monkeypatch, headers, "northwind")
    second_headers = _user(ws, name="bob")[0] if failure == "foreign" else headers
    second = _approved_draft(ws, monkeypatch, second_headers, "southwind")
    if failure == "stale":
        ws.client.put(f"/api/apply/drafts/{second['id']}/fields", headers=headers,
                      json={"revision": second["revision"], "values": [{"index": 3, "value": "Updated answer"}]})
    if failure == "daily_cap":
        assert ws.client.put("/api/apply/settings", headers=headers, json={"daily_cap": 1}).status_code == 200
    ws.db.autoflush = False  # match production sessions

    response = ws.client.post(PATH, headers=headers, json=_payload(first, second))
    assert response.status_code == status, response.text
    assert response.json()["error"]["code"] == code
    assert _send_ids(ws) == []
    assert _ledger(ws, user) == []
    assert ws.client.get(f"/api/apply/drafts/{first['id']}", headers=headers).json()["status"] == "approved"
    ws.db.refresh(user)
    assert user.credits_balance == (15 if failure == "balance" else 50)


def test_batch_requires_explicit_confirmation_unique_drafts_and_current_price(ws, monkeypatch):  # noqa: F811
    headers, user = _user(ws)
    draft = _approved_draft(ws, monkeypatch, headers, "northwind")
    assert ws.client.post(PATH, json=_payload(draft)).status_code == 401
    assert ws.client.post(PATH, headers=headers, json=_payload(draft, confirm=False)).status_code == 422
    assert ws.client.post(PATH, headers=headers, json=_payload(draft, draft)).status_code == 422
    wrong_price = ws.client.post(PATH, headers=headers, json=_payload(draft, credits=0))
    assert wrong_price.status_code == 409
    assert wrong_price.json()["error"]["code"] == "PRICE_CHANGED"
    assert _send_ids(ws) == []
    assert _ledger(ws, user) == []


def test_batch_reports_broker_failure_and_refunds_only_the_affected_draft(ws, monkeypatch):  # noqa: F811
    headers, user = _user(ws)
    first = _approved_draft(ws, monkeypatch, headers, "northwind")
    second = _approved_draft(ws, monkeypatch, headers, "southwind")
    send = task_dispatch.send

    def fail_second(task, args=(), **kw):
        if task == "src.tasks.submit_apply_draft" and args == [second["id"]]:
            return False
        return send(task, args, **kw)

    monkeypatch.setattr(task_dispatch, "send", fail_second)
    result = ws.client.post(PATH, headers=headers, json=_payload(first, second))
    assert [item["status"] for item in result.json()["items"]] == ["queued", "queue_failed"]
    assert result.json()["creditsReserved"] == 10
    assert _send_ids(ws) == [first["id"]]
    assert [row.amount for row in _ledger(ws, user)] == [-10, -10, 10]
    assert ws.client.get(f"/api/apply/drafts/{second['id']}", headers=headers).json()["status"] == "approved"
    ws.db.refresh(user)
    assert user.credits_balance == 40
