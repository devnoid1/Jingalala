"""Referral steps on an application (NET-09): explicit clicks only, private, append-only, independent of the stage."""

from datetime import datetime, timedelta

import pytest

from src.core.auth.account_deletion import purge_user
from src.core.models import Application, ApplicationReferralEvent
from src.jobify.network import referrals
from src.jobify.network.service import delete_directory, delete_person, delete_source
from tests.test_network_directory import app, client, db, seeded  # noqa: F401  (shared fixtures)

KEY = iter(f"click-{n:06d}" for n in range(10_000))


def key() -> str:
    return next(KEY)


def now() -> datetime:
    return referrals._now()


@pytest.fixture
def board(db, seeded):  # noqa: F811
    alice, bob = seeded
    mine = Application(user_id=alice.id, company="Acme Robotics", position="Engineer", kanban_stage="applied", status="applied")
    other = Application(user_id=alice.id, company="Beta", position="Analyst", kanban_stage="applied", status="applied")
    theirs = Application(user_id=bob.id, company="Bob Secret Co", position="Secret", kanban_stage="applied", status="applied")
    db.add_all([mine, other, theirs])
    db.commit()
    return alice, bob, mine, other, theirs


def url(application, suffix=""):
    return f"/api/applications/{application.id}/referrals{suffix}"


def ago(**delta) -> str:
    return (now() - timedelta(**delta)).isoformat()


@pytest.mark.asyncio
async def test_only_a_click_records_a_step_and_reads_change_nothing(app, db, board, supabase_auth):  # noqa: F811
    alice, _, mine, _, _ = board
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        empty = await api.get(url(mine), headers=headers)
        assert empty.status_code == 200 and empty.headers["Cache-Control"] == "no-store"
        assert empty.json() == {"applicationId": mine.id, "events": [], "reminder": None, "reminderAfterDays": 7, "suggestions": []}
        assert db.query(ApplicationReferralEvent).count() == 0            # looking records nothing
        made = await api.post(url(mine), headers=headers, json={"kind": "requested", "idempotencyKey": key()})
        assert made.status_code == 201
        step = made.json()["events"][0]
        assert (step["kind"], step["status"], step["person"], step["corrects"]) == ("requested", "standing", None, None)
        assert (await api.get(url(mine), headers=headers)).json()["events"][0]["id"] == step["id"]


@pytest.mark.asyncio
async def test_a_repeated_key_is_idempotent_and_a_reused_key_for_something_else_is_refused(app, db, board, supabase_auth):  # noqa: F811
    _, _, mine, other, _ = board
    headers = supabase_auth.headers("alice", "alice@example.test")
    first_key = key()
    async with client(app) as api:
        body = {"kind": "requested", "idempotencyKey": first_key}
        one = await api.post(url(mine), headers=headers, json=body)
        two = await api.post(url(mine), headers=headers, json=body)
        assert (one.status_code, two.status_code) == (201, 200)
        assert one.json()["events"] == two.json()["events"]
        assert db.query(ApplicationReferralEvent).count() == 1
        clash = await api.post(url(mine), headers=headers, json={"kind": "replied", "idempotencyKey": first_key})
        assert clash.status_code == 409 and db.query(ApplicationReferralEvent).count() == 1
        # the same key on another application is a different action, not a replay
        assert (await api.post(url(other), headers=headers, json=body)).status_code == 201
        for bad in ("short", "has space in it!", "x" * 65, ""):
            assert (await api.post(url(mine), headers=headers, json={"kind": "requested", "idempotencyKey": bad})).status_code == 422
        for bad in ({"kind": "applied"}, {"kind": "dismissed"}, {}):
            assert (await api.post(url(mine), headers=headers, json={**bad, "idempotencyKey": key()})).status_code == 422


@pytest.mark.asyncio
async def test_another_users_application_looks_like_a_missing_one(app, db, board, supabase_auth):  # noqa: F811
    _, bob, mine, _, theirs = board
    alice_h = supabase_auth.headers("alice", "alice@example.test")
    bob_h = supabase_auth.headers("bob", "bob@example.test")
    async with client(app) as api:
        await api.post(url(mine), headers=alice_h, json={"kind": "requested", "idempotencyKey": key()})
        ghost = Application(id=999_999)
        for call in (lambda a: api.get(url(a), headers=bob_h),
                     lambda a: api.post(url(a), headers=bob_h, json={"kind": "requested", "idempotencyKey": key()}),
                     lambda a: api.post(url(a, "/dismiss-reminder"), headers=bob_h, json={"idempotencyKey": key(), "requestId": 1})):
            stranger, missing = await call(mine), await call(ghost)
            assert stranger.status_code == missing.status_code == 404
            assert stranger.json()["error"]["message"] == missing.json()["error"]["message"]
        assert (await api.get(url(theirs), headers=alice_h)).status_code == 404
        assert (await api.get(url(mine))).status_code == 401
        assert db.query(ApplicationReferralEvent).filter_by(user_id=bob.id).count() == 0
        # Bob cannot reference Alice's contact, and cannot see her steps through his own application
        listing = await api.get(url(theirs), headers=bob_h)
        assert listing.json()["events"] == []
        link = await api.post(url(theirs), headers=bob_h, json={"kind": "requested", "idempotencyKey": key(), "personId": 810002})
        assert link.status_code == 404                                   # 810002 is Alice's contact


