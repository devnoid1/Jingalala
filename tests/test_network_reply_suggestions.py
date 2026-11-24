"""NET-13: inbox replies are suggested on the referral timeline, only tag/thread links count as linked, and nothing is automatic."""

from datetime import timedelta
from email.utils import format_datetime

import pytest

from src.core.models import Application, ApplicationReferralEvent, InboundRecruiterMessage, MailboxAccount
from src.jobify.mail import inbox
from src.jobify.network import referrals
from tests.test_network_directory import app, client, db, seeded  # noqa: F401  (shared fixtures)
from tests.test_network_referrals import key, url  # noqa: F401

ALICE_BOX = "alice.ab12@mail.example.test"
BOB_BOX = "bob.cd34@mail.example.test"


def raw(*, sender="Priya Nair <priya@northwind.example>", subject="Re: referral", msg_id, when, in_reply_to="", auth="dkim=pass spf=pass dmarc=pass"):
    lines = [f"From: {sender}", f"To: {ALICE_BOX}", f"Subject: {subject}", f"Message-ID: {msg_id}", f"Date: {format_datetime(when)}"]
    if in_reply_to:
        lines += [f"In-Reply-To: {in_reply_to}", f"References: {in_reply_to}"]
    if auth:
        lines += [f"Authentication-Results: mx.example.test; {auth}"]
    return ("\r\n".join(lines) + "\r\n\r\nThanks for reaching out, happy to talk.\r\n").encode()


@pytest.fixture
def mailroom(db, seeded):  # noqa: F811
    alice, bob = seeded
    db.add_all([MailboxAccount(user_id=alice.id, provider=inbox.PROVIDER, email_address=ALICE_BOX),
                MailboxAccount(user_id=bob.id, provider=inbox.PROVIDER, email_address=BOB_BOX)])
    mine = Application(user_id=alice.id, company="Northwind Robotics", position="Engineer", kanban_stage="applied", status="applied")
    other = Application(user_id=alice.id, company="Beta Analytics", position="Analyst", kanban_stage="applied", status="applied")
    theirs = Application(user_id=bob.id, company="Northwind Robotics", position="Secret", kanban_stage="applied", status="applied")
    db.add_all([mine, other, theirs])
    db.commit()
    return alice, bob, mine, other, theirs


def request_step(db, user, application, when):  # noqa: F811
    db.add(ApplicationReferralEvent(user_id=user.id, application_id=application.id, kind="requested",
                                    idempotency_key=f"req-{application.id}-{when:%H%M%S}", occurred_at=when))
    db.commit()


def message(db, msg_id):  # noqa: F811
    return db.query(InboundRecruiterMessage).filter_by(message_id=msg_id).one()


def test_the_inbox_records_how_each_message_was_linked(db, mailroom):  # noqa: F811
    _, _, mine, other, theirs = mailroom
    now = referrals._now()
    inbox.receive(db, raw(msg_id="<t1@x>", when=now), f"alice.ab12+a{mine.id}@mail.example.test")
    inbox.receive(db, raw(msg_id="<t2@x>", when=now, in_reply_to="<t1@x>", subject="Re: hello"), ALICE_BOX)
    inbox.receive(db, raw(msg_id="<t3@x>", when=now, sender="Hiring <jobs@beta-analytics.example>",
                          subject="Beta Analytics update"), ALICE_BOX)
    inbox.receive(db, raw(msg_id="<t4@x>", when=now, subject="Something else", sender="x@unknown.example"), ALICE_BOX)
    inbox.receive(db, raw(msg_id="<t5@x>", when=now), f"alice.ab12+a{theirs.id}@mail.example.test")   # a tag naming Bob's application
    found = {m.message_id: (m.application_id, m.match_method) for m in db.query(InboundRecruiterMessage)}
    assert found["<t1@x>"] == (mine.id, "tag")
    assert found["<t2@x>"] == (mine.id, "thread")
    assert found["<t3@x>"] == (other.id, "guess")
    assert found["<t4@x>"] == (None, None)
    assert found["<t5@x>"][0] != theirs.id                                   # someone else's application is never used


