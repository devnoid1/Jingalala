"""
jobify_founders_router.py — Phase 4 of the Jobify MVP: Founders + credit unlocks.

  GET  /api/founders?q&country&industry&hiringOnly&page&pageSize   list shape
  GET  /api/founders/facets                                        { countries, industries }
  POST /api/founders/{id}/unlock    charges credits once -> { ok, cost, state, company }
  GET  /api/jobs/{id}/founders      the founders of that job's employer, if on file (job popup)
  GET  /api/me/founders/state       { saved: [], unlocked: [] }
  PUT  /api/me/founders/{id}/saved  { saved?: bool } (no body toggles) -> state

Emails are only ever present on companies the caller has unlocked.
Logic: src/jobify/founders/service.py.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Body, HTTPException, Query
from sqlalchemy.orm import Session

from src.api.deps import CURRENT_USER, DB_SESSION
from src.core.analytics import capture
from src.jobify.founders import service as jf
from src.models import Job, PortfolioCompany, SavedFounderCompany, User

router = APIRouter(tags=["Jobify"])


def _company_or_404(db: Session, company_id: int) -> PortfolioCompany:
    company = db.query(PortfolioCompany).filter(PortfolioCompany.id == company_id).first()
    if company is None:
        raise HTTPException(404, "Company not found")
    return company


@router.get("/api/founders")
def list_founders(user: User = CURRENT_USER, db: Session = DB_SESSION, q: str = "", country: str = "", industry: str = "", hiringOnly: bool = False, page: int = Query(default=1, ge=1), pageSize: int = Query(default=10, ge=1, le=100)) -> dict[str, Any]:
    return jf.list_page(db, user, q, country, industry, hiringOnly, page, pageSize)


@router.get("/api/founders/facets")
def facets(user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    return jf.facets(db)


@router.post("/api/founders/{company_id:int}/unlock")
def unlock(company_id: int, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    _company_or_404(db, company_id)
    result = jf.unlock(db, user, company_id)
    company = jf.load_companies(db, user, ids=[company_id])[0]
    capture("founder_unlocked", {"credits_spent": result["cost"]})
    return {"ok": True, "cost": result["cost"], "state": jf.user_state(db, user), "company": company}


@router.get("/api/jobs/{job_id:int}/founders")
def job_founders(job_id: int, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    job = db.query(Job).filter(Job.id == job_id).first()
    if job is None:
        raise HTTPException(404, "Job not found")
    return jf.for_job(db, user, job)


@router.get("/api/me/founders/state")
def founders_state(user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, list[str]]:
    return jf.user_state(db, user)


@router.put("/api/me/founders/{company_id:int}/saved")
def set_saved(company_id: int, user: User = CURRENT_USER, db: Session = DB_SESSION, body: dict[str, Any] | None = Body(default=None)) -> dict[str, list[str]]:
    _company_or_404(db, company_id)
    row = (db.query(SavedFounderCompany)
           .filter(SavedFounderCompany.user_id == user.id, SavedFounderCompany.company_id == company_id).first())
    want = (row is None) if not body or "saved" not in body else bool(body["saved"])
    if want and row is None:
        db.add(SavedFounderCompany(user_id=user.id, company_id=company_id, created_at=datetime.utcnow()))
    elif not want and row is not None:
        db.delete(row)
    db.commit()
    return jf.user_state(db, user)
