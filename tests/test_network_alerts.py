"""NET-18: in-app job alerts. Off by default, owner-scoped, never sent anywhere, "new" counted from the last look."""

from datetime import datetime, timedelta

import pytest

from src.core.models import Job, NetworkPreference
from src.jobify.network import alerts
from tests.test_network_directory import PREFIX, app, client, db, seeded  # noqa: F401  (shared fixtures)

URL = f"{PREFIX}/alerts"


@pytest.fixture
def catalog(db, seeded):  # noqa: F811
    now = datetime.utcnow()
    rows = [Job(job_id="al-1", title="Platform Engineer", company="Newest Employer", fetched_at=now - timedelta(days=1)),
            Job(job_id="al-2", title="Old Role", company="Newest Employer", fetched_at=now - timedelta(days=30)),
            Job(job_id="al-3", title="Elsewhere", company="Unknown Co", fetched_at=now - timedelta(days=1)),
            Job(job_id="al-4", title="Closed", company="Newest Employer", fetched_at=now - timedelta(days=1), expired_at=now)]
    db.add_all(rows)
    db.commit()
    return seeded, rows


@pytest.mark.asyncio
async def test_alerts_are_off_until_turned_on_and_list_recent_jobs_where_you_know_people(app, db, catalog, supabase_auth):  # noqa: F811
    (alice, bob), rows = catalog
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        off = await api.get(URL, headers=headers)
        assert off.status_code == 200 and off.headers["Cache-Control"] == "no-store"
        assert off.json() == {"enabled": False, "items": [], "newCount": 0, "windowDays": 14}
        on = (await api.put(URL, headers=headers, json={"enabled": True})).json()
        assert on["enabled"] is True
        assert [(i["title"], i["known"]) for i in on["items"]] == [("Platform Engineer", 1)]   # recent, open, known employer only
        assert on["newCount"] == 0                                              # turning on starts the count from now
        db.query(NetworkPreference).filter_by(user_id=alice.id).update({"alerts_seen_at": datetime.utcnow() - timedelta(days=2)})
        db.commit()
        again = (await api.get(URL, headers=headers)).json()
        assert again["newCount"] == 1 and again["items"][0]["isNew"] is True
        assert (await api.post(f"{URL}/seen", headers=headers)).status_code == 204
        assert (await api.get(URL, headers=headers)).json()["newCount"] == 0
        bob_view = (await api.get(URL, headers=supabase_auth.headers("bob", "bob@example.test"))).json()
        assert bob_view["enabled"] is False                                     # one user's setting is theirs alone
        assert (await api.put(URL, headers=headers, json={"enabled": "yes"})).status_code == 422
        assert (await api.put(URL, headers=headers, json={"enabled": False})).json()["items"] == []
        db.query(NetworkPreference).filter_by(user_id=alice.id).update({"alerts_seen_at": datetime.utcnow() - timedelta(days=2)})
        db.commit()
        assert (await api.put(URL, headers=headers, json={"enabled": True})).json()["newCount"] == 0
        assert (await api.delete(PREFIX, headers=headers)).status_code == 204
        assert (await api.get(URL, headers=headers)).json()["enabled"] is False


def test_the_alerts_module_sends_nothing_and_has_no_schedule():
    source = open(alerts.__file__, encoding="utf-8").read()
    imports = " ".join(line for line in source.splitlines() if line.startswith(("import ", "from ")))
    for word in ("smtp", "mail", "celery", "httpx", "requests", "push"):
        assert word not in imports, word
    from src import tasks
    assert not any("alert" in entry["task"] for entry in tasks.app.conf.beat_schedule.values())
