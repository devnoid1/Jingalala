"""NET-10: aggregate usage events carry no private content and respect opt-out; the funnel report withholds small groups."""

import sys
import types
from datetime import datetime
from types import SimpleNamespace

import pytest

from src.core import analytics
from src.core.models import Application, ApplicationReferralEvent, User
from src.jobify.network import metrics
from tests.test_network_directory import PREFIX, app, client, db, seeded  # noqa: F401  (shared fixtures)
from tests.test_network_referrals import board, key, url  # noqa: F401


@pytest.fixture
def sent(monkeypatch):
    """The real analytics module, pointed at a stand-in posthog that records every event."""
    events = []

    class Posthog:
        def __init__(self, **kwargs):
            pass

        def capture(self, event, properties=None):
            events.append((event, properties))

        def __getattr__(self, name):
            return lambda *a, **k: None

    module = types.ModuleType("posthog")
    module.Posthog = Posthog
    module.identify_context = lambda distinct_id: None
    monkeypatch.setitem(sys.modules, "posthog", module)
    monkeypatch.setattr(analytics, "settings", SimpleNamespace(posthog_project_token="phc_test", posthog_host="https://eu.example.test"))
    monkeypatch.setattr(analytics, "_client", None, raising=False)
    return events


SECRET = ("Zebra Quartz", "Secret Employer", "needle-term")


async def use_everything(api, headers, mine):
    manifest = {"provider": "csv", "file_sha256": "d" * 64, "mapping": {"name": 0, "company": 1}, "delimiter": ",", "row_count": 1}
    sid = (await api.post(f"{PREFIX}/imports", headers=headers, json=manifest)).json()["id"]
    await api.post(f"{PREFIX}/imports", headers=headers, json=manifest)                      # a resume is not a second start
    await api.put(f"{PREFIX}/imports/{sid}/batches/0", headers=headers, json={"rows": [{"name": SECRET[0], "company": SECRET[1]}]})
    version = (await api.post(f"{PREFIX}/imports/{sid}/preview", headers=headers)).json()["previewVersion"]
    assert (await api.post(f"{PREFIX}/imports/{sid}/commit", headers=headers, json={"previewVersion": version})).status_code == 200
    await api.post(f"{PREFIX}/imports/{sid}/commit", headers=headers, json={"previewVersion": version})   # a replay is not another commit
    await api.post(f"{PREFIX}/contacts/search", headers=headers, json={"search": SECRET[2], "company": SECRET[1]})
    body = {"kind": "requested", "idempotencyKey": key()}
    await api.post(url(mine), headers=headers, json=body)
    await api.post(url(mine), headers=headers, json=body)                                    # a replay is not another step


@pytest.mark.asyncio
async def test_events_say_what_was_used_and_never_what_it_was_about(app, db, board, sent, supabase_auth):  # noqa: F811
    _, _, mine, _, _ = board
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        await use_everything(api, headers, mine)
    product = [(name, props) for name, props in sent if name.startswith("network_")]
    assert product == [
        ("network_import_started", None),
        ("network_import_committed", None),
        ("network_search", {"has_text": True, "has_company": True, "has_source": False, "aliases": False,
                            "has_tag": False, "has_function": False, "has_level": False}),
        ("network_referral_step", {"kind": "requested"}),
    ]
    blob = repr(sent).lower()                                       # every event, including the generic request ones
    for private in (*SECRET, "alice", "csv"):
        assert private.lower() not in blob, private
    assert str(mine.id) not in repr(product)


@pytest.mark.asyncio
async def test_an_opted_out_browser_sends_none_of_them(app, db, board, sent, supabase_auth):  # noqa: F811
    _, _, mine, _, _ = board
    headers = {**supabase_auth.headers("alice", "alice@example.test"), "X-Analytics-Disabled": "1"}
    async with client(app) as api:
        await use_everything(api, headers, mine)
    assert [name for name, _ in sent if name.startswith("network_")] == []