@pytest.mark.asyncio
async def test_suggestions_show_linked_and_review_replies_after_a_request_only(app, db, mailroom, supabase_auth):  # noqa: F811
    alice, _, mine, _, _ = mailroom
    now = referrals._now().replace(microsecond=0)
    inbox.receive(db, raw(msg_id="<before@x>", when=now - timedelta(days=5)), f"alice.ab12+a{mine.id}@mail.example.test")
    request_step(db, alice, mine, now - timedelta(days=3))
    inbox.receive(db, raw(msg_id="<tag@x>", when=now - timedelta(days=2)), f"alice.ab12+a{mine.id}@mail.example.test")
    inbox.receive(db, raw(msg_id="<spoof@x>", when=now - timedelta(days=1), auth="dkim=fail spf=fail dmarc=fail"),
                  f"alice.ab12+a{mine.id}@mail.example.test")
    inbox.receive(db, raw(msg_id="<guess@x>", when=now - timedelta(hours=5), sender="Team <talent@northwindrobotics.example>",
                          subject="Northwind Robotics"), ALICE_BOX)
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        data = (await api.get(url(mine), headers=headers)).json()
    got = {s["messageId"]: s["evidence"] for s in data["suggestions"]}
    assert got == {message(db, "<tag@x>").id: "linked", message(db, "<spoof@x>").id: "review", message(db, "<guess@x>").id: "review"}
    assert message(db, "<before@x>").id not in got                                     # older than the request
    assert set(data["suggestions"][0]) == {"messageId", "receivedAt", "from", "subject", "evidence"}
    assert data["events"][0]["kind"] == "requested" and len(data["events"]) == 1         # nothing was recorded by itself
    bob = supabase_auth.headers("bob", "bob@example.test")
    async with client(app) as api:
        assert (await api.get(url(mine), headers=bob)).status_code == 404


@pytest.mark.asyncio
async def test_a_suggestion_becomes_a_reply_only_on_a_click_and_never_a_referral(app, db, mailroom, supabase_auth):  # noqa: F811
    alice, _, mine, other, theirs = mailroom
    now = referrals._now().replace(microsecond=0)
    request_step(db, alice, mine, now - timedelta(days=10))
    request_step(db, alice, other, now - timedelta(days=10))
    inbox.receive(db, raw(msg_id="<r1@x>", when=now - timedelta(days=2)), f"alice.ab12+a{mine.id}@mail.example.test")
    inbox.receive(db, raw(msg_id="<r2@x>", when=now - timedelta(days=1), subject="Another"), f"alice.ab12+a{mine.id}@mail.example.test")
    inbox.receive(db, raw(msg_id="<o1@x>", when=now - timedelta(days=1)), f"alice.ab12+a{other.id}@mail.example.test")
    r1, r2, o1 = (message(db, m).id for m in ("<r1@x>", "<r2@x>", "<o1@x>"))
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        before = (await api.get(url(mine), headers=headers)).json()
        assert before["reminder"] is not None                                             # ten days, nothing recorded yet
        for body in ({"kind": "referred", "messageId": r1}, {"kind": "requested", "messageId": r1}, {"kind": "ignored"},
                     {"kind": "replied", "messageId": r1, "occurredAt": now.isoformat()}, {"kind": "replied", "messageId": r1, "personId": 810002}):
            assert (await api.post(url(mine), headers=headers, json={**body, "idempotencyKey": key()})).status_code == 422, body
        assert (await api.post(url(mine), headers=headers, json={"kind": "replied", "messageId": o1, "idempotencyKey": key()})).status_code == 404
        assert (await api.post(url(theirs), headers=supabase_auth.headers("bob", "bob@example.test"),
                               json={"kind": "replied", "messageId": r1, "idempotencyKey": key()})).status_code == 404
        body = {"kind": "replied", "messageId": r1, "idempotencyKey": key()}
        first = await api.post(url(mine), headers=headers, json=body)
        again = await api.post(url(mine), headers=headers, json=body)
        assert (first.status_code, again.status_code) == (201, 200)
        data = first.json()
        step = next(e for e in data["events"] if e["kind"] == "replied")
        assert step["fromMessage"] is True and step["occurredAt"] == (now - timedelta(days=2)).isoformat()
        assert data["reminder"] is None and [s["messageId"] for s in data["suggestions"]] == [r2]
        set_aside = await api.post(url(mine), headers=headers, json={"kind": "ignored", "messageId": r2, "idempotencyKey": key()})
        assert set_aside.json()["suggestions"] == [] and all(e["kind"] != "ignored" for e in set_aside.json()["events"])
        assert (await api.post(url(mine), headers=headers, json={"kind": "replied", "messageId": r2, "idempotencyKey": key()})).status_code == 404
    kinds = [e.kind for e in db.query(ApplicationReferralEvent).filter_by(application_id=mine.id)]
    assert "referred" not in kinds and kinds.count("replied") == 1
    db.refresh(mine)
    assert mine.kanban_stage == "applied"


def test_without_a_standing_request_there_is_nothing_to_suggest(db, mailroom):  # noqa: F811
    alice, _, mine, _, _ = mailroom
    inbox.receive(db, raw(msg_id="<n1@x>", when=referrals._now()), f"alice.ab12+a{mine.id}@mail.example.test")
    assert referrals.timeline(db, alice, mine.id)["suggestions"] == []
