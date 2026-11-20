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
    assert len(gl.find_products(products() + [{"product_id": "pdt_arch", "name": "Jingalala Basic (Monthly)", "is_archived": True}])) == len(gl.PRODUCT_NAMES)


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


def fake_probe(live=422, test=401):
    return lambda host, key: live if host == gl.LIVE_HOST else test


def test_a_key_that_also_works_on_the_test_host_is_refused(monkeypatch):
    monkeypatch.setattr(gl, "dodo_probe_checkout", fake_probe(test=422))
    with pytest.raises(gl.Abort, match="not a live-mode key"):
        gl.gather_live({"DODO_PAYMENTS_LIVE_SECRET": LIVE_KEY})


def test_a_key_the_live_host_rejects_is_refused(monkeypatch):
    monkeypatch.setattr(gl, "dodo_probe_checkout", fake_probe(live=401))
    with pytest.raises(gl.Abort, match="rejected the app key"):
        gl.gather_live({"DODO_PAYMENTS_LIVE_SECRET": LIVE_KEY})


def test_a_valid_key_that_cannot_create_checkouts_is_refused(monkeypatch):
    monkeypatch.setattr(gl, "dodo_probe_checkout", fake_probe(live=403))
    with pytest.raises(gl.Abort, match="Checkout Sessions: Write"):
        gl.gather_live({"DODO_PAYMENTS_LIVE_SECRET": LIVE_KEY})


def test_an_unexpected_answer_is_not_treated_as_permission(monkeypatch):
    monkeypatch.setattr(gl, "dodo_probe_checkout", fake_probe(live=500))
    with pytest.raises(gl.Abort, match="unexpected answer"):
        gl.gather_live({"DODO_PAYMENTS_LIVE_SECRET": LIVE_KEY})


# ---- a narrow app key plus an optional read-only key for the checks -----------------------------------------

APP_KEY = "dodo_live_AppKeyOnlyCheckouts." + "A" * 48       # scoped: Checkout Sessions Write only
READ_KEY = "dodo_live_ReadOnlyKeyForChecks." + "R" * 48      # Products + Webhooks Read


def _product_json(name):
    from src.services.plan_catalog import PLANS
    plan_id, interval = next(k for k, v in gl.PRODUCT_NAMES.items() if v == name)
    plan, monthly = PLANS[plan_id], interval == "month"
    if interval == "once":                       # one month, no autopay: a one-time product at the monthly price
        return {"is_recurring": False, "price": {"type": "one_time_price", "currency": "USD", "price": plan["monthly"] * 100,
                                                 "discount": 0, "purchasing_power_parity": False, "tax_inclusive": False}}
    return {"is_recurring": True, "price": {
        "type": "recurring_price", "currency": "USD", "price": (plan["monthly"] if monthly else plan["yearly"]) * 100, "discount": 0,
        "purchasing_power_parity": False, "tax_inclusive": False, "payment_frequency_count": 1,
        "payment_frequency_interval": "Month" if monthly else "Year",
        "trial_period_days": plan["intro_days"] if monthly else 0, "trial_amount": plan["intro_amount"] * 100 if monthly else None}}


def fake_live_dodo(readable_by):
    """Dodo's live host: only the keys in `readable_by` may read products and webhooks; every other valid key gets 403."""
    from scripts import dodo_preflight as pf
    by_id = {f"pdt_{n}": name for n, name in enumerate(gl.PRODUCT_NAMES.values(), 1)}
    calls = []

    def get(host, key, path):
        calls.append((key, path))
        if key not in readable_by:
            return Resp(403)
        if path == "/products":
            return Resp(200, {"items": [{"product_id": pid, "name": name} for pid, name in by_id.items()]})
        if path.startswith("/products/"):
            return Resp(200, _product_json(by_id[path.rsplit("/", 1)[1]]))
        if path == "/webhooks":
            return Resp(200, {"data": [{"id": "ep_1", "url": gl.WEBHOOK_URL, "disabled": False, "filter_types": list(pf.REQUIRED_EVENTS)}]})
        if path == "/webhooks/ep_1/secret":
            return Resp(200, {"secret": "whsec_live_signing_secret"})
        return Resp(404)
    get.calls = calls
    return get


