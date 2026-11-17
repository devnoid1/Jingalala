"""
src/nextraise/__init__.py — NextRaise High-Volume Auto-Apply & OAuth Integration Package.

Exports are LAZY (PEP 562). `src.model_registry` imports `src.nextraise.models` on every start-up so the tables
are registered (account deletion and Alembic need them); a plain import here would also load the client and the
service (httpx, tsenta, the AI service), adding ~0.7 s to every API cold start for code customers never call.
`from src.nextraise import NextRaiseClient` still works: the name is imported the first time it is asked for.
"""
from __future__ import annotations

import importlib
from typing import Any

_EXPORTS = {
    "NextRaiseConfigRecord": "src.nextraise.models",
    "NextRaiseQuota": "src.nextraise.models",
    "NextRaiseSubmission": "src.nextraise.models",
    "NextRaiseClient": "src.nextraise.client",
    "NextRaiseService": "src.nextraise.service",
}
__all__ = list(_EXPORTS)


def __getattr__(name: str) -> Any:
    if name not in _EXPORTS:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(importlib.import_module(_EXPORTS[name]), name)
    globals()[name] = value                      # cache: later lookups don't come back here
    return value
