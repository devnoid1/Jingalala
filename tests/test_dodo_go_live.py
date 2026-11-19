"""scripts/dodo_go_live.py: it must refuse a bad live key, never put a secret on a command line, and change nothing without --apply."""
import subprocess

import pytest

from scripts import dodo_go_live as gl

LIVE_KEY = "dodo_live_AbCdEfGhIjKlMnOp." + "S" * 48


# ---- the key -------------------------------------------------------------------------------------------------

def test_stray_characters_before_the_key_are_dropped_and_counted():
    pasted = "x" * 31 + LIVE_KEY                 # what really happened: 31 extra characters in front
    key, stray = gl.clean_live_key(pasted)
    assert key == LIVE_KEY and stray == 31


def test_a_clean_key_and_quotes_are_accepted():
    assert gl.clean_live_key(f'"{LIVE_KEY}"') == (LIVE_KEY, 0)


@pytest.mark.parametrize("bad", ["", "dodo_test_abc.def" + "x" * 40, "just text", "dodo_live_onlyid", "dodo_live_id.short"])
def test_something_that_is_not_a_whole_live_key_is_refused(bad):
    with pytest.raises(gl.Abort):
        gl.clean_live_key(bad)


def test_the_fingerprint_is_short_and_stable():
    assert gl.fingerprint("a") == gl.fingerprint("a") and len(gl.fingerprint(LIVE_KEY)) == 8 and LIVE_KEY not in gl.fingerprint(LIVE_KEY)


# ---- the products --------------------------------------------------------------------------------------------

def products(**changes):
    items = [{"product_id": f"pdt_{i}", "name": n} for i, n in enumerate(gl.PRODUCT_NAMES.values(), 1)]
    items += [{"product_id": "pdt_old1", "name": "Jingalala Basic"}, {"product_id": "pdt_old2", "name": "Jingalala Pro"}]   # the two wrong ones
    return items


def test_products_are_found_by_exact_name_and_the_old_ones_are_ignored():
    found = gl.find_products(products())
    assert set(found) == set(gl.PRODUCT_NAMES) and "pdt_old1" not in found.values() and "pdt_old2" not in found.values()


def test_a_missing_or_duplicate_product_is_refused():
    with pytest.raises(gl.Abort, match="found 0"):
        gl.find_products([p for p in products() if p["name"] != "Jingalala Pro (Yearly)"])
    with pytest.raises(gl.Abort, match="found 2"):
        gl.find_products(products() + [{"product_id": "pdt_dup", "name": "Jingalala Basic (Monthly)"}])


def test_an_archived_copy_does_not_count():
    assert len(gl.find_products(products() + [{"product_id": "pdt_arch", "name": "Jingalala Basic (Monthly)", "is_archived": True}])) == 4


# ---- talking to Vercel: secrets only on stdin ----------------------------------------------------------------

class FakeVercel:
    def __init__(self, existing=(), fail_on=None):
        self.calls, self.existing, self.fail_on = [], set(existing), fail_on

    def __call__(self, args, cwd, value=None):
        self.calls.append((list(args), value))
        if args[:3] == ["env", "ls", "production"]:
            return subprocess.CompletedProcess(args, 0, stdout="\n".join(f" {n}  Hidden  Secret  Production  9d ago" for n in self.existing), stderr="")
        name = args[2]
        return subprocess.CompletedProcess(args, 1 if name == self.fail_on else 0, stdout="", stderr="Error: nope" if name == self.fail_on else "")


def test_values_go_on_stdin_and_never_on_the_command_line(monkeypatch, tmp_path):
    fake = FakeVercel(existing={"DODO_PAYMENTS_API_KEY"})
    monkeypatch.setattr(gl, "vercel", fake)
    gl.apply_changes(tmp_path, {"DODO_PAYMENTS_API_KEY": LIVE_KEY, "DODO_PAYMENTS_WEBHOOK_SECRET": "whsec_SECRETVALUE"})
    sets = [(a, v) for a, v in fake.calls if a[0] == "env" and a[1] in ("update", "add")]
    assert [v for _, v in sets] == [LIVE_KEY, "whsec_SECRETVALUE"]
    for argv, _ in fake.calls:
        assert LIVE_KEY not in " ".join(argv) and "SECRETVALUE" not in " ".join(argv)


def test_an_existing_variable_is_updated_and_a_new_one_is_added(monkeypatch, tmp_path):
    fake = FakeVercel(existing={"DODO_PAYMENTS_API_KEY"})
    monkeypatch.setattr(gl, "vercel", fake)
    gl.apply_changes(tmp_path, {"DODO_PAYMENTS_API_KEY": "k", "VITE_PAYMENTS_LIVE": "true"})
    verbs = {a[2]: a[1] for a, _ in fake.calls if a[1] in ("update", "add")}
    assert verbs == {"DODO_PAYMENTS_API_KEY": "update", "VITE_PAYMENTS_LIVE": "add"}


def test_a_failed_set_stops_the_rest(monkeypatch, tmp_path):
    fake = FakeVercel(existing={"A", "B", "C"}, fail_on="B")
    monkeypatch.setattr(gl, "vercel", fake)
    with pytest.raises(gl.Abort, match="B"):
        gl.apply_changes(tmp_path, {"A": "1", "B": "2", "C": "3"})
    assert not any(a[2] == "C" for a, _ in fake.calls if a[1] in ("update", "add"))


