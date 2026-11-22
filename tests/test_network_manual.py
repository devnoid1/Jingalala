"""NET-14: contacts, notes and tags written by the user, and function/level inferred from titles, kept apart from claims."""

import pytest

from src.core.config import settings
from src.core.models import NetworkEvidence, NetworkPerson, NetworkSource, NetworkTag
from src.core.network_titles import infer
from src.jobify.network.service import delete_directory, delete_source
from tests.test_network_directory import PREFIX, app, client, db, seeded  # noqa: F401  (shared fixtures)


def test_titles_are_read_by_whole_words_and_an_odd_title_is_left_alone():
    assert infer("Senior Software Engineer") == ("engineering", "senior")
    assert infer("Engineering Manager") == ("engineering", "manager")
    assert infer("Head of Talent Acquisition") == ("people", "director")
    assert infer("Co-founder & CEO") == (None, "founder")
    assert infer("Chief of Staff") == ("operations", "individual")              # not a C-suite title
    assert infer("Chief Product Officer") == ("product", "executive")
    assert infer("Sales Engineer") == ("sales", "individual")
    assert infer("Data Engineer") == ("data", "individual")
    assert infer("Chairman") == (None, None)                                   # "ai" inside a word never counts
    assert infer("Upm Specialist") == (None, None)                             # nor does "pm"
    assert infer(None) == infer("") == (None, None)


@pytest.mark.asyncio
async def test_a_contact_added_by_hand_is_labelled_private_and_editable(app, db, seeded, supabase_auth):  # noqa: F811
    alice, bob = seeded
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        made = await api.post(f"{PREFIX}/contacts", headers=headers, json={
            "name": "  Meera Iyer ", "company": "Globex", "title": "Engineering Manager", "profileUrl": "linkedin.com/in/meera-example",
            "note": "Met at the 2019 hackathon.", "tags": ["College friend", "college FRIEND", " Mentor "]})
        assert made.status_code == 201 and made.headers["Cache-Control"] == "no-store"
        person = made.json()
        assert (person["name"], person["company"], person["addedByYou"]) == ("Meera Iyer", "Globex", True)
        assert person["tags"] == ["College friend", "Mentor"]                  # duplicates ignoring case dropped
        assert person["inferred"] == {"function": "engineering", "level": "manager", "label": "Engineering · Manager or lead"}
        assert person["note"] == "Met at the 2019 hackathon." and person["evidence"]["items"][0]["kind"] == "manual"
        pid = person["id"]
        source = db.query(NetworkSource).filter_by(user_id=alice.id, provider="manual").one()
        again = await api.post(f"{PREFIX}/contacts", headers=headers, json={"name": "Second Person"})
        assert db.query(NetworkSource).filter_by(user_id=alice.id, provider="manual").count() == 1   # one "Added by you" row
        assert (await api.post(f"{PREFIX}/contacts", headers=headers, json={"name": "Dup", "profileUrl": "https://www.linkedin.com/in/meera-example"})).status_code == 409
        assert (await api.post(f"{PREFIX}/contacts", headers=headers, json={"name": "X", "profileUrl": "https://example.test/me"})).status_code == 422
        assert (await api.post(f"{PREFIX}/contacts", headers=headers, json={"name": "   "})).status_code == 422
        changed = (await api.patch(f"{PREFIX}/contacts/{pid}", headers=headers, json={"title": "Director of Engineering", "tags": []})).json()
        assert changed["title"] == "Director of Engineering" and changed["inferred"]["level"] == "director" and changed["tags"] == []
        assert db.query(NetworkEvidence).filter_by(person_id=pid).one().title == "Director of Engineering"   # provenance kept in step
        assert changed["note"] == "Met at the 2019 hackathon."                   # untouched fields stay
        bob_h = supabase_auth.headers("bob", "bob@example.test")
        for call in (api.get(f"{PREFIX}/contacts/{pid}", headers=bob_h), api.patch(f"{PREFIX}/contacts/{pid}", headers=bob_h, json={"note": "x"})):
            assert (await call).status_code == 404
        assert source.id and again.status_code == 201


