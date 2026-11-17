"""Operational tasks that serve the platform rather than a feature.

  keep_api_warm   pings the serverless API every API_KEEPWARM_MINUTES so customers rarely hit a cold start (a cold
                  Vercel instance spends seconds importing the app before it can answer). Scheduled only when
                  API_KEEPWARM_URL is set (src/workers/app.py), i.e. on the production worker VM.
"""

from __future__ import annotations

from src.core.config import settings

from .app import app, log


@app.task(name="src.tasks.keep_api_warm", ignore_result=True)
def keep_api_warm() -> int:
    """Ping the API so a serverless instance stays loaded (see settings.api_keepwarm_url). Read-only, no user data,
    never raises: a failed ping just means the next real request may be a cold start. Returns the HTTP status (0 on error)."""
    import httpx

    try:
        return httpx.get(settings.api_keepwarm_url, timeout=20).status_code
    except httpx.HTTPError as exc:
        log.info("[keep-warm] ping failed: %s", type(exc).__name__)
        return 0