def make_cohort(db, people: int, *, stages=("interview",), opted_out=0, day=None):  # noqa: F811
    """`people` users, each with one application and one referral request on `day`."""
    day = day or datetime(2026, 12, 5)
    start = 820_000 + db.query(User).count() * 10
    for n in range(people):
        user = User(id=start + n, email=f"cohort{start + n}@example.test", auth_user_id=f"cohort-{start + n}",
                    analytics_enabled=n >= opted_out)
        db.add(user)
        db.flush()
        application = Application(user_id=user.id, company="C", position="P", kanban_stage=stages[n % len(stages)], status="applied")
        db.add(application)
        db.flush()
        db.add(ApplicationReferralEvent(user_id=user.id, application_id=application.id, kind="requested",
                                        idempotency_key=f"cohort-{user.id}", occurred_at=day))
    db.commit()


WINDOW = {"since": datetime(2026, 12, 1), "until": datetime(2027, 1, 1)}


def test_a_small_group_is_withheld_and_a_large_one_reports_counts_only(db, seeded):  # noqa: F811
    make_cohort(db, 9, stages=("interview", "applied"))
    small = metrics.referral_funnel(db, **WINDOW, min_cohort=10)
    assert small["reportable"] is False
    assert (small["people"], small["applicationsWithRequest"], small["reachedInterview"], small["share"]) == (None,) * 4
    make_cohort(db, 3, stages=("offer",))
    big = metrics.referral_funnel(db, **WINDOW, min_cohort=10)
    assert big["reportable"] is True
    assert (big["people"], big["applicationsWithRequest"], big["reachedInterview"]) == (12, 12, 5 + 3)
    assert big["share"] == round(8 / 12, 3) and "caused" in big["note"]
    assert set(big) == {"since", "until", "minCohort", "reportable", "applicationsWithRequest", "people",
                        "reachedInterview", "share", "note"}                       # nothing that could name anyone


def test_opted_out_accounts_corrected_requests_and_other_windows_are_left_out(db, seeded):  # noqa: F811
    make_cohort(db, 12, opted_out=3)
    assert metrics.referral_funnel(db, **WINDOW, min_cohort=10)["reportable"] is False      # 9 people remain
    make_cohort(db, 3, day=datetime(2026, 11, 20))                                          # before the window
    assert metrics.referral_funnel(db, **WINDOW, min_cohort=10)["reportable"] is False
    make_cohort(db, 1)
    mine = (db.query(ApplicationReferralEvent).filter(ApplicationReferralEvent.idempotency_key.like("cohort-%"))
            .order_by(ApplicationReferralEvent.id.desc()).first())          # the one counted person added last
    db.add(ApplicationReferralEvent(user_id=mine.user_id, application_id=mine.application_id, kind="retracted", target_id=mine.id,
                                    idempotency_key="cohort-undo-01", occurred_at=datetime(2026, 12, 6)))
    db.commit()
    assert metrics.referral_funnel(db, **WINDOW, min_cohort=10)["reportable"] is False      # an undone request is not counted
    with pytest.raises(ValueError):
        metrics.referral_funnel(db, since=WINDOW["until"], until=WINDOW["since"])
    with pytest.raises(ValueError):
        metrics.referral_funnel(db, **WINDOW, min_cohort=1)


def test_the_report_module_has_no_route_and_reads_no_contact_data():
    source = open(metrics.__file__, encoding="utf-8").read()
    for word in ("NetworkPerson", "NetworkEvidence", "NetworkSource", "NetworkIdentity", "APIRouter", "User.email", "Application.company"):
        assert word not in source, word




def test_abandoned_imports_are_swept_hourly_and_the_sweep_sends_nothing():
    from src import tasks
    entry = next(e for e in tasks.app.conf.beat_schedule.values() if e["task"] == "src.tasks.expire_network_imports")
    assert str(entry["schedule"]).startswith("<crontab: 50 *")             # once an hour
    assert tasks.expire_network_imports() == 0                              # nothing to remove on a clean schema
    source = open("src/workers/network.py", encoding="utf-8").read().lower()
    assert "mail" not in source.replace("email, x and instagram", "") and "send" not in source.replace("sends nothing", "")
