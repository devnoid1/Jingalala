"""POST /api/me/profile/resume: suggest profile fields from an uploaded resume (nothing is stored).

Thin on purpose: validation and parsing live in src/jobify/services/resume_import.py. The response is a
SUGGESTION; the user reviews it and saves through PUT /api/me/profile. Free (no AI credits): the parse is
local and deterministic.
"""

from __future__ import annotations

import logging
import time
from typing import Any

from fastapi import APIRouter, File, HTTPException, UploadFile

from src.api.deps import CURRENT_USER
from src.config import settings
from src.jobify.services import resume_import
from src.models import User

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/me/profile", tags=["Jobify"])


def _within_limit(user_id: int) -> bool:
    """Per-user hourly cap. Fails open: it is an abuse guard, and parsing is local and size-capped."""
    try:
        import redis

        r = redis.Redis.from_url(settings.redis_url, socket_timeout=2, socket_connect_timeout=2)
        key = f"jobify:resume:{user_id}:{int(time.time() // 3600)}"
        count = r.incr(key)
        if count == 1:
            r.expire(key, 3700)
        return int(count) <= settings.resume_import_per_hour
    except Exception as exc:  # noqa: BLE001
        log.warning("resume import limiter unavailable (%s): allowing", exc)
        return True


@router.post("/resume")
async def import_resume(file: UploadFile = File(...), user: User = CURRENT_USER) -> dict[str, Any]:
    if not _within_limit(user.id):
        raise HTTPException(status_code=429, detail="Too many resume imports. Try again in a little while.")
    data = await file.read(resume_import.MAX_BYTES + 1)         # never buffer more than the cap
    try:
        text, pages = resume_import.extract_text(file.filename or "", data)
    except resume_import.ResumeError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    suggestion = resume_import.parse_resume(text)
    suggestion["source"] = {"pages": pages, "characters": len(text)}   # no filename, no content: nothing about the document is kept
    return suggestion
