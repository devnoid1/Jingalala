"""Serverless (Vercel) must not start the long-lived in-process engines; the Celery worker VM owns them."""
import asyncio
import signal
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.config import Settings


def _settings(monkeypatch, vercel=None, **kw):
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.delenv("RUN_BACKGROUND_TASKS", raising=False)
    if vercel is not None:
        monkeypatch.setenv("VERCEL", vercel)
    return Settings(_env_file=None, **kw)


def test_auto_mode_is_on_normally_and_off_on_vercel(monkeypatch):
    assert _settings(monkeypatch).background_tasks_enabled is True
    assert _settings(monkeypatch, vercel="1").background_tasks_enabled is False


def test_explicit_setting_overrides_auto(monkeypatch):
    assert _settings(monkeypatch, vercel="1", run_background_tasks=True).background_tasks_enabled is True
    assert _settings(monkeypatch, run_background_tasks=False).background_tasks_enabled is False


def _drive_lifespan(monkeypatch, enabled):
    """Run the real main.lifespan with heavy optional components stubbed out."""
    import main
    import src.telegram_bot.godfather_bot as gbot
    import src.telegram_bot.godfather_daemon as gdaemon

    monkeypatch.setattr(main.settings, "run_background_tasks", enabled)
    monkeypatch.setattr(main, "init_db", lambda: None)
    for flag in ("_EMAIL_OK", "_OUTREACH_OK", "_ASYNC_PIPELINE_OK"):
        monkeypatch.setattr(main, flag, False)
    monkeypatch.setattr(main, "JobProcessor", MagicMock())
    monkeypatch.setattr(main, "_REPLY_DETECTION_OK", True)

    orch = MagicMock()
    orch.start_background_tasks = AsyncMock()
    orch.stop_background_tasks = AsyncMock()
    monkeypatch.setattr(main, "OutreachOrchestrator", MagicMock(return_value=orch))

    daemon = MagicMock()
    daemon.start = AsyncMock()
    daemon.stop = AsyncMock()
    monkeypatch.setattr(gdaemon, "GodfatherDaemon", MagicMock(return_value=daemon))
    monkeypatch.setattr(gbot, "GodfatherBot", MagicMock())

    saved = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGINT)}

    async def go():
        async with main.lifespan(main.app):
            pass

    try:
        asyncio.run(go())
    finally:
        for s, h in saved.items():
            signal.signal(s, h)
    return orch, daemon


def test_lifespan_skips_background_engines_when_disabled(monkeypatch):
    orch, daemon = _drive_lifespan(monkeypatch, enabled=False)
    orch.start_background_tasks.assert_not_awaited()   # no reply detection / follow-up scheduling
    daemon.start.assert_not_awaited()                  # no 24x7 Godfather loop
    orch.stop_background_tasks.assert_awaited()        # shutdown still cleans up safely


def test_lifespan_still_starts_them_when_enabled(monkeypatch):
    orch, daemon = _drive_lifespan(monkeypatch, enabled=True)
    orch.start_background_tasks.assert_awaited_once()
    daemon.start.assert_awaited_once()
