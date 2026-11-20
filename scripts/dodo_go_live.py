"""Switch production Dodo from test mode to live mode, on Vercel, without a secret ever being typed, pasted or printed.

    python -m scripts.dodo_go_live                       # dry run: checks everything against Dodo, changes nothing
    python -m scripts.dodo_go_live --apply               # sets the live values on the two Vercel projects
    python -m scripts.dodo_go_live --require-scoped      # dry run that fails unless the app key is limited to checkouts
    python -m scripts.dodo_go_live --rollback --apply    # puts the TEST values back (read from .env, see below)

Where the values come from (nothing is typed):
  * the live API key the APP uses: DODO_PAYMENTS_LIVE_SECRET in the repo's .env. Anything before the key's own "dodo_live_"
    prefix (a copy-paste accident that once made Dodo answer 401) is dropped, and the key is proven against Dodo's live host.
    The running app makes ONE Dodo call (POST /checkouts), so this key only needs "Checkout Sessions: Write" and nothing else.
  * optionally a second, READ-ONLY key for this script's own checks: DODO_PAYMENTS_LIVE_ADMIN_KEY (Products: Read, Webhooks:
    Read). It never goes to Vercel. Without it the app key is used for the checks too, which only works while that key is broad.
    --require-scoped refuses an app key that can do more than create checkouts.
  * the live webhook signing secret: fetched from Dodo for the endpoint at WEBHOOK_URL.
  * the four live product ids: found in Dodo by name and compared with src/services/plan_catalog.py first.
  * rollback: the TEST key, test webhook secret and test product ids that are in .env as DODO_PAYMENTS_API_KEY,
    DODO_PAYMENTS_WEBHOOK_SECRET and DODO_PRODUCT_*. Do not replace those with live values.

Values go to `vercel env update/add` on STDIN (never on a command line), and only names and short fingerprints are printed.
Env values take effect at the next deployment of each project, so this script changes nothing a customer can see until the
API and the frontend are redeployed. Then run: python -m scripts.dodo_preflight --api https://api.jingalala.work
"""

from __future__ import annotations

import argparse
import hashlib
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
SCOPE = "jingalala"
WEBHOOK_URL = "https://api.jingalala.work/api/billing/webhook/dodo"
LIVE_HOST, TEST_HOST = "https://live.dodopayments.com", "https://test.dodopayments.com"
API_PROJECT_DIR = ROOT / ".vercel-api"          # linked to the jobify-api Vercel project
WEB_PROJECT_DIR = ROOT                          # linked to the jingalala (frontend) Vercel project
PRODUCT_NAMES = {                               # the products imported from test mode (names are unique; the two older live ones differ)
    ("basic", "month"): "Jingalala Basic (Monthly)", ("basic", "year"): "Jingalala Basic (Yearly)",
    ("pro", "month"): "Jingalala Pro (Monthly)", ("pro", "year"): "Jingalala Pro (Yearly)",
    # One month, no autopay (one-time products, 2026-11-20). Dodo stores these names title-cased.
    ("basic", "once"): "Jingalala Basic (1 Month, One-Time)", ("pro", "once"): "Jingalala Pro (1 Month, One-Time)",
}
PRODUCT_VARS = {
    ("basic", "month"): "DODO_PRODUCT_BASIC_MONTHLY", ("basic", "year"): "DODO_PRODUCT_BASIC_YEARLY",
    ("pro", "month"): "DODO_PRODUCT_PRO_MONTHLY", ("pro", "year"): "DODO_PRODUCT_PRO_YEARLY",
    ("basic", "once"): "DODO_PRODUCT_BASIC_ONCE", ("pro", "once"): "DODO_PRODUCT_PRO_ONCE",
}


class Abort(Exception):
    """Something is not as expected: nothing has been changed."""


# ── pure helpers (unit-tested) ─────────────────────────────────────────────────────────────────────────────────