def test_a_narrow_app_key_is_what_goes_to_vercel_and_a_read_only_key_does_the_checks(monkeypatch):
    fake = fake_live_dodo(readable_by={READ_KEY})
    monkeypatch.setattr(gl, "dodo_get", fake)
    monkeypatch.setattr(gl, "dodo_probe_checkout", fake_probe())
    api, web = gl.gather_live({"DODO_PAYMENTS_LIVE_SECRET": APP_KEY, "DODO_PAYMENTS_LIVE_ADMIN_KEY": READ_KEY}, require_scoped=True)
    assert api["DODO_PAYMENTS_API_KEY"] == APP_KEY and READ_KEY not in api.values()      # the read-only key never leaves this machine
    assert web == {"VITE_PAYMENTS_LIVE": "true"} and api["DODO_PAYMENTS_ENVIRONMENT"] == "live_mode"
    reads_with_app_key = [path for key, path in fake.calls if key == APP_KEY]
    assert reads_with_app_key == ["/products"]                                           # only to prove it is scoped (403)


def test_require_scoped_refuses_a_key_that_can_read_products(monkeypatch):
    monkeypatch.setattr(gl, "dodo_get", fake_live_dodo(readable_by={APP_KEY}))
    monkeypatch.setattr(gl, "dodo_probe_checkout", fake_probe())
    with pytest.raises(gl.Abort, match="more than create checkouts"):
        gl.gather_live({"DODO_PAYMENTS_LIVE_SECRET": APP_KEY}, require_scoped=True)


def test_a_broad_key_is_allowed_without_the_flag_but_warned_about(monkeypatch, capsys):
    monkeypatch.setattr(gl, "dodo_get", fake_live_dodo(readable_by={APP_KEY}))
    monkeypatch.setattr(gl, "dodo_probe_checkout", fake_probe())
    api, _ = gl.gather_live({"DODO_PAYMENTS_LIVE_SECRET": APP_KEY})
    assert api["DODO_PAYMENTS_API_KEY"] == APP_KEY and "WARNING" in capsys.readouterr().out


def test_a_scoped_key_with_no_read_key_cannot_run_the_checks(monkeypatch):
    monkeypatch.setattr(gl, "dodo_get", fake_live_dodo(readable_by=set()))
    monkeypatch.setattr(gl, "dodo_probe_checkout", fake_probe())
    with pytest.raises(gl.Abort, match="DODO_PAYMENTS_LIVE_ADMIN_KEY"):
        gl.gather_live({"DODO_PAYMENTS_LIVE_SECRET": APP_KEY})


def test_the_read_only_key_must_not_be_the_test_key_slot(monkeypatch):
    monkeypatch.setattr(gl, "dodo_get", fake_live_dodo(readable_by={READ_KEY}))
    monkeypatch.setattr(gl, "dodo_probe_checkout", fake_probe())
    with pytest.raises(gl.Abort, match="must keep the TEST key"):
        gl.gather_live({"DODO_PAYMENTS_LIVE_SECRET": APP_KEY, "DODO_PAYMENTS_LIVE_ADMIN_KEY": READ_KEY, "DODO_PAYMENTS_API_KEY": READ_KEY})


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
    seen = {}

    def fake_gather(env, require_scoped=False):
        seen["require_scoped"] = require_scoped
        return {"DODO_PAYMENTS_ENVIRONMENT": "live_mode", "DODO_PAYMENTS_API_KEY": LIVE_KEY}, {"VITE_PAYMENTS_LIVE": "true"}

    monkeypatch.setattr(gl, "gather_live", fake_gather)
    return seen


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


def test_the_require_scoped_flag_reaches_the_key_check(monkeypatch, tmp_path):
    seen = _wire_main(monkeypatch, tmp_path, [])
    assert gl.main([]) == 0 and seen["require_scoped"] is False
    assert gl.main(["--require-scoped"]) == 0 and seen["require_scoped"] is True
