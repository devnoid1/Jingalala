"""Possible duplicates: exact name and employer, no conflicting LinkedIn profile, merged only on the owner's choice, nothing lost."""

import pytest

from src.core.models import (
    Application,
    ApplicationReferralEvent,
    NetworkEvidence,
    NetworkIdentity,
    NetworkPerson,
    NetworkSource,
    NetworkTag,
)
from src.jobify.network.referrals import _now
from tests.test_network_directory import PREFIX, app, client, db, seeded  # noqa: F401  (shared fixtures)


def person(db, user, name, company, *, note=None, profile=None, source=None):  # noqa: F811
    p = NetworkPerson(user_id=user.id, name=name, company=company, note=note)
    db.add(p)
    db.flush()
    source = source or NetworkSource(user_id=user.id, provider="google")
    if source.id is None:
        db.add(source)
        db.flush()
    ev = NetworkEvidence(user_id=user.id, person_id=p.id, source_id=source.id, source_key=f"k{p.id}", kind="imported",
                         name=name, company=company)
    db.add(ev)
    db.flush()
    if profile:
        db.add(NetworkIdentity(user_id=user.id, evidence_id=ev.id, kind="linkedin_url", value=profile))
    return p


@pytest.mark.asyncio
async def test_suggestions_need_the_same_name_and_employer_and_agreeing_profiles(app, db, seeded, supabase_auth):  # noqa: F811
    alice, bob = seeded
    a1 = person(db, alice, "Meera Iyer", "Globex")
    a2 = person(db, alice, "meera  iyer", "GLOBEX")                              # case differs, spacing differs: folded name differs
    a3 = person(db, alice, "Meera Iyer", "Globex", profile="https://www.linkedin.com/in/meera")
    person(db, alice, "Ravi Shah", "Initech", profile="https://www.linkedin.com/in/ravi-1")
    person(db, alice, "Ravi Shah", "Initech", profile="https://www.linkedin.com/in/ravi-2")   # two profiles: two people
    person(db, alice, "No Employer", "")
    person(db, alice, "No Employer", "")                                          # no employer: never suggested
    person(db, bob, "Meera Iyer", "Globex")                                       # Bob's contact is never in Alice's groups
    db.commit()
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        response = await api.get(f"{PREFIX}/duplicates", headers=headers)
    assert response.status_code == 200 and response.headers["Cache-Control"] == "no-store"
    groups = response.json()["groups"]
    assert [sorted(p["id"] for p in g["people"]) for g in groups] == [sorted([a1.id, a3.id])]
    assert a2.id not in {p["id"] for g in groups for p in g["people"]}


@pytest.mark.asyncio
async def test_merging_moves_every_record_tag_note_and_referral_step(app, db, seeded, supabase_auth):  # noqa: F811
    alice, bob = seeded
    keep = person(db, alice, "Meera Iyer", "Globex", note="Met at a meetup")
    other = person(db, alice, "Meera Iyer", "Globex", note="Ex-colleague of Ravi", profile="https://www.linkedin.com/in/meera")
    db.add_all([NetworkTag(user_id=alice.id, person_id=keep.id, label="Mentor", key="mentor"),
                NetworkTag(user_id=alice.id, person_id=other.id, label="mentor", key="mentor"),
                NetworkTag(user_id=alice.id, person_id=other.id, label="College friend", key="college friend")])
    application = Application(user_id=alice.id, company="Globex", position="Engineer")
    db.add(application)
    db.flush()
    db.add(ApplicationReferralEvent(user_id=alice.id, application_id=application.id, kind="requested", person_id=other.id,
                                    idempotency_key="dup-step-01", occurred_at=_now()))
    db.commit()
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        merged = await api.post(f"{PREFIX}/duplicates/merge", headers=headers, json={"keep": keep.id, "merge": [other.id]})
        assert merged.status_code == 200, merged.text[:200]
        detail = merged.json()
        assert detail["id"] == keep.id and detail["note"] == "Met at a meetup\n\nEx-colleague of Ravi"
        assert sorted(detail["tags"]) == ["College friend", "Mentor"]
        assert detail["evidence"]["total"] == 2                                   # both sources kept
        assert db.get(NetworkPerson, other.id) is None
        assert db.query(NetworkIdentity).filter_by(value="https://www.linkedin.com/in/meera").count() == 1
        assert db.query(ApplicationReferralEvent).filter_by(idempotency_key="dup-step-01").one().person_id == keep.id
        assert (await api.get(f"{PREFIX}/duplicates", headers=headers)).json()["groups"] == []


