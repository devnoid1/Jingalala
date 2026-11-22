"""Download your Network data: owner-scoped, paged, complete, and nothing beyond the user's own rows."""

import pytest

from src.core.models import Application, ApplicationReferralEvent, NetworkTag
from src.jobify.network import export
from src.jobify.network.referrals import _now
from tests.test_network_directory import PREFIX, app, client, db, seeded  # noqa: F401  (shared fixtures)


@pytest.mark.asyncio
async def test_contacts_export_carries_notes_tags_links_and_sources_for_the_owner_only(app, db, seeded, supabase_auth):  # noqa: F811
    alice, bob = seeded
    db.add(NetworkTag(user_id=alice.id, person_id=810002, label="Mentor", key="mentor"))
    db.commit()
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        await api.patch(f"{PREFIX}/contacts/810002", headers=headers, json={"note": "Ask about the platform team"})
        response = await api.get(f"{PREFIX}/export/contacts", headers=headers)
        assert response.status_code == 200 and response.headers["Cache-Control"] == "no-store"
        data = response.json()
        assert data["next"] is None
        by_name = {row["name"]: row for row in data["items"]}
        assert set(by_name) == {"Current Name", "One-source Person"}
        current = by_name["Current Name"]
        assert current["tags"] == ["Mentor"] and current["note"] == "Ask about the platform team"
        assert current["linkedin"] == "https://www.linkedin.com/in/sample-alice"
        assert current["sources"] == ["CSV import", "LinkedIn export"]
        assert "Bob" not in response.text and "sample-bob" not in response.text
        bob_data = (await api.get(f"{PREFIX}/export/contacts", headers=supabase_auth.headers("bob", "bob@example.test"))).json()
        assert [row["name"] for row in bob_data["items"]] == ["Bob’s Contact"]
        assert (await api.get(f"{PREFIX}/export/contacts")).status_code == 401
        assert (await api.get(f"{PREFIX}/export/contacts", headers=headers, params={"after": -1})).status_code == 422


def test_contacts_export_pages_by_id_without_gaps_or_repeats(db, seeded):  # noqa: F811
    alice, _ = seeded
    seen, after = [], 0
    while True:
        page = export.contacts_page(db, alice, after, limit=1)
        seen += [row["name"] for row in page["items"]]
        if page["next"] is None:
            break
        after = page["next"]
    assert sorted(seen) == ["Current Name", "One-source Person"] and len(seen) == len(set(seen))


@pytest.mark.asyncio
async def test_referral_steps_export_keeps_history_and_leaves_out_bookkeeping_rows(app, db, seeded, supabase_auth):  # noqa: F811
    alice, bob = seeded
    mine = Application(user_id=alice.id, company="Acme", position="Engineer")
    theirs = Application(user_id=bob.id, company="Bob Co", position="Secret")
    db.add_all([mine, theirs])
    db.flush()
    first = ApplicationReferralEvent(user_id=alice.id, application_id=mine.id, kind="requested", person_id=810002,
                                     idempotency_key="exp-1-key", occurred_at=_now())
    db.add(first)
    db.flush()
    db.add_all([ApplicationReferralEvent(user_id=alice.id, application_id=mine.id, kind="retracted", target_id=first.id,
                                         idempotency_key="exp-2-key", occurred_at=_now()),
                ApplicationReferralEvent(user_id=alice.id, application_id=mine.id, kind="dismissed", target_id=first.id,
                                         idempotency_key="exp-3-key", occurred_at=_now()),
                ApplicationReferralEvent(user_id=bob.id, application_id=theirs.id, kind="requested",
                                         idempotency_key="exp-4-key", occurred_at=_now())])
    db.commit()
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        data = (await api.get(f"{PREFIX}/export/referral-steps", headers=headers)).json()
    assert [(row["kind"], row["company"], row["contact"]) for row in data["items"]] == [("requested", "Acme", "Current Name"),
                                                                                         ("retracted", "Acme", "")]
    assert data["items"][1]["corrects"] == data["items"][0]["step"] and data["next"] is None
    assert "Bob Co" not in str(data)


def test_the_export_module_only_reads():
    source = open(export.__file__, encoding="utf-8").read()
    for word in ("db.add", "db.commit", "delete(", "update(", "capture(", "httpx", "smtp"):
        assert word not in source, word