# ---- the whole run -------------------------------------------------------------------------------------------

class Resp:
    def __init__(self, status, body=None):
        self.status_code, self._body = status, body or {}

    def json(self):
        return self._body


def fake_dodo(live_ok=True, also_on_test=False):
    def get(host, key, path):
        if host == gl.TEST_HOST:
            return Resp(200 if also_on_test else 401, {"items": []})
        if not live_ok:
            return Resp(401)
        if path == "/products":
            return Resp(200, {"items": products()})
        if path.startswith("/products/"):
            raise AssertionError("product details are checked in test_the_live_checks")
        return Resp(404)
    return get


def test_a_key_that_also_works_on_the_test_host_is_refused(monkeypatch):
    monkeypatch.setattr(gl, "dodo_get", fake_dodo(also_on_test=True))
    with pytest.raises(gl.Abort, match="not a live-mode key"):
        gl.gather_live({"DODO_PAYMENTS_LIVE_SECRET": LIVE_KEY})


def test_a_key_the_live_host_rejects_is_refused(monkeypatch):
    monkeypatch.setattr(gl, "dodo_get", fake_dodo(live_ok=False))
    with pytest.raises(gl.Abort, match="rejected the key"):
        gl.gather_live({"DODO_PAYMENTS_LIVE_SECRET": LIVE_KEY})


def test_the_test_key_slot_must_not_hold_the_live_key(monkeypatch):
    monkeypatch.setattr(gl, "dodo_get", fake_dodo())
    with pytest.raises(gl.Abort, match="must keep the TEST key"):
        gl.gather_live({"DODO_PAYMENTS_LIVE_SECRET": LIVE_KEY, "DODO_PAYMENTS_API_KEY": LIVE_KEY})


def test_rollback_needs_every_test_value_and_a_working_test_key(monkeypatch):
    with pytest.raises(gl.Abort, match="rollback needs"):
        gl.gather_test({"DODO_PAYMENTS_API_KEY": "k"})
    full = {"DODO_PAYMENTS_API_KEY": "dodo_test_k.x", "DODO_PAYMENTS_WEBHOOK_SECRET": "whsec_t", **{n: f"pdt_{n}" for n in gl.PRODUCT_VARS.values()}}
    monkeypatch.setattr(gl, "dodo_get", lambda host, key, path: Resp(401))
    with pytest.raises(gl.Abort, match="not accepted by Dodo's test host"):
        gl.gather_test(full)
    monkeypatch.setattr(gl, "dodo_get", lambda host, key, path: Resp(200, {"items": []}))
    api, web = gl.gather_test(full)
    assert api["DODO_PAYMENTS_ENVIRONMENT"] == "test_mode" and web == {"VITE_PAYMENTS_LIVE": "false"}


def _wire_main(monkeypatch, tmp_path, calls):
    """Point main() at a temp repo with linked projects, a fake Vercel and fake gather functions."""
    for d, name in ((tmp_path / ".vercel-api", "jobify-api"), (tmp_path, "jingalala")):
        (d / ".vercel").mkdir(parents=True, exist_ok=True)
        (d / ".vercel" / "project.json").write_text('{"projectName": "%s"}' % name)
    (tmp_path / ".env").write_text("X=1\n")
    monkeypatch.setattr(gl, "ROOT", tmp_path)
    monkeypatch.setattr(gl, "API_PROJECT_DIR", tmp_path / ".vercel-api")
    monkeypatch.setattr(gl, "WEB_PROJECT_DIR", tmp_path)
    fake = FakeVercel()
    fake.calls = calls
    monkeypatch.setattr(gl, "vercel", lambda args, cwd, value=None: (subprocess.CompletedProcess(args, 0, stdout="devnoid1", stderr="") if args[0] == "whoami" else fake(args, cwd, value)))
    monkeypatch.setattr(gl, "gather_live", lambda env: ({"DODO_PAYMENTS_ENVIRONMENT": "live_mode", "DODO_PAYMENTS_API_KEY": LIVE_KEY}, {"VITE_PAYMENTS_LIVE": "true"}))


def test_without_apply_nothing_is_changed(monkeypatch, tmp_path, capsys):
    calls = []
    _wire_main(monkeypatch, tmp_path, calls)
    assert gl.main([]) == 0
    assert not [c for c in calls if c[0][:2] in (["env", "update"], ["env", "add"])]
    out = capsys.readouterr().out
    assert "Nothing was changed" in out and LIVE_KEY not in out            # the secret is never printed


def test_with_apply_it_sets_both_projects(monkeypatch, tmp_path, capsys):
    calls = []
    _wire_main(monkeypatch, tmp_path, calls)
    assert gl.main(["--apply"]) == 0
    names = [c[0][2] for c in calls if c[0][:2] in (["env", "update"], ["env", "add"])]
    assert names == ["DODO_PAYMENTS_ENVIRONMENT", "DODO_PAYMENTS_API_KEY", "VITE_PAYMENTS_LIVE"]
    assert LIVE_KEY not in capsys.readouterr().out


def test_an_unlinked_project_stops_before_anything_happens(monkeypatch, tmp_path):
    calls = []
    _wire_main(monkeypatch, tmp_path, calls)
    (tmp_path / ".vercel-api" / ".vercel" / "project.json").write_text('{"projectName": "something-else"}')
    assert gl.main(["--apply"]) == 1 and not calls
