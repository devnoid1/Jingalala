"""Vercel serverless entrypoint for the Jobify FastAPI backend.

Vercel serves the ASGI ``app`` exported here. The repo's ``main.py`` is staged as ``jobify_app.py``
at the bundle root (see ``infra/vercel-api/deploy.ps1``), so the root is put on ``sys.path``.

Serverless limits: no Celery worker/beat and no durable local disk. Scheduled work runs on the
GCP worker VM (infra/gcp). The deployment bundle is read-only, but several modules create
``logs/`` and ``data/...`` under the *current directory* at import time, so the process starts in
a writable scratch dir under /tmp (config/ is symlinked in so relative config lookups still work).
Anything written there is ephemeral by design; durable state lives in Postgres/Redis.
"""

import os
import sys

_BUNDLE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _BUNDLE)

_WORKDIR = "/tmp/jobify"
try:
    os.makedirs(_WORKDIR, exist_ok=True)
    _cfg = os.path.join(_WORKDIR, "config")
    if not os.path.lexists(_cfg):
        os.symlink(os.path.join(_BUNDLE, "config"), _cfg)
    os.chdir(_WORKDIR)
except OSError:  # local run on a platform without /tmp: keep the current directory
    pass

import jobify_app  # noqa: E402  (the repo's main.py, staged under another name)

# src/skill_bridge/engine.py does `from main import app`; keep that import working.
sys.modules.setdefault("main", jobify_app)
app = jobify_app.app  # re-exported for Vercel