@pytest.mark.asyncio
async def test_a_merge_is_refused_unless_the_contacts_really_match_and_belong_to_the_owner(app, db, seeded, supabase_auth):  # noqa: F811
    alice, bob = seeded
    a = person(db, alice, "Meera Iyer", "Globex", profile="https://www.linkedin.com/in/meera-a")
    b = person(db, alice, "Meera Iyer", "Globex", profile="https://www.linkedin.com/in/meera-b")
    c = person(db, alice, "Meera Iyer", "Initech")
    d = person(db, alice, "Meera Iyer", "Globex", note="n" * 1500)
    e = person(db, alice, "Meera Iyer", "Globex", note="m" * 1500)
    theirs = person(db, bob, "Meera Iyer", "Globex")
    db.commit()
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        async def merge(keep, others):
            return await api.post(f"{PREFIX}/duplicates/merge", headers=headers, json={"keep": keep, "merge": others})
        assert (await merge(a.id, [b.id])).status_code == 409                    # different LinkedIn profiles
        assert (await merge(a.id, [c.id])).status_code == 409                    # different employer
        assert (await merge(d.id, [e.id])).status_code == 409                    # notes too long together
        assert (await merge(a.id, [theirs.id])).status_code == 404               # someone else's contact
        assert (await merge(a.id, [a.id])).status_code == 422                    # nothing to merge
        assert (await merge(a.id, [])).status_code == 422
    assert db.query(NetworkPerson).filter_by(user_id=alice.id, name="Meera Iyer").count() == 5   # nothing changed


@pytest.mark.asyncio
async def test_a_contact_without_an_employer_pairs_only_with_one_known_employer_and_keeps_it(app, db, seeded, supabase_auth):  # noqa: F811
    """LinkedIn exports since Dec 2026 have no employer: the same person from Google can supply it, never by guessing."""
    alice, _ = seeded
    linkedin = NetworkSource(user_id=alice.id, provider="linkedin")
    db.add(linkedin)
    db.flush()
    bare = person(db, alice, "Asha Rao", "", profile="https://www.linkedin.com/in/asha", source=linkedin)
    known = person(db, alice, "Asha Rao", "Globex")
    known.title = "Staff Engineer"
    person(db, alice, "Kiran Das", "", source=linkedin)                       # same name, two employers: ambiguous
    k1 = person(db, alice, "Kiran Das", "Initech")
    k2 = person(db, alice, "Kiran Das", "Initech")
    person(db, alice, "Kiran Das", "Umbrella")
    db.commit()
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        groups = (await api.get(f"{PREFIX}/duplicates", headers=headers)).json()["groups"]
        assert sorted(sorted(p["id"] for p in g["people"]) for g in groups) == sorted([sorted([bare.id, known.id]), sorted([k1.id, k2.id])])
        # Keep the LinkedIn contact: it takes the employer and title the other file knew.
        response = await api.post(f"{PREFIX}/duplicates/merge", headers=headers, json={"keep": bare.id, "merge": [known.id]})
        assert response.status_code == 200, response.text
        # Two employer-less contacts can't be merged (a name alone is too weak).
        a = person(db, alice, "Lone Name", "")
        b = person(db, alice, "Lone Name", "")
        db.commit()
        refused = await api.post(f"{PREFIX}/duplicates/merge", headers=headers, json={"keep": a.id, "merge": [b.id]})
        assert refused.status_code == 409
    db.expire_all()
    kept = db.get(NetworkPerson, bare.id)
    assert (kept.company, kept.title) == ("Globex", "Staff Engineer")
    assert db.get(NetworkPerson, known.id) is None
    assert db.query(NetworkEvidence).filter_by(person_id=bare.id).count() == 2