@pytest.mark.asyncio
async def test_imported_facts_stay_as_imported_but_notes_and_tags_work_on_anyone(app, db, seeded, supabase_auth):  # noqa: F811
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        refused = await api.patch(f"{PREFIX}/contacts/810002", headers=headers, json={"company": "Somewhere Else"})
        assert refused.status_code == 409 and "came from an import" in refused.json()["error"]["message"]
        ok = (await api.patch(f"{PREFIX}/contacts/810002", headers=headers, json={"note": "Ask about the platform team", "tags": ["Ex-colleague"]})).json()
        assert ok["company"] == "Newest Employer" and ok["note"] == "Ask about the platform team" and ok["addedByYou"] is False
        for body in ({"tags": [f"t{n}" for n in range(11)]}, {"tags": ["x" * 41]}, {"note": "n" * 2001}):
            assert (await api.patch(f"{PREFIX}/contacts/810002", headers=headers, json=body)).status_code == 422, body
        listing = (await api.post(f"{PREFIX}/contacts/search", headers=headers, json={"tag": "EX-COLLEAGUE"})).json()
        assert [p["id"] for p in listing["items"]] == [810002] and listing["items"][0]["hasNote"] is True
        assert "note" not in listing["items"][0]                                 # the text itself only on the detail view
        assert (await api.get(f"{PREFIX}/tags", headers=headers)).json() == {"items": [{"key": "ex-colleague", "label": "Ex-colleague", "contacts": 1}]}
        bob_h = supabase_auth.headers("bob", "bob@example.test")
        assert (await api.get(f"{PREFIX}/tags", headers=bob_h)).json() == {"items": []}
        assert (await api.post(f"{PREFIX}/contacts/search", headers=bob_h, json={"tag": "ex-colleague"})).json()["total"] == 0


@pytest.mark.asyncio
async def test_function_and_level_filters_use_the_inference_only(app, db, seeded, supabase_auth):  # noqa: F811
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        for name, title in (("Eng One", "Staff Engineer"), ("Rec Two", "Senior Recruiter"), ("Blank Three", None)):
            await api.post(f"{PREFIX}/contacts", headers=headers, json={"name": name, "title": title})
        names = lambda r: sorted(p["name"] for p in r.json()["items"])  # noqa: E731
        assert names(await api.post(f"{PREFIX}/contacts/search", headers=headers, json={"function": "engineering"})) == ["Eng One"]
        assert names(await api.post(f"{PREFIX}/contacts/search", headers=headers, json={"level": "senior"})) == ["Eng One", "Rec Two"]
        assert names(await api.post(f"{PREFIX}/contacts/search", headers=headers, json={"source": "manual"})) == ["Blank Three", "Eng One", "Rec Two"]
        assert (await api.post(f"{PREFIX}/contacts/search", headers=headers, json={"function": "astronaut"})).status_code == 422
        blank = next(p for p in (await api.get(f"{PREFIX}/contacts?pageSize=50", headers=headers)).json()["items"] if p["name"] == "Blank Three")
        assert blank["inferred"] is None and blank["title"] is None


@pytest.mark.asyncio
async def test_the_contact_cap_applies_to_hand_added_contacts(app, db, seeded, supabase_auth, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "network_max_contacts", 2)                   # Alice already has 2
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        assert (await api.post(f"{PREFIX}/contacts", headers=headers, json={"name": "One Too Many"})).status_code == 409


def test_deleting_contacts_takes_their_notes_and_tags_with_them(db, seeded):  # noqa: F811
    alice, bob = seeded
    db.add_all([NetworkTag(user_id=alice.id, person_id=810003, label="Gym", key="gym"),
                NetworkTag(user_id=alice.id, person_id=810002, label="Mentor", key="mentor"),
                NetworkTag(user_id=bob.id, person_id=810004, label="Mentor", key="mentor")])
    db.commit()
    delete_source(db, alice, 810005)                       # removes the one-source person 810003, keeps 810002
    assert {(t.person_id, t.key) for t in db.query(NetworkTag)} == {(810002, "mentor"), (810004, "mentor")}
    delete_directory(db, alice)
    assert {(t.user_id, t.key) for t in db.query(NetworkTag)} == {(bob.id, "mentor")}
    assert db.query(NetworkPerson).filter_by(user_id=alice.id).count() == 0


