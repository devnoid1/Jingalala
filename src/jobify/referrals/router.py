"""Referral links (logic in service.py).

  GET  /api/me/referral         the caller's code, link and counts {code, link, signups, paid}
  POST /api/me/referral/claim   {code} -> {status: recorded|already|self|not_new|unknown}; credits a NEW account only
  GET  /api/admin/referrals     admin only: per referrer, sign-ups, paid accounts and USD paid (?detail=true lists them)
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.api.deps import CURRENT_USER, DB_SESSION
from src.auth.dependencies import require_admin
from src.core.analytics import capture
from src.jobify.referrals import service
from src.models import User

router = APIRouter(tags=["Jobify"])


class ClaimBody(BaseModel):
    code: str = Field(max_length=64)


@router.get("/api/me/referral")
def get_my_referral(user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    return service.my_referral(db, user)


@router.post("/api/me/referral/claim")
def claim_referral(body: ClaimBody, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, str]:
    out = service.claim(db, user, body.code)
    capture("referral_claim", {"status": out["status"]})
    return out


@router.get("/api/admin/referrals")
def admin_referrals(detail: bool = Query(False), _admin: User = Depends(require_admin),
                    db: Session = DB_SESSION) -> dict[str, Any]:
    return service.admin_report(db, detail=detail)
