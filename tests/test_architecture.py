"""Architecture guardrails: the safety net for the backend restructure (and for every change after it).

  1. Import boundary  The product (src/jobify) may import only itself and the shared foundation below. Anything else
                      (the legacy pipelines, scrapers, agents, experiments) must never become a dependency of what
                      customers run: it would ship in the customer image and slow every cold start.
  2. Route snapshots  Every (method, path) the customer API and the full app serve is recorded in tests/snapshots/.
                      Moving code between folders must not add, drop or rename a route by accident; when a change is
                      meant to, regenerate the snapshot (UPDATE_ROUTE_SNAPSHOTS=1) and the diff shows up in review.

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
    "src.config", "src.database", "src.models", "src.model_registry", "src.observability",
    "src.api.contract", "src.api.deps",        # the response envelope and route dependencies
    "src.auth",                                # token verification, current user
    "src.services.credit_service", "src.services.inbound_email_classifier",
    "src.services.task_dispatch", "src.services.catalog_fetch",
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
