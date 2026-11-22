"""
src/tsenta — Autonomous AI Career Agent & Auto-Apply Integration (YC S26 Compatibility Engine).

Provides:
- 18+ ATS classification (Workday, Greenhouse, Lever, Ashby, BambooHR, SmartRecruiters, Jobvite, Taleo, etc.)
- Tailored resume and cover letter synthesis
- Screening question resolution via Answer Bank in candidate's voice
- Human-in-the-loop review gates (Diff View)
- Verifiable cryptographic submission receipts & audit logs
- Quota tracking & multi-channel webhook dispatch

Exports are LAZY (PEP 562): `src.model_registry` imports `src.tsenta.models` on every start-up to register its
tables, and an eager package import would also load the client, service and AI stack into every API cold start.
`from src.tsenta import TsentaService` still works; the name is imported the first time it is asked for.
"""
from __future__ import annotations

import importlib
from typing import Any

_EXPORTS = {
    "detect_ats": "src.tsenta.ats_detector",
    "ATSInfo": "src.tsenta.ats_detector",
    "SUPPORTED_ATS_LIST": "src.tsenta.ats_detector",
    "TsentaSubmission": "src.tsenta.models",
    "TsentaQuota": "src.tsenta.models",
    "TsentaConfigRecord": "src.tsenta.models",
    "TsentaPayloadBuilder": "src.tsenta.payload_builder",
    "TsentaClient": "src.tsenta.client",
    "TsentaService": "src.tsenta.service",
}
__all__ = list(_EXPORTS)


def __getattr__(name: str) -> Any:
    if name not in _EXPORTS:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(importlib.import_module(_EXPORTS[name]), name)
    globals()[name] = value                      # cache: later lookups don't come back here
    return value