@pytest.mark.asyncio
async def test_bulk_tagging_adds_and_removes_one_tag_across_many_contacts(app, db, seeded, supabase_auth):  # noqa: F811
    alice, bob = seeded
    full = NetworkPerson(user_id=alice.id, name="Full Tags", company="X")
    db.add(full)
    db.flush()
    db.add_all([NetworkTag(user_id=alice.id, person_id=full.id, label=f"t{n}", key=f"t{n}") for n in range(10)])
    db.add(NetworkTag(user_id=alice.id, person_id=810002, label="College friend", key="college friend"))
    db.commit()
    headers = supabase_auth.headers("alice", "alice@example.test")
    url = f"{PREFIX}/contacts/tags"
    async with client(app) as api:
        added = await api.post(url, headers=headers, json={"personIds": [810002, 810003, full.id], "add": "  college   FRIEND "})
        assert added.status_code == 200 and added.json() == {"changed": 1, "skipped": 1}     # 810002 had it; the full one is skipped
        tagged = (await api.post(f"{PREFIX}/contacts/search", headers=headers, json={"tag": "college friend"})).json()
        assert sorted(p["id"] for p in tagged["items"]) == [810002, 810003]
        assert db.query(NetworkTag).filter_by(person_id=full.id).count() == 10                 # never trimmed
        removed = await api.post(url, headers=headers, json={"personIds": [810002, 810003], "remove": "College Friend"})
        assert removed.json() == {"changed": 2, "skipped": 0}
        assert (await api.post(url, headers=headers, json={"personIds": [810002, 810004], "add": "x"})).status_code == 404   # Bob's contact
        for body in ({"personIds": [810002], "add": "a", "remove": "b"}, {"personIds": [810002]}, {"personIds": [], "add": "a"},
                     {"personIds": list(range(1, 102)), "add": "a"}, {"personIds": [810002], "add": "   "}, {"personIds": [810002], "add": "x" * 41}):
            assert (await api.post(url, headers=headers, json=body)).status_code == 422, body
    assert db.query(NetworkTag).filter_by(user_id=bob.id).count() == 0


@pytest.mark.asyncio
async def test_tags_can_be_renamed_merged_and_deleted_everywhere_for_the_owner_only(app, db, seeded, supabase_auth):  # noqa: F811
    alice, bob = seeded
    db.add_all([NetworkTag(user_id=alice.id, person_id=810002, label="College", key="college"),
                NetworkTag(user_id=alice.id, person_id=810003, label="College", key="college"),
                NetworkTag(user_id=alice.id, person_id=810002, label="Uni friend", key="uni friend"),
                NetworkTag(user_id=bob.id, person_id=810004, label="College", key="college")])
    db.commit()
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        renamed = await api.post(f"{PREFIX}/tags/rename", headers=headers, json={"key": "college", "label": "College friend"})
        assert renamed.status_code == 200 and renamed.json() == {"key": "college friend", "label": "College friend", "contacts": 2}
        # merge: renaming "uni friend" into the existing "college friend" leaves one tag per contact
        merged = await api.post(f"{PREFIX}/tags/rename", headers=headers, json={"key": "Uni Friend", "label": "college friend"})
        assert merged.status_code == 200
        assert sorted((t.person_id, t.label) for t in db.query(NetworkTag).filter_by(user_id=alice.id)) == [
            (810002, "college friend"), (810003, "college friend")]
        assert (await api.post(f"{PREFIX}/tags/delete", headers=headers, json={"key": "COLLEGE friend"})).json() == {"removed": 2}
        assert db.query(NetworkTag).filter_by(user_id=alice.id).count() == 0
        assert db.query(NetworkPerson).filter_by(user_id=alice.id).count() == 2           # the contacts stay
        assert (await api.post(f"{PREFIX}/tags/delete", headers=headers, json={"key": "college"})).status_code == 404
        assert (await api.post(f"{PREFIX}/tags/rename", headers=headers, json={"key": "nope", "label": "x"})).status_code == 404
        assert (await api.post(f"{PREFIX}/tags/rename", headers=headers, json={"key": "x", "label": "y" * 41})).status_code == 422
    assert db.query(NetworkTag).filter_by(user_id=bob.id, key="college").count() == 1     # Bob's tag untouched


