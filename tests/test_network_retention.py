"""Owner's retention rule: imported contacts are deleted after 90 days without sign-in, and kept otherwise."""

from datetime import datetime, timedelta

import pytest

from src.core.config import settings
from src.core.models import Application, ApplicationReferralEvent, NetworkPerson, NetworkSource, User
from src.core.models.network import NetworkCompanyAlias
from src.jobify.network import retention
from tests.test_network_directory import PREFIX, app, client, db, seeded  # noqa: F401  (shared fixtures)

NOW = datetime(2027, 3, 1, 12, 0)


@pytest.mark.asyncio
async def test_signing_in_records_the_day_at_most_once_a_day(app, db, seeded, supabase_auth):  # noqa: F811
    alice, _ = seeded
    headers = supabase_auth.headers("alice", "alice@example.test")
    assert alice.last_active_at is None
    async with client(app) as api:
        assert (await api.get(f"{PREFIX}/sources", headers=headers)).status_code == 200
        db.expire_all()
        first = db.get(User, alice.id).last_active_at
        assert first is not None and abs((datetime.utcnow() - first).total_seconds()) < 60
        await api.get(f"{PREFIX}/sources", headers=headers)
        db.expire_all()
        assert db.get(User, alice.id).last_active_at == first                     # no second write the same day
        db.query(User).filter_by(id=alice.id).update({"last_active_at": datetime.utcnow() - timedelta(days=3)})
        db.commit()
        await api.get(f"{PREFIX}/sources", headers=headers)
        db.expire_all()
        assert db.get(User, alice.id).last_active_at > first - timedelta(seconds=1)


def test_only_accounts_unused_for_90_days_lose_their_network_data(db, seeded):  # noqa: F811
    alice, bob = seeded
    alice.last_active_at = NOW - timedelta(days=91)
    bob.last_active_at = NOW - timedelta(days=89)
    application = Application(user_id=alice.id, company="Acme", position="Engineer")
    db.add_all([application, NetworkCompanyAlias(user_id=alice.id, first_name="IBM", second_name="International Business Machines",
                                                 first_key="ibm", second_key="international business machines")])
    db.flush()
    db.add(ApplicationReferralEvent(user_id=alice.id, application_id=application.id, kind="requested", person_id=810002,
                                    idempotency_key="keep-this-step", occurred_at=NOW - timedelta(days=100)))
    db.commit()
    assert [u.id for u in retention.inactive_owners(db, NOW)] == [alice.id]
    assert retention.purge_inactive(db, NOW) == 1
    assert db.query(NetworkPerson).filter_by(user_id=alice.id).count() == 0
    assert db.query(NetworkSource).filter_by(user_id=alice.id).count() == 0
    assert db.query(NetworkCompanyAlias).filter_by(user_id=alice.id).count() == 0
    assert db.query(NetworkPerson).filter_by(user_id=bob.id).count() == 1           # 89 days: kept
    step = db.query(ApplicationReferralEvent).filter_by(idempotency_key="keep-this-step").one()
    assert step.person_id is None                                                   # the application history stays
    assert db.get(Application, application.id) is not None
    assert retention.purge_inactive(db, NOW) == 0                                   # nothing left to remove


def test_an_unknown_last_visit_or_a_switched_off_rule_deletes_nothing(db, seeded, monkeypatch):  # noqa: F811
    alice, bob = seeded
    alice.last_active_at = None
    bob.last_active_at = NOW - timedelta(days=400)
    db.commit()
    monkeypatch.setattr(settings, "network_inactive_days", 0)
    assert retention.purge_inactive(db, NOW) == 0
    monkeypatch.setattr(settings, "network_inactive_days", 90)
    assert [u.id for u in retention.inactive_owners(db, NOW)] == [bob.id]            # NULL is never treated as inactive


def test_the_retention_sweep_runs_daily_and_sends_nothing():
    from src import tasks
    entry = next(e for e in tasks.app.conf.beat_schedule.values() if e["task"] == "src.tasks.expire_inactive_network_data")
    assert str(entry["schedule"]).startswith("<crontab: 20 4 ")
    source = open("src/jobify/network/retention.py", encoding="utf-8").read()
    for word in ("smtp", "send(", "capture(", "httpx"):
        assert word not in source