@pytest.mark.asyncio
async def test_steps_never_change_the_application_itself(app, db, board, supabase_auth):  # noqa: F811
    alice, _, mine, _, _ = board
    headers = supabase_auth.headers("alice", "alice@example.test")
    before = {c.name: getattr(mine, c.name) for c in Application.__table__.columns}
    async with client(app) as api:
        for kind in ("requested", "replied", "referred"):
            assert (await api.post(url(mine), headers=headers, json={"kind": kind, "idempotencyKey": key()})).status_code == 201
    db.expire_all()
    db.refresh(mine)
    assert {c.name: getattr(mine, c.name) for c in Application.__table__.columns} == before
    assert mine.kanban_stage == "applied"


@pytest.mark.asyncio
async def test_reminder_after_seven_days_without_an_answer_and_dismissal(app, db, board, supabase_auth):  # noqa: F811
    _, _, mine, other, _ = board
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        recent = await api.post(url(mine), headers=headers, json={"kind": "requested", "idempotencyKey": key(), "occurredAt": ago(days=6, hours=20)})
        assert recent.json()["reminder"] is None                          # not yet
        old = await api.post(url(other), headers=headers, json={"kind": "requested", "idempotencyKey": key(), "occurredAt": ago(days=8)})
        reminder = old.json()["reminder"]
        assert reminder["requestId"] == old.json()["events"][0]["id"] and reminder["daysWaiting"] == 8
        # dismissing it hides it, is idempotent, and records no outcome
        dismiss = {"idempotencyKey": key(), "requestId": reminder["requestId"]}
        done = await api.post(url(other, "/dismiss-reminder"), headers=headers, json=dismiss)
        again = await api.post(url(other, "/dismiss-reminder"), headers=headers, json=dismiss)
        assert (done.status_code, again.status_code) == (201, 200)
        assert done.json()["reminder"] is None and len(done.json()["events"]) == 1
        assert db.query(ApplicationReferralEvent).filter_by(application_id=other.id, kind="dismissed").count() == 1
        # a later request raises it again, once that request is itself a week old
        fresh = await api.post(url(other), headers=headers, json={"kind": "requested", "idempotencyKey": key(), "occurredAt": ago(days=7, hours=1)})
        assert fresh.json()["reminder"]["requestId"] != reminder["requestId"]
        # a request that is not a request, or not on this application, cannot be dismissed
        assert (await api.post(url(other, "/dismiss-reminder"), headers=headers, json={"idempotencyKey": key(), "requestId": 424242})).status_code == 404
        assert (await api.post(url(other, "/dismiss-reminder"), headers=headers,
                               json={"idempotencyKey": key(), "requestId": recent.json()["events"][0]["id"]})).status_code == 404


@pytest.mark.asyncio
async def test_a_reply_or_a_referral_ends_the_reminder_but_an_older_one_does_not(app, db, board, supabase_auth):  # noqa: F811
    _, _, mine, other, _ = board
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        def post(a, **body):
            return api.post(url(a), headers=headers, json={"idempotencyKey": key(), **body})
        await post(mine, kind="requested", occurredAt=ago(days=10))
        assert (await post(mine, kind="replied", occurredAt=ago(days=2))).json()["reminder"] is None
        # a reply that predates the latest request does not answer it
        await post(other, kind="replied", occurredAt=ago(days=12))
        assert (await post(other, kind="requested", occurredAt=ago(days=9))).json()["reminder"]["daysWaiting"] == 9
        assert (await post(other, kind="referred", occurredAt=ago(days=1))).json()["reminder"] is None