def read_env_file(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\s*([A-Z0-9_]+)=(.*)$", line)
        if m:
            out[m.group(1)] = m.group(2).strip().strip('"').strip("'")
    return out


def clean_live_key(raw: str) -> tuple[str, int]:
    """(the key, how many stray leading characters were dropped). A Dodo key is `dodo_live_<id>.<secret>`; text in front of
    the last `dodo_live_` is not part of it."""
    raw = (raw or "").strip().strip('"').strip("'")
    i = raw.rfind("dodo_live_")
    if i < 0:
        raise Abort("DODO_PAYMENTS_LIVE_SECRET does not contain a live key (no 'dodo_live_' prefix)")
    key = raw[i:]
    if "." not in key or len(key.split(".", 1)[1]) < 20:
        raise Abort("the live key looks cut short (expected <id>.<secret>); copy it again from Dodo")
    return key, i


def fingerprint(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()[:8]


def find_products(items: list[dict[str, Any]]) -> dict[tuple[str, str], str]:
    """{(plan, interval): product_id} by exact name; refuses a missing or ambiguous name."""
    found: dict[tuple[str, str], str] = {}
    for key, name in PRODUCT_NAMES.items():
        ids = [p.get("product_id") for p in items if p.get("name") == name and not p.get("is_archived")]
        if len(ids) != 1:
            raise Abort(f"expected exactly one live product named {name!r}, found {len(ids)}")
        found[key] = ids[0]
    return found


def build_changes(*, live: bool, api: dict[str, str], web: dict[str, str]) -> dict[str, dict[str, str]]:
    """What to set on each Vercel project. `api`/`web` are already the right values for the chosen direction."""
    return {"jobify-api": dict(api), "jingalala": dict(web)}


# ── Dodo ──────────────────────────────────────────────────────────────────────────────────────────────────────

def dodo_get(host: str, key: str, path: str) -> httpx.Response:
    return httpx.get(f"{host}{path}", headers={"Authorization": f"Bearer {key}"}, timeout=30)


def dodo_probe_checkout(host: str, key: str) -> int:
    """HTTP status of POST /checkouts with an EMPTY body, which can never create anything. 422 = the key may create checkouts
    (it only failed validation); 403 = a valid key without Checkout Sessions: Write; 401 = not a valid key for this host."""
    return httpx.post(f"{host}/checkouts", headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"}, json={}, timeout=30).status_code


def gather_live(env: dict[str, str], require_scoped: bool = False) -> tuple[dict[str, str], dict[str, str]]:
    """Check Dodo's live account and return (values for the API project, values for the frontend project)."""
    from scripts import dodo_preflight as pf
    from src.services.plan_catalog import PLANS

    runtime, stray = clean_live_key(env.get("DODO_PAYMENTS_LIVE_SECRET", ""))
    print(f"  app key: found ({fingerprint(runtime)})" + (f", {stray} stray leading characters dropped" if stray else ""))
    admin = clean_live_key(env["DODO_PAYMENTS_LIVE_ADMIN_KEY"])[0] if env.get("DODO_PAYMENTS_LIVE_ADMIN_KEY") else runtime
    for name, key in (("app", runtime), ("read-only", admin)):
        if env.get("DODO_PAYMENTS_API_KEY") and fingerprint(env["DODO_PAYMENTS_API_KEY"]) == fingerprint(key):
            raise Abort(f"DODO_PAYMENTS_API_KEY in .env is the live {name} key; it must keep the TEST key (the rollback needs it)")

    # The app key must be a live key that can create checkouts: the one thing the running app does.
    code = dodo_probe_checkout(LIVE_HOST, runtime)
    if code == 401:
        raise Abort("Dodo's LIVE host rejected the app key (HTTP 401)")
    if code == 403:
        raise Abort("the app key is valid but cannot create checkouts: give it Checkout Sessions: Write")
    if code not in (400, 422):
        raise Abort(f"unexpected answer from the live host for the app key (HTTP {code})")
    if dodo_probe_checkout(TEST_HOST, runtime) != 401:
        raise Abort("the app key is also accepted by the TEST host: it is not a live-mode key")
    print("  app key: may create checkouts on the live host, refused by the test host")
    if dodo_get(LIVE_HOST, runtime, "/products").status_code in (401, 403):
        print("  app key: scoped (it cannot read products), so a leak could only create checkout pages")
    elif require_scoped:
        raise Abort("the app key can do more than create checkouts (it reads products). Create a key with only "
                    "Checkout Sessions: Write and put it in DODO_PAYMENTS_LIVE_SECRET")
    else:
        print("  WARNING  the app key is broad (it can read products, and likely refunds and payouts too); the app only needs "
              "Checkout Sessions: Write. Re-run with --require-scoped once you have a narrow key")

    # Everything below only reads Dodo, so it uses the read-only key when there is one.
    r = dodo_get(LIVE_HOST, admin, "/products")
    if r.status_code != 200:
        raise Abort(f"the key used for checks cannot read products (HTTP {r.status_code}): put a key with Products: Read and "
                    "Webhooks: Read in DODO_PAYMENTS_LIVE_ADMIN_KEY")
    print(f"  checks use the {'read-only' if admin != runtime else 'app'} key ({fingerprint(admin)})")

    ids = find_products(r.json().get("items", []))
    for (plan_id, interval), pid in ids.items():
        full = dodo_get(LIVE_HOST, admin, f"/products/{pid}").json()
        problems = pf.check_product(full, PLANS[plan_id], interval)
        if problems:
            raise Abort(f"live product {PRODUCT_NAMES[(plan_id, interval)]} ({pid}): " + "; ".join(problems))
    print("  4 live products found and they match the catalog")

    w = dodo_get(LIVE_HOST, admin, "/webhooks")
    if w.status_code != 200:
        raise Abort(f"could not list live webhooks (HTTP {w.status_code}); the key used for checks needs Webhooks: Read")
    body = w.json()
    endpoint, problems = pf.check_webhook(body.get("data") or body.get("items") or [], WEBHOOK_URL)
    if problems or endpoint is None:
        raise Abort("live webhook endpoint: " + "; ".join(problems))
    s = dodo_get(LIVE_HOST, admin, f"/webhooks/{endpoint['id']}/secret")
    if s.status_code != 200 or not s.json().get("secret"):
        raise Abort(f"could not read the live webhook's signing secret (HTTP {s.status_code}); the key used for checks needs Webhooks: Read")
    secret = s.json()["secret"]
    print(f"  live webhook {endpoint['id']}: enabled, 8 events, signing secret fetched ({fingerprint(secret)})")

    api = {"DODO_PAYMENTS_ENVIRONMENT": "live_mode", "DODO_PAYMENTS_API_KEY": runtime, "DODO_PAYMENTS_WEBHOOK_SECRET": secret,
           **{PRODUCT_VARS[k]: v for k, v in ids.items()}}
    return api, {"VITE_PAYMENTS_LIVE": "true"}


def gather_test(env: dict[str, str]) -> tuple[dict[str, str], dict[str, str]]:
    """The TEST values from .env, checked against Dodo's test host first."""
    need = ["DODO_PAYMENTS_API_KEY", "DODO_PAYMENTS_WEBHOOK_SECRET", *PRODUCT_VARS.values()]
    missing = [n for n in need if not env.get(n)]
    if missing:
        raise Abort("rollback needs these in .env: " + ", ".join(missing))
    key = env["DODO_PAYMENTS_API_KEY"]
    if dodo_get(TEST_HOST, key, "/products").status_code != 200:
        raise Abort("the TEST key in .env is not accepted by Dodo's test host (is a live key in DODO_PAYMENTS_API_KEY?)")
    print(f"  test key accepted by the test host ({fingerprint(key)})")
    api = {"DODO_PAYMENTS_ENVIRONMENT": "test_mode", "DODO_PAYMENTS_API_KEY": key,
           "DODO_PAYMENTS_WEBHOOK_SECRET": env["DODO_PAYMENTS_WEBHOOK_SECRET"], **{n: env[n] for n in PRODUCT_VARS.values()}}
    return api, {"VITE_PAYMENTS_LIVE": "false"}


# ── Vercel ────────────────────────────────────────────────────────────────────────────────────────────────────

def vercel(args: list[str], cwd: Path, value: str | None = None) -> subprocess.CompletedProcess:
    exe = shutil.which("npx") or shutil.which("npx.cmd")
    if not exe:
        raise Abort("npx was not found on PATH")
    return subprocess.run([exe, "--yes", "vercel", *args, "--scope", SCOPE], cwd=cwd, input=value, text=True, capture_output=True, timeout=180)


def existing_names(cwd: Path) -> set[str]:
    out = vercel(["env", "ls", "production"], cwd).stdout
    return set(re.findall(r"^\s*([A-Z][A-Z0-9_]+)\s", out, re.M))


def apply_changes(project_dir: Path, values: dict[str, str]) -> None:
    have = existing_names(project_dir)
    for name, value in values.items():
        verb = ["env", "update", name, "production", "--yes"] if name in have else ["env", "add", name, "production"]
        res = vercel(verb, project_dir, value=value)          # the value goes on stdin, never on the command line
        if res.returncode != 0 or "rror" in res.stderr + res.stdout[-300:]:
            raise Abort(f"vercel could not set {name} on {project_dir.name} (nothing after this was changed)")
        print(f"    set {name} ({fingerprint(value)})")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--apply", action="store_true", help="really change Vercel (without it nothing is changed)")
    ap.add_argument("--rollback", action="store_true", help="go back to the TEST values from .env")
    ap.add_argument("--require-scoped", action="store_true", help="refuse an app key that can do more than create checkouts")
    args = ap.parse_args(argv)
    sys.path.insert(0, str(ROOT))
    direction = "ROLLBACK to TEST" if args.rollback else "GO LIVE"
    print(f"Dodo {direction}: {'APPLYING' if args.apply else 'dry run, nothing will be changed'}\n")
    try:
        if not (ROOT / ".env").exists():
            raise Abort(".env not found in the repo root")
        for d, name in ((API_PROJECT_DIR, "jobify-api"), (WEB_PROJECT_DIR, "jingalala")):
            if not (d / ".vercel" / "project.json").exists() or name not in (d / ".vercel" / "project.json").read_text():
                raise Abort(f"{d} is not linked to the {name} Vercel project")
        who = vercel(["whoami"], ROOT)
        if who.returncode != 0:
            raise Abort("the Vercel CLI is not logged in (run: npx vercel login)")
        print("Checking Dodo:")
        env = read_env_file(ROOT / ".env")
        api_vals, web_vals = gather_test(env) if args.rollback else gather_live(env, require_scoped=args.require_scoped)
        changes = build_changes(live=not args.rollback, api=api_vals, web=web_vals)
        print("\nWill set (production):")
        for project, vals in changes.items():
            for name, value in vals.items():
                shown = value if name in ("DODO_PAYMENTS_ENVIRONMENT", "VITE_PAYMENTS_LIVE") or name.startswith("DODO_PRODUCT_") else f"<secret {fingerprint(value)}>"
                print(f"  {project:<10} {name} = {shown}")
        if not args.apply:
            print("\nAll checks passed. Nothing was changed. Re-run with --apply to set these.")
            return 0
        print("\nApplying:")
        for project, vals in changes.items():
            print(f"  {project}:")
            apply_changes(API_PROJECT_DIR if project == "jobify-api" else WEB_PROJECT_DIR, vals)
        print("\nDone. Values apply at the next deployment: redeploy the API and the frontend, then run\n"
              "  python -m scripts.dodo_preflight --api https://api.jingalala.work")
        return 0
    except Abort as exc:
        print(f"\nSTOPPED: {exc}\nNothing was changed by this step." if not args.apply else f"\nSTOPPED: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
