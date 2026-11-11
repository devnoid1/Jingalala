"""Vercel serverless entrypoint for the Jobify FastAPI backend (project-root index.py).

Vercel auto-detects a root-level ``index.py`` that exports an ASGI ``app`` and serves it on every path with
the original request path intact. (A vercel.json rewrite to /api/index does NOT work: the app then sees
"/api/index" for every request and every route 404s.) The repo's ``main.py`` is staged as ``jobify_app.py``
(see ``infra/vercel-api/deploy.ps1``), so Vercel does not pick it up instead of this shim.

Serverless limits: no Celery worker/beat and no durable local disk. Scheduled work runs on the
GCP worker VM (infra/gcp). The deployment bundle is read-only, but several modules create
``logs/`` and ``data/...`` under the *current directory* at import time, so the process starts in
a writable scratch dir under /tmp (config/ is symlinked in so relative config lookups still work).
Anything written there is ephemeral by design; durable state lives in Postgres/Redis.
"""

import os
import sys

_BUNDLE = os.path.dirname(os.path.abspath(__file__))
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

# The customer API imports only what customers can reach (src/api/customer_app.py): a cold start is the first
# request an idle user waits for, and the full platform in main.py takes ~4x longer to import. Set
# JOBIFY_FULL_APP=1 to serve the whole of main.py instead (legacy/admin endpoints).
# Vercel looks for a top-level `app = ...` assignment, so the choice lives in a function, not in a nested import.
def _load_app():
    if os.environ.get("JOBIFY_FULL_APP") == "1":
        import jobify_app  # the repo's main.py, staged under another name

        # src/skill_bridge/engine.py does `from main import app`; keep that import working.
        sys.modules.setdefault("main", jobify_app)
        return jobify_app.app
    from src.api.customer_app import app as customer_app

    return customer_app


app = _load_app()  # re-exported for Vercel
