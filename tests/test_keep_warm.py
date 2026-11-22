"""The API keep-warm ping: off unless configured, read-only, and never raises."""
import httpx

from src import tasks


def test_not_scheduled_unless_a_url_is_configured():
    scheduled = {e["task"] for e in tasks.app.conf.beat_schedule.values()}
    assert ("src.tasks.keep_api_warm" in scheduled) == bool(tasks.settings.api_keepwarm_url)


def test_returns_the_status_and_swallows_network_errors(monkeypatch):
    monkeypatch.setattr(tasks.settings, "api_keepwarm_url", "https://api.example.com/readyz")
    monkeypatch.setattr(httpx, "get", lambda url, timeout: type("R", (), {"status_code": 200})())
    assert tasks.keep_api_warm() == 200

    def down(url, timeout):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(httpx, "get", down)
    assert tasks.keep_api_warm() == 0
