"""scripts/set_inbox_smtp.py: it must prove the SMTP login before touching Vercel, send no email, and never print or argv a secret."""
import smtplib
import subprocess

import pytest

from scripts import dodo_go_live as gl
from scripts import set_inbox_smtp as ss

USER, KEY = "1234abc001@smtp-brevo.com", "xsmtpsib-SECRETKEY0123456789"


class FakeSMTP:
    """Records what the app-like check does; behaviour is set per test."""
    mode = "ok"
    log: list = []

    def __init__(self, host, port, timeout=None):
        FakeSMTP.log = [("connect", host, port)]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def starttls(self, context=None):
        FakeSMTP.log.append(("starttls",))

    def login(self, user, password):
        FakeSMTP.log.append(("login", user))
        if FakeSMTP.mode == "bad":
            raise smtplib.SMTPAuthenticationError(535, b"5.7.8 Authentication failed")

    def send_message(self, *a, **k):          # must never be called
        raise AssertionError("the check must not send an email")


def test_a_good_login_is_accepted_and_nothing_is_sent():
    FakeSMTP.mode = "ok"
    ok, why = ss.check_login("smtp.example", 587, USER, KEY, smtp_class=FakeSMTP)
    assert ok and FakeSMTP.log == [("connect", "smtp.example", 587), ("starttls",), ("login", USER)]


def test_a_rejected_login_says_to_use_the_smtp_key():
    FakeSMTP.mode = "bad"
    ok, why = ss.check_login("smtp.example", 587, USER, KEY, smtp_class=FakeSMTP)
    assert not ok and "SMTP key" in why and "535" in why and KEY not in why


def test_a_connection_problem_is_reported_not_raised():
    class Down(FakeSMTP):
        def __init__(self, *a, **k):
            raise OSError("network is unreachable")
    ok, why = ss.check_login("nowhere.invalid", 587, USER, KEY, smtp_class=Down)
    assert not ok and "OSError" in why


def _wire(monkeypatch, tmp_path, env_lines, vercel_calls, login_ok=True):
    (tmp_path / ".env").write_text("\n".join(env_lines) + "\n")
    monkeypatch.setattr(gl, "ROOT", tmp_path)
    monkeypatch.setattr(gl, "API_PROJECT_DIR", tmp_path / ".vercel-api")
    monkeypatch.setattr(ss, "check_login", lambda host, port, u, p: (login_ok, "the server accepted the login" if login_ok else "the server rejected the login (code 535)"))

    def fake_vercel(args, cwd, value=None):
        vercel_calls.append((list(args), value))
        out = " INBOX_DOMAIN  Hidden  Secret  Production  4d ago\n INBOX_SMTP_HOST  Hidden  Secret  Production  4d ago" if args[:2] == ["env", "ls"] else ""
        return subprocess.CompletedProcess(args, 0, stdout=out, stderr="")
    monkeypatch.setattr(gl, "vercel", fake_vercel)


def sets(calls):
    return [(a[2], v) for a, v in calls if a[:2] in (["env", "update"], ["env", "add"])]


def test_without_apply_nothing_is_changed_and_no_secret_is_printed(monkeypatch, tmp_path, capsys):
    calls = []
    _wire(monkeypatch, tmp_path, [f"INBOX_SMTP_USERNAME={USER}", f"INBOX_SMTP_PASSWORD={KEY}"], calls)
    assert ss.main([]) == 0 and sets(calls) == []
    out = capsys.readouterr().out
    assert KEY not in out and USER not in out and "Nothing was changed" in out


def test_apply_sets_the_login_on_stdin_and_adds_the_ones_that_do_not_exist_yet(monkeypatch, tmp_path, capsys):
    calls = []
    _wire(monkeypatch, tmp_path, [f"INBOX_SMTP_USERNAME={USER}", f"INBOX_SMTP_PASSWORD={KEY}"], calls)
    assert ss.main(["--apply"]) == 0
    assert sets(calls) == [("INBOX_SMTP_USERNAME", USER), ("INBOX_SMTP_PASSWORD", KEY)]       # values only as stdin
    assert all(KEY not in " ".join(a) and USER not in " ".join(a) for a, _ in calls)           # never on a command line
    verbs = {a[2]: a[1] for a, _ in calls if a[:2] in (["env", "update"], ["env", "add"])}
    assert verbs == {"INBOX_SMTP_USERNAME": "add", "INBOX_SMTP_PASSWORD": "add"}                # the host that is already there is left alone
    assert KEY not in capsys.readouterr().out


def test_the_host_is_only_set_when_it_is_given_in_env(monkeypatch, tmp_path):
    calls = []
    _wire(monkeypatch, tmp_path, [f"INBOX_SMTP_USERNAME={USER}", f"INBOX_SMTP_PASSWORD={KEY}", "INBOX_SMTP_HOST=smtp-relay.brevo.com", "INBOX_SMTP_PORT=587"], calls)
    assert ss.main(["--apply"]) == 0
    assert [n for n, _ in sets(calls)] == ["INBOX_SMTP_USERNAME", "INBOX_SMTP_PASSWORD", "INBOX_SMTP_HOST", "INBOX_SMTP_PORT"]


def test_a_login_that_fails_stops_before_anything_is_set(monkeypatch, tmp_path):
    calls = []
    _wire(monkeypatch, tmp_path, [f"INBOX_SMTP_USERNAME={USER}", f"INBOX_SMTP_PASSWORD={KEY}"], calls, login_ok=False)
    assert ss.main(["--apply"]) == 1 and sets(calls) == []


def test_missing_values_are_named(monkeypatch, tmp_path, capsys):
    calls = []
    _wire(monkeypatch, tmp_path, ["INBOX_SMTP_USERNAME=" + USER], calls)
    assert ss.main(["--apply"]) == 1 and sets(calls) == []
    assert "INBOX_SMTP_PASSWORD" in capsys.readouterr().out


@pytest.mark.parametrize("bad_password", [USER, "someone@example.com"])
def test_an_email_address_is_not_an_smtp_key(monkeypatch, tmp_path, bad_password):
    calls = []
    _wire(monkeypatch, tmp_path, [f"INBOX_SMTP_USERNAME={USER}", f"INBOX_SMTP_PASSWORD={bad_password}"], calls)
    assert ss.main(["--apply"]) == 1 and sets(calls) == []
