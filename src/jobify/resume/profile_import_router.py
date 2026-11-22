"""POST /api/me/profile/resume: save a local resume read and suggest job-matching fields.

Thin on purpose: file validation lives in src/jobify/resume/file_import.py and resume profile persistence in
src/jobify/resume/studio.py. The structured profile and matching fields are saved; neither the uploaded file
nor its extracted text is retained. Free (no AI credits): this path uses the local deterministic reader.
"""

from __future__ import annotations

import logging
import time
from typing import Any

from fastapi import APIRouter, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from src.api.deps import CURRENT_USER, DB_SESSION
from src.config import settings
from src.jobify.resume import file_import as resume_import
from src.jobify.resume import studio as resume_studio
from src.models import User

log = logging.getLogger(__name__)
_FILE = File(...)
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
    except Exception as exc:
        log.warning("resume import limiter unavailable (%s): allowing", exc)
        return True


@router.post("/resume")
async def import_resume(file: UploadFile = _FILE, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    if not _within_limit(user.id):
        raise HTTPException(status_code=429, detail="Too many resume imports. Try again in a little while.")
    data = await file.read(resume_import.MAX_BYTES + 1)         # never buffer more than the cap
    try:
        text, pages = resume_import.extract_text(file.filename or "", data)
    except resume_import.ResumeError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    suggestion = resume_import.parse_resume(text)
    result = resume_studio.start_import(db, user, text, ai=False)
    if result["sync"]["yearsOfExperience"] is not None:
        suggestion["yearsOfExperience"] = result["sync"]["yearsOfExperience"]
    suggestion["resumeProfileSaved"] = True
    suggestion["insights"] = result["insights"]
    suggestion["source"] = {"pages": pages, "characters": len(text)}
    return suggestion