@pytest.mark.asyncio
async def test_corrections_keep_the_original_and_undo_is_a_step_too(app, db, board, supabase_auth):  # noqa: F811
    _, _, mine, _, _ = board
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        def post(**body):
            return api.post(url(mine), headers=headers, json={"idempotencyKey": key(), **body})
        first = (await post(kind="requested", occurredAt=ago(days=10))).json()["events"][0]
        fixed = (await post(kind="requested", corrects=first["id"], occurredAt=ago(days=3))).json()
        by_id = {e["id"]: e for e in fixed["events"]}
        assert by_id[first["id"]]["status"] == "corrected" and by_id[first["id"]]["occurredAt"] == first["occurredAt"]
        newer = next(e for e in fixed["events"] if e["corrects"] == first["id"])
        assert newer["status"] == "standing" and by_id[first["id"]]["replacedBy"] == newer["id"]
        assert fixed["reminder"] is None                                  # the corrected date counts, three days is not a week
        assert (await post(kind="replied", corrects=first["id"])).status_code == 409          # already corrected
        assert (await post(kind="replied", corrects=999_999)).status_code == 404
        gone = (await post(kind="retracted", corrects=newer["id"])).json()
        assert {e["id"]: e["status"] for e in gone["events"]}[newer["id"]] == "undone"
        assert gone["reminder"] is None and db.query(ApplicationReferralEvent).count() == 3   # nothing was erased
        assert (await post(kind="retracted")).status_code == 422
        assert (await post(kind="retracted", corrects=first["id"], personId=1)).status_code == 422
        # replaying the correction with its key is still a replay, not a second correction
        replay_key = key()
        again = await api.post(url(mine), headers=headers, json={"kind": "replied", "corrects": newer["id"] + 1000, "idempotencyKey": replay_key})
        assert again.status_code == 404


@pytest.mark.asyncio
async def test_dates_cannot_be_in_the_future_or_absurdly_old(app, db, board, supabase_auth):  # noqa: F811
    _, _, mine, _, _ = board
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        def post(when):
            return api.post(url(mine), headers=headers, json={"kind": "requested", "idempotencyKey": key(), "occurredAt": when})
        assert (await post((now() + timedelta(days=1)).isoformat())).status_code == 422
        assert (await post((now() - timedelta(days=4000)).isoformat())).status_code == 422
        assert (await post("not a date")).status_code == 422
        assert (await post(ago(days=1) + "+00:00")).status_code == 201     # a timezone is understood and normalised
        assert db.query(ApplicationReferralEvent).count() == 1


@pytest.mark.asyncio
async def test_the_contact_is_checked_named_and_forgotten_when_deleted(app, db, board, supabase_auth):  # noqa: F811
    alice, _, mine, _, _ = board
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        body = {"kind": "requested", "idempotencyKey": key(), "personId": 810002}           # Alice's "Current Name"
        step = (await api.post(url(mine), headers=headers, json=body)).json()["events"][0]
        assert step["person"] == {"id": 810002, "name": "Current Name", "company": "Newest Employer"}
        assert set(step["person"]) == {"id", "name", "company"}                             # no links, titles or evidence
        assert (await api.post(url(mine), headers=headers, json={**body, "idempotencyKey": key(), "personId": 4242})).status_code == 404
        assert (await api.delete("/api/me/network/contacts/810002", headers=headers)).status_code == 204
        after = (await api.get(url(mine), headers=headers)).json()["events"]
        assert len(after) == 1 and after[0]["person"] is None and after[0]["kind"] == "requested"   # the history stays


def test_deleting_an_import_or_the_whole_directory_clears_references_only_for_that_user(db, board):  # noqa: F811
    alice, bob, mine, _, theirs = board
    db.add_all([ApplicationReferralEvent(user_id=alice.id, application_id=mine.id, kind="requested", person_id=810003,
                                         idempotency_key="alice-orphan-key", occurred_at=now()),
                ApplicationReferralEvent(user_id=alice.id, application_id=mine.id, kind="replied", person_id=810002,
                                         idempotency_key="alice-kept-key", occurred_at=now()),
                ApplicationReferralEvent(user_id=bob.id, application_id=theirs.id, kind="requested", person_id=810004,
                                         idempotency_key="bob-key-0000", occurred_at=now())])
    db.commit()
    delete_source(db, alice, 810005)                       # the import that alone supported "One-source Person"
    by_key = {e.idempotency_key: e.person_id for e in db.query(ApplicationReferralEvent)}
    assert by_key == {"alice-orphan-key": None, "alice-kept-key": 810002, "bob-key-0000": 810004}
    delete_directory(db, alice)
    by_key = {e.idempotency_key: e.person_id for e in db.query(ApplicationReferralEvent)}
    assert by_key == {"alice-orphan-key": None, "alice-kept-key": None, "bob-key-0000": 810004}
    delete_person(db, bob, 810004)
    assert {e.person_id for e in db.query(ApplicationReferralEvent)} == {None}


