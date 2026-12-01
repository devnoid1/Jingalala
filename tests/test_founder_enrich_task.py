"""The scheduled founder-finding agent (src/jobify/founders/agent.py): off unless configured, one bounded chunk, never sends, never raises."""
from src import tasks
from src.jobify.founders import agent


def _scheduled():
    return {e["task"] for e in tasks.app.conf.beat_schedule.values()}


def test_not_scheduled_unless_a_chunk_size_is_configured():
    assert ("src.tasks.enrich_founders" in _scheduled()) == (tasks.settings.founder_enrich_chunk > 0)
    assert tasks.settings.founder_enrich_chunk == 0            # the shipped default is off


def test_schedule_is_added_when_a_chunk_size_is_set_and_removed_when_off():
    from types import SimpleNamespace

    from src.workers import app as worker_app
    name = "jobify-founder-enrichment"
    try:
        worker_app.schedule_founder_enrichment(SimpleNamespace(founder_enrich_chunk=20, founder_enrich_hours_utc="3,15"))
        entry = tasks.app.conf.beat_schedule[name]
        assert entry["task"] == "src.tasks.enrich_founders"
        assert entry["schedule"].hour == {3, 15} and entry["schedule"].minute == {40}
        worker_app.schedule_founder_enrichment(SimpleNamespace(founder_enrich_chunk=0, founder_enrich_hours_utc="3,15"))
        assert name not in tasks.app.conf.beat_schedule
    finally:
        worker_app.schedule_founder_enrichment()      # back to the real settings


def test_runs_one_applied_chunk_with_the_configured_size(monkeypatch):
    seen = {}

    def fake(db, **kw):
        seen.update(kw)
        return {"tried": 5, "with_people": 2, "people": 4, "founders_added": 3, "emails_published": 1, "found": []}

    monkeypatch.setattr(agent, "run_chunk", fake)
    monkeypatch.setattr(tasks.settings, "founder_enrich_chunk", 12)
    assert tasks.enrich_founders() == {"tried": 5, "with_people": 2, "people": 4, "founders_added": 3, "emails_published": 1}
    assert seen["limit"] == 12 and seen["apply"] is True
    assert seen["state_path"].name == ".founder_enrich_state.json"


def test_does_nothing_when_off(monkeypatch):
    monkeypatch.setattr(agent, "run_chunk", lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not run")))
    monkeypatch.setattr(tasks.settings, "founder_enrich_chunk", 0)
    assert tasks.enrich_founders() == {"tried": 0}


def test_a_failing_chunk_is_logged_not_raised(monkeypatch):
    def boom(db, **kw):
        raise RuntimeError("site exploded")

    monkeypatch.setattr(agent, "run_chunk", boom)
    assert tasks.enrich_founders(limit=5) == {"tried": 0, "failed": 1}
