"""settings.env must come from the exact ENV variable: PM2 also sets a lowercase `env` to "[object Object]"."""
import os
import sys

import pytest

from src.core.config import Settings

LINUX_ENV = sys.platform != "win32"      # on Windows os.environ is case-insensitive, so env/ENV can't differ


def test_the_exact_env_variable_is_used(monkeypatch):
    monkeypatch.setenv("ENV", "staging")
    assert Settings(_env_file=None).env == "staging"


def test_whitespace_is_trimmed(monkeypatch):
    monkeypatch.setenv("ENV", " staging ")
    assert Settings(_env_file=None).env == "staging"


@pytest.mark.skipif(not LINUX_ENV, reason="needs a case-sensitive environment (Linux, like the worker VM)")
def test_pm2s_lowercase_env_never_shadows_ENV(monkeypatch):
    monkeypatch.setenv("ENV", "staging")
    monkeypatch.setenv("env", "[object Object]")       # what PM2 injects into the worker and beat processes
    assert os.environ["env"] == "[object Object]"
    assert Settings(_env_file=None).env == "staging"