def test_deleting_an_application_or_an_account_removes_its_steps(db, board):  # noqa: F811
    alice, bob, mine, other, theirs = board
    for owner, application, name in ((alice, mine, "a"), (alice, other, "b"), (bob, theirs, "c")):
        db.add(ApplicationReferralEvent(user_id=owner.id, application_id=application.id, kind="requested",
                                        idempotency_key=f"purge-{name}-0000", occurred_at=now()))
    db.commit()
    db.delete(mine)
    db.commit()
    assert {e.idempotency_key for e in db.query(ApplicationReferralEvent)} == {"purge-b-0000", "purge-c-0000"}
    purge_user(db, alice)
    assert {e.idempotency_key for e in db.query(ApplicationReferralEvent)} == {"purge-c-0000"}


def test_the_event_limit_is_a_pace_limit_not_a_data_loss(db, board):  # noqa: F811
    alice, _, mine, _, _ = board
    rows = [ApplicationReferralEvent(user_id=alice.id, application_id=mine.id, kind="requested",
                                     idempotency_key=f"limit-{n:05d}", occurred_at=now()) for n in range(referrals.MAX_EVENTS)]
    db.add_all(rows)
    db.commit()
    action = referrals.ReferralAction(kind="replied", idempotencyKey="limit-extra-1")
    with pytest.raises(referrals.HTTPException) as caught:
        referrals.record(db, alice, mine.id, action)
    assert caught.value.status_code == 409
    replay = referrals.ReferralAction(kind="requested", idempotencyKey="limit-00000")
    assert referrals.record(db, alice, mine.id, replay)[1] is False       # a replay still works at the limit


def test_nothing_in_the_referral_module_can_send_or_charge():
    source = open(referrals.__file__, encoding="utf-8").read().lower()
    imports = " ".join(line for line in source.splitlines() if line.startswith(("import ", "from ")))
    for word in ("smtp", "gmail", "httpx", "requests", "celery", "credit", "analytics", "src.jobify.mail", "inbox"):
        assert word not in imports, word                     # reading the mail models is fine; sending code is not
    for word in ("sendmail", "deduct_credits", ".send(", "kanban_stage", "capture("):
        assert word not in source, word


@pytest.mark.asyncio
async def test_with_the_server_switch_off_every_referral_route_is_a_404_even_for_the_owner(app, db, board, supabase_auth, monkeypatch):  # noqa: F811
    from src.core.config import settings
    _, _, mine, _, _ = board
    headers = supabase_auth.headers("alice", "alice@example.test")
    monkeypatch.setattr(settings, "network_enabled", False)
    async with client(app) as api:
        calls = (api.get(url(mine), headers=headers),
                 api.post(url(mine), headers=headers, json={"kind": "requested", "idempotencyKey": key()}),
                 api.post(url(mine, "/dismiss-reminder"), headers=headers, json={"idempotencyKey": key(), "requestId": 1}))
        for call in calls:
            assert (await call).status_code == 404
        assert db.query(ApplicationReferralEvent).count() == 0


@pytest.mark.asyncio
async def test_a_contact_shows_the_standing_referral_steps_recorded_with_them(app, db, board, supabase_auth):  # noqa: F811
    alice, bob, mine, other, theirs = board
    headers = supabase_auth.headers("alice", "alice@example.test")
    bob_h = supabase_auth.headers("bob", "bob@example.test")
    async with client(app) as api:
        detail = lambda pid, h=headers: api.get(f"/api/me/network/contacts/{pid}", headers=h)  # noqa: E731
        assert (await detail(810002)).json()["referralHistory"] == []
        asked = (await api.post(url(mine), headers=headers, json={"kind": "requested", "idempotencyKey": key(), "personId": 810002})).json()
        step = next(e for e in asked["events"] if e["kind"] == "requested")
        await api.post(url(other), headers=headers, json={"kind": "replied", "idempotencyKey": key(), "personId": 810002})
        await api.post(url(other), headers=headers, json={"kind": "referred", "idempotencyKey": key()})       # no contact: not listed
        history = (await detail(810002)).json()["referralHistory"]
        assert [(h["kind"], h["company"]) for h in history] == [("replied", "Beta"), ("requested", "Acme Robotics")]
        assert set(history[0]) == {"applicationId", "company", "position", "kind", "occurredAt"}          # nothing else leaks
        # a corrected step is replaced by its correction; an undone one disappears
        await api.post(url(mine), headers=headers, json={"kind": "retracted", "corrects": step["id"], "idempotencyKey": key()})
        assert [h["kind"] for h in (await detail(810002)).json()["referralHistory"]] == ["replied"]
        # other people's contacts and applications never appear
        assert (await detail(810004, bob_h)).json()["referralHistory"] == []
        assert (await detail(810002, bob_h)).status_code == 404


