"""Simulate broker failure, delayed messages and worker loss without real employer writes."""
from datetime import datetime, timedelta

from src.core.models import Application
from src.core.models.apply import ApplyDraft
from src.jobify.apply import drafts, handoff, runs
from src.jobify.apply.forms import portals
from src.services import task_dispatch
from tests.test_apply_drafts import _job, _report, _stub_engines, _user, ws  # noqa: F401


def test_relay_recovers_both_stages_without_recharging_or_replaying(ws, monkeypatch):  # noqa: F811
    headers, user = _user(ws)
    job = _job(ws)
    monkeypatch.setattr(task_dispatch, "send", lambda *args, **kw: False)
    response = ws.client.post("/api/apply/drafts", headers=headers, json={"jobId": job.id, "apply": True})
    assert response.status_code == 200
    draft = ws.db.get(ApplyDraft, response.json()["id"])
    assert draft.status == "reading" and not handoff.recover(ws.db)["published"]
    messages = []

    def recover_one(phase):
        draft.updated_at = datetime.utcnow() - timedelta(minutes=4)
        ws.db.commit()
        assert handoff.recover(ws.db)["unavailable"] == 1
        with monkeypatch.context() as m:
            m.setattr(task_dispatch, "send", lambda name, **kw: messages.append((name, kw)) or True)
            assert handoff.recover(ws.db)["published"] == 1
        task, message = messages[-1]
        assert task == handoff.TASKS[phase]
        assert message == {"args": [draft.id], "kwargs": {"version": draft.updated_at.isoformat()},
                           "queue": "apply", "expires": 180}
        return message["kwargs"]["version"]

    report = _report()
    report.fields = report.fields[:2]
    _stub_engines(monkeypatch, report)
    read_version = recover_one("reading")
    assert runs.prepare(ws.db, draft.id, read_version) == "submitting"
    assert runs.prepare(ws.db, draft.id, read_version) == "skipped"
    assert user.credits_balance == 40
    assert runs.submit(ws.db, draft.id, read_version) == "skipped"
    send_version = recover_one("submitting")
    assert runs.submit(ws.db, draft.id, send_version) == "submitted"
    assert runs.submit(ws.db, draft.id, send_version) == "skipped"
    assert user.credits_balance == 40 and ws.db.query(Application).count() == 1


def test_abandoned_send_is_never_republished_and_settles_without_polling(ws, monkeypatch):  # noqa: F811
    h, user = _user(ws)
    job = _job(ws)
    d = ws.client.post("/api/apply/drafts", headers=h, json={"jobId": job.id, "apply": True}).json()
    report = _report()
    report.fields = report.fields[:2]
    _stub_engines(monkeypatch, report)
    assert runs.prepare(ws.db, d["id"]) == "submitting"
    row = ws.db.get(ApplyDraft, d["id"])
    assert handoff.claim(ws.db, row.id, "submitting", row.updated_at.isoformat())
    row.updated_at = datetime.utcnow() - timedelta(minutes=5)
    ws.db.commit()
    assert not handoff.recover(ws.db)["published"]
    row.updated_at -= timedelta(minutes=6)
    ws.db.commit()
    assert handoff.recover(ws.db)["expired"] == 1
    assert row.status == "unverified" and user.credits_balance == 50
    assert not handoff.recover(ws.db)["expired"] and len(ws.queued) == 2


def test_only_current_reader_can_retire_a_closed_posting(ws):  # noqa: F811
    h, _ = _user(ws)
    job = _job(ws)
    d = ws.client.post("/api/apply/drafts", headers=h, json={"jobId": job.id}).json()
    row = ws.db.get(ApplyDraft, d["id"])
    version = row.updated_at.isoformat()
    lease = handoff.claim(ws.db, row.id, "reading", version)
    assert lease and not handoff.claim(ws.db, row.id, "reading", version)
    report = _report(ok=False)
    report.error = portals.CLOSED
    assert not drafts.store_read(ws.db, row, report, lease=datetime.fromisoformat(version))
    assert job.expired_at is None
    assert drafts.store_read(ws.db, row, report, lease=lease)
    assert job.expired_at and row.status == "failed"
    assert ws.client.post("/api/apply/drafts", headers=h, json={"jobId": job.id}).status_code == 409


def test_only_owner_can_deliver_pending_worker_notice_and_only_once(ws, monkeypatch):  # noqa: F811
    from src.jobify.apply import notify

    h, owner = _user(ws)
    other, _ = _user(ws, "second")
    job = _job(ws)
    monkeypatch.setattr(notify.inbox, "sending_configured", lambda: False)
    d = ws.client.post("/api/apply/drafts", headers=h, json={"jobId": job.id, "apply": True}).json()
    _stub_engines(monkeypatch, _report())
    assert runs.prepare(ws.db, d["id"]) == "awaiting_answers"
    path = f"/api/apply/drafts/{d['id']}"
    assert ws.client.get(path, headers=h).json()["noticePending"]
    mail = []
    monkeypatch.setattr(notify.inbox, "sending_configured", lambda: True)
    monkeypatch.setattr(notify.inbox, "_smtp_send", mail.append)
    assert ws.client.post(path + "/notice").status_code == 401
    assert ws.client.post(path + "/notice", headers=other).status_code == 404
    assert not mail
    assert ws.client.post(path + "/notice", headers=h).json()["sent"]
    assert not ws.client.post(path + "/notice", headers=h).json()["sent"]
    assert len(mail) == 1 and mail[0]["To"] == owner.email
    assert not ws.client.get(path, headers=h).json()["noticePending"]
    assert owner.credits_balance == 50


def test_celery_envelope_roundtrips_through_dedicated_queue(monkeypatch):
    from types import SimpleNamespace

    from celery import Celery

    broker = Celery("apply-test", broker="memory://", set_as_current=False)
    monkeypatch.setattr(task_dispatch, "_producer", lambda: broker)
    row = SimpleNamespace(id=123, status="reading", updated_at=datetime.utcnow())
    try:
        assert handoff.publish(row, "reading")
        with broker.connection_for_read() as connection, connection.SimpleQueue("apply") as queue:
            msg = queue.get(block=False)
            assert msg.headers["task"] == "src.tasks.prepare_apply_draft"
            assert msg.payload[:2] == [[123], {"version": row.updated_at.isoformat()}]
            assert msg.headers["expires"]
            msg.ack()
    finally:
        broker.close()


def test_repeated_reader_loss_eventually_stops(ws):  # noqa: F811
    headers, user = _user(ws)
    job = _job(ws)
    response = ws.client.post("/api/apply/drafts", headers=headers, json={"jobId": job.id, "apply": True})
    draft = ws.db.get(ApplyDraft, response.json()["id"])
    for _ in range(2):
        assert handoff.claim(ws.db, draft.id, "reading", draft.updated_at.isoformat())
        draft.updated_at -= timedelta(minutes=4)
        ws.db.commit()
    assert not handoff.recover(ws.db)["published"]
    assert not handoff.claim(ws.db, draft.id, "reading", draft.updated_at.isoformat())
    draft.updated_at -= timedelta(minutes=7)
    ws.db.commit()
    assert handoff.recover(ws.db)["expired"] == 1
    assert draft.status == "failed" and draft.notice_pending and user.credits_balance == 50