@pytest.mark.asyncio
async def test_contacts_can_be_sorted_by_name_newest_or_employer(app, db, seeded, supabase_auth):  # noqa: F811
    alice, _ = seeded
    db.add_all([NetworkPerson(user_id=alice.id, name="zoë Adams", company="Beta"),
                NetworkPerson(user_id=alice.id, name="Ann Lee", company=None),
                NetworkPerson(user_id=alice.id, name="Bob Ray", company="Acme")])
    db.commit()
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        async def names(sort, search=False):
            if search:
                r = await api.post(f"{PREFIX}/contacts/search?pageSize=50", headers=headers, json={"search": "", "tag": "", "sort": sort, "source": None})
            else:
                r = await api.get(f"{PREFIX}/contacts", headers=headers, params={"pageSize": 50, "sort": sort})
            assert r.status_code == 200, r.text[:200]
            return [p["name"] for p in r.json()["items"]]
        assert await names("name") == ["Ann Lee", "Bob Ray", "Current Name", "One-source Person", "zoë Adams"]   # case-insensitive
        # Newest saved first. Compare only the contacts added here: the seeded ones use fixed ids, which on PostgreSQL don't
        # advance the id sequence, so they can sort ahead of rows added later. In real use every id comes from the sequence.
        added = ["zoë Adams", "Ann Lee", "Bob Ray"]
        assert [n for n in await names("recent") if n in added] == ["Bob Ray", "Ann Lee", "zoë Adams"]
        by_company = await names("company")
        assert by_company[:3] == ["Bob Ray", "zoë Adams", "Current Name"] and set(by_company[3:]) == {"Ann Lee", "One-source Person"}
        assert await names("recent", search=True) == await names("recent")
        assert (await api.get(f"{PREFIX}/contacts", headers=headers, params={"sort": "salary"})).status_code == 422


@pytest.mark.asyncio
async def test_private_notes_are_searchable_by_their_owner_only_and_flagged(app, db, seeded, supabase_auth):  # noqa: F811
    alice, bob = seeded
    headers = supabase_auth.headers("alice", "alice@example.test")
    bob_h = supabase_auth.headers("bob", "bob@example.test")
    async with client(app) as api:
        await api.patch(f"{PREFIX}/contacts/810002", headers=headers, json={"note": "Met at the 2019 Hackathon in Zürich"})
        await api.patch(f"{PREFIX}/contacts/810004", headers=bob_h, json={"note": "hackathon judge"})
        async def search(h, text):
            r = await api.post(f"{PREFIX}/contacts/search", headers=h, json={"search": text})
            assert r.status_code == 200, r.text[:200]
            return r.json()["items"]
        found = await search(headers, "hackathon")
        assert [(p["id"], p["matchedNote"]) for p in found] == [(810002, True)]               # Bob's note never matches for Alice
        assert [p["id"] for p in await search(headers, "ZÜRICH")] == [810002]               # case- and Unicode-folded
        by_name = await search(headers, "current")
        assert by_name and by_name[0]["matchedNote"] is False                               # matched on the name, not the note
        await api.patch(f"{PREFIX}/contacts/810002", headers=headers, json={"note": ""})   # clearing the note clears its search copy
        assert await search(headers, "hackathon") == []
    assert db.get(NetworkPerson, 810002).search_note == ""
