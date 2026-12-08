"""Router for Jobify multi-sector company directory and HR/manager contact intelligence."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from src.api.deps import CURRENT_USER
from src.core.models.accounts import User
from src.jobify.contacts import service

router = APIRouter(prefix="/api", tags=["Jobify Contacts"])


class ProactiveDraftRequest(BaseModel):
    candidateName: str = Field(default="", max_length=150)
    targetRole: str = Field(default="Site Engineer", max_length=150)
    targetSector: str = Field(default="construction_testing", max_length=100)
    companyName: str = Field(..., max_length=200)
    recipientName: str = Field(default="Hiring Team", max_length=150)
    recipientTitle: str = Field(default="Hiring Manager", max_length=150)
    recipientEmail: str = Field(..., max_length=200)
    isHr: bool = Field(default=True)
    experienceYears: int = Field(default=3, ge=0, le=40)
    credentials: str = Field(default="", max_length=200)
    keyAchievement: str = Field(default="", max_length=500)
    candidatePhone: str = Field(default="", max_length=50)
    candidateLinkedin: str = Field(default="", max_length=255)


@router.get("/sectors")
def get_sectors(user: User = CURRENT_USER) -> list[dict[str, Any]]:
    """Return all supported sectors across non-tech and tech domains."""
    return service.list_sectors()


@router.get("/companies/directory")
def get_company_directory(
    user: User = CURRENT_USER,
    q: str = Query(default=""),
    sector: str | None = Query(default=None),
    atsPlatform: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    """Search and browse verified enterprise employers across FMCG, BFSI, Manufacturing, and Construction."""
    return service.list_companies(
        query=q,
        sector=sector,
        ats_platform=atsPlatform,
        page=page,
        page_size=pageSize,
    )


@router.get("/companies/contacts")
async def get_company_contacts(
    company: str = Query(..., min_length=1),
    domain: str = Query(..., min_length=3),
    sector: str = Query(default=""),
    user: User = CURRENT_USER,
) -> dict[str, Any]:
    """Retrieve verified HR heads, TA leads, and department managers for a target employer."""
    contacts = await service.get_hiring_contacts(
        company_name=company,
        domain=domain,
        sector=sector,
    )
    return {
        "company": company,
        "domain": domain,
        "contacts": contacts,
        "total": len(contacts),
    }


@router.post("/contacts/proactive-draft")
def generate_proactive_draft(
    payload: ProactiveDraftRequest,
    user: User = CURRENT_USER,
) -> dict[str, Any]:
    """Generate speculative/proactive outreach draft to an HR or Functional Manager when no job is posted."""
    return service.draft_proactive_outreach(
        user=user,
        candidate_name=payload.candidateName,
        target_role=payload.targetRole,
        target_sector=payload.targetSector,
        company_name=payload.companyName,
        recipient_name=payload.recipientName,
        recipient_title=payload.recipientTitle,
        recipient_email=payload.recipientEmail,
        is_hr=payload.isHr,
        experience_years=payload.experienceYears,
        credentials=payload.credentials,
        key_achievement=payload.keyAchievement,
        candidate_phone=payload.candidatePhone,
        candidate_linkedin=payload.candidateLinkedin,
    )