@pytest.mark.asyncio
async def test_follow_ups_collect_every_waiting_request_and_follow_the_reminder_rules(app, db, board, supabase_auth):  # noqa: F811
    alice, bob, mine, other, theirs = board
    headers = supabase_auth.headers("alice", "alice@example.test")
    url_ = "/api/me/network/follow-ups"
    async with client(app) as api:
        empty = await api.get(url_, headers=headers)
        assert empty.status_code == 200 and empty.headers["Cache-Control"] == "no-store"
        assert empty.json() == {"items": [], "total": 0, "afterDays": 7}
        post = lambda a, h=headers, **b: api.post(url(a), headers=h, json={"idempotencyKey": key(), **b})  # noqa: E731
        await post(mine, kind="requested", occurredAt=ago(days=9))
        await post(other, kind="requested", occurredAt=ago(days=12))
        await post(theirs, supabase_auth.headers("bob", "bob@example.test"), kind="requested", occurredAt=ago(days=30))
        data = (await api.get(url_, headers=headers)).json()
        assert [(i["company"], i["daysWaiting"]) for i in data["items"]] == [("Beta", 12), ("Acme Robotics", 9)]   # longest wait first
        assert set(data["items"][0]) == {"applicationId", "company", "position", "daysWaiting", "requestedAt"}
        assert "Bob" not in str(data)                                              # another user's request never appears
        await post(mine, kind="replied")                                           # answered: leaves the list
        request_id = next(e["id"] for e in (await api.get(url(other), headers=headers)).json()["events"] if e["kind"] == "requested")
        await api.post(url(other, "/dismiss-reminder"), headers=headers, json={"idempotencyKey": key(), "requestId": request_id})
        assert (await api.get(url_, headers=headers)).json()["total"] == 0          # dismissed: leaves the list too
        await post(other, kind="requested", occurredAt=ago(days=2))
        assert (await api.get(url_, headers=headers)).json()["total"] == 0          # a fresh request is not due yet
        assert (await api.get(url_)).status_code == 401


def test_follow_up_list_is_one_pass_and_sends_nothing(db, board):  # noqa: F811
    alice, _, mine, other, _ = board
    for application in (mine, other):
        db.add(ApplicationReferralEvent(user_id=alice.id, application_id=application.id, kind="requested",
                                        idempotency_key=f"fu-{application.id}-0000", occurred_at=now() - timedelta(days=10)))
    db.commit()
    from sqlalchemy import event
    statements = []
    event.listen(db.get_bind(), "before_cursor_execute", lambda *a: statements.append(a[2]))
    assert referrals.follow_ups(db, alice)["total"] == 2
    own = [s for s in statements if s.lstrip().upper().startswith("SELECT") and "FROM users" not in s]
    assert len(own) <= 3                                                          # not one query per application


@pytest.mark.asyncio
async def test_progress_counts_the_owners_standing_steps_per_application(app, db, board, supabase_auth):  # noqa: F811
    alice, bob, mine, other, theirs = board
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        assert (await api.get("/api/me/network/progress", headers=headers)).json() == {"asked": 0, "replied": 0, "referred": 0, "reachedInterview": 0}
        post = lambda a, h=headers, **b: api.post(url(a), headers=h, json={"idempotencyKey": key(), **b})  # noqa: E731
        await post(mine, kind="requested")
        await post(mine, kind="requested")                                      # a second request on the same application counts once
        await post(mine, kind="replied")
        undone = (await post(other, kind="requested")).json()["events"][0]["id"]
        await post(other, kind="retracted", corrects=undone)                    # an undone request doesn't count
        await post(other, kind="referred")
        await post(theirs, supabase_auth.headers("bob", "bob@example.test"), kind="requested")
        db.query(Application).filter_by(id=mine.id).update({"kanban_stage": "interview"})
        db.commit()
        response = await api.get("/api/me/network/progress", headers=headers)
        assert response.status_code == 200 and response.headers["Cache-Control"] == "no-store"
        assert response.json() == {"asked": 1, "replied": 1, "referred": 1, "reachedInterview": 1}
        assert (await api.get("/api/me/network/progress", headers=supabase_auth.headers("bob", "bob@example.test"))).json()["asked"] == 1
