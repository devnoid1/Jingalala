"""Contact lookup for a job: GET/POST /api/jobs/{job_id}/contacts. Thin; logic in services/contact_lookup.py.

POST charges CREDIT_COSTS["contact_lookup"] once per (user, job), queues the work for the worker and returns
immediately; the client polls GET. Credits are refunded when nothing is found. Nothing is ever sent from here.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from src.api.deps import CURRENT_USER, DB_SESSION
from src.jobify.services import contact_lookup
from src.models import User
from sqlalchemy.orm import Session

router = APIRouter(prefix="/api/jobs", tags=["Jobify"])


@router.get("/{job_id:int}/contacts")
def get_contacts(job_id: int, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    return contact_lookup.get_state(db, user, job_id)


@router.post("/{job_id:int}/contacts", status_code=202)
def find_contacts(job_id: int, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    return contact_lookup.start_lookup(db, user, job_id)
