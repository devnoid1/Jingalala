"""Architecture guardrails: the safety net for the backend restructure (and for every change after it).

  1. Import boundary  The product (src/jobify) may import only itself and the shared foundation below. Anything else
                      (the legacy pipelines, scrapers, agents, experiments) must never become a dependency of what
                      customers run: it would ship in the customer image and slow every cold start.
  2. Route snapshots  Every (method, path) the customer API and the full app serve is recorded in tests/snapshots/.
                      Moving code between folders must not add, drop or rename a route by accident; when a change is
                      meant to, regenerate the snapshot (UPDATE_ROUTE_SNAPSHOTS=1) and the diff shows up in review.
  3. Task names       Every Celery task name (tests/snapshots/celery_tasks.txt). Queued jobs and the beat schedule
                      find tasks BY NAME, so moving a task between modules must never rename it.
  4. Moved modules    The foundation moved to src/core; its old paths are aliases that must be the SAME module object
                      (otherwise there would be two copies of `settings`, the engine, the JWKS client...), and core
                      must not depend on feature code.

The cold-start budget (modules imported by the customer API, and the heavy ones it must never load) lives in
tests/test_customer_app.py next to the app it measures.
"""

from __future__ import annotations

import ast
import os
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOTS = ROOT / "tests" / "snapshots"

# What the product is allowed to build on. Add here deliberately (it is reviewed), never by habit.
FOUNDATION = (
    "src.jobify",                              # itself
    "src.core",                                # config, database, models, auth, observability (src/core/__init__.py)
    "src.config", "src.database", "src.models", "src.model_registry", "src.observability",   # old paths (aliases)
    "src.api.contract", "src.api.deps",        # the response envelope and route dependencies
    "src.auth",                                # old path of src.core.auth (aliases)
    "src.services.credit_service", "src.services.inbound_email_classifier",
    "src.services.task_dispatch", "src.services.catalog_fetch",
    "src.company_sources", "src.contact_intelligence",
)


def _imports(path: Path) -> list[tuple[int, str]]:
    """(line, module) for every absolute `src.*` import in a file, including `from src.services import x`."""
    out = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"), filename=str(path))):
        if isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            if node.module == "src.services":                     # `from src.services import catalog_fetch`
                out += [(node.lineno, f"src.services.{a.name}") for a in node.names]
            else:
                out.append((node.lineno, node.module))
        elif isinstance(node, ast.Import):
            out += [(node.lineno, a.name) for a in node.names]
    return [(ln, m) for ln, m in out if m.startswith("src.")]


def test_the_product_imports_only_itself_and_the_shared_foundation():
    allowed = tuple(FOUNDATION)
    bad = [f"{p.relative_to(ROOT).as_posix()}:{ln} imports {mod}"
           for p in sorted((ROOT / "src" / "jobify").rglob("*.py"))
           for ln, mod in _imports(p)
           if not any(mod == a or mod.startswith(a + ".") for a in allowed)]
    assert bad == [], "src/jobify must not depend on legacy code:\n  " + "\n  ".join(bad)


# ── route snapshots ──────────────────────────────────────────────────────────────────────────────────────

def _routes(app) -> list[str]:
    """Sorted 'METHOD /path' lines. Path converters are kept ({job_id:int}) because they change matching."""
    from tests.test_customer_app import _endpoints

    lines = {f"{m} {path}" for methods, path, _ in _endpoints(app) for m in methods if m != "HEAD"}
    return sorted(lines, key=lambda s: (re.sub(r"^\S+ ", "", s), s))


def _check(name: str, app) -> None:
    file = SNAPSHOTS / f"{name}_routes.txt"
    current = _routes(app)
    if os.environ.get("UPDATE_ROUTE_SNAPSHOTS") == "1" or not file.exists():
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("\n".join(current) + "\n", encoding="utf-8")
        if os.environ.get("CI"):
            pytest.fail(f"{file.name} was missing; generate it locally and commit it")
        return
    recorded = [ln for ln in file.read_text(encoding="utf-8").splitlines() if ln.strip()]
    added, removed = sorted(set(current) - set(recorded)), sorted(set(recorded) - set(current))
    assert not added and not removed, (
        f"the {name} app's routes changed.\n  added:   {added[:15]}\n  removed: {removed[:15]}\n"
        "If this is intended, run: UPDATE_ROUTE_SNAPSHOTS=1 python -m pytest tests/test_architecture.py and commit "
        f"tests/snapshots/{file.name}.")


def test_customer_api_routes_match_the_snapshot():
    from src.api.customer_app import app

    _check("customer", app)


def test_full_app_routes_match_the_snapshot():
    from main import app

    _check("full", app)


def test_celery_task_names_match_the_snapshot():
    """The Celery app's registered task names. Same update rule as the route snapshots."""
    from src import tasks

    file = SNAPSHOTS / "celery_tasks.txt"
    current = sorted(n for n in tasks.app.tasks if not n.startswith("celery."))
    if os.environ.get("UPDATE_ROUTE_SNAPSHOTS") == "1" or not file.exists():
        file.write_text("\n".join(current) + "\n", encoding="utf-8")
        if os.environ.get("CI"):
            pytest.fail(f"{file.name} was missing; generate it locally and commit it")
        return
    recorded = [ln for ln in file.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert current == recorded, (f"Celery task names changed: added {sorted(set(current) - set(recorded))}, "
                                 f"removed {sorted(set(recorded) - set(current))}. Queued jobs and beat find tasks by name.")


# ── moved modules ─────────────────────────────────────────────────────────────────────────────────────────

MOVED = {
    "src.config": "src.core.config", "src.database": "src.core.database", "src.models": "src.core.models",
    "src.model_registry": "src.core.model_registry", "src.observability": "src.core.observability",
    "src.production_checks": "src.core.production_checks",
    "src.auth.dependencies": "src.core.auth.dependencies", "src.auth.supabase_auth": "src.core.auth.supabase_auth",
    "src.auth.jwt_handler": "src.core.auth.jwt_handler", "src.auth.crypto": "src.core.auth.crypto",
    "src.auth.account_deletion": "src.core.auth.account_deletion",
}


@pytest.mark.parametrize(("old", "new"), sorted(MOVED.items()))
def test_an_old_import_path_is_the_same_module_as_its_new_home(old, new):
    import importlib

    assert importlib.import_module(old) is importlib.import_module(new)


def test_the_core_layer_imports_no_feature_code():
    """src/core is the bottom layer: it may not depend on the product, the workers or legacy packages."""
    # Features that need to act on signup register a hook (src.core.auth.supabase_auth.on_user_created) instead.
    allowed_outside = ("src.services.task_dispatch",)     # one TLS rule shared with the worker; tiny, no feature logic
    bad = [f"{p.relative_to(ROOT).as_posix()}:{ln} imports {mod}"
           for p in sorted((ROOT / "src" / "core").rglob("*.py"))
           for ln, mod in _imports(p)
           if not mod.startswith("src.core") and mod not in allowed_outside]
    assert bad == [], "src/core must not depend on feature code:\n  " + "\n  ".join(bad)


def test_signup_runs_the_jobs_features_hook():
    """Both apps mount the jobs router, which registers the signup job-fetch on the auth layer's hook."""
    import src.api.customer_app  # noqa: F401  (mounting the routers registers the hooks)
    from src.core.auth import supabase_auth

    assert "fetch_jobs_for_new_user" in [h.__name__ for h in supabase_auth._USER_CREATED_HOOKS]
