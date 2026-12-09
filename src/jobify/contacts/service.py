"""Service layer for multi-sector company directory and HR/manager contact intelligence."""

from __future__ import annotations

from typing import Any

from src.core.models.accounts import User

SECTOR_TAXONOMY: list[dict[str, Any]] = [
    {
        "code": "fmcg_quickcommerce",
        "name": "FMCG, Consumer Goods & Quick Commerce",
        "description": "Packaged goods, dark store operations, retail distribution, trade marketing, last-mile logistics",
        "icon": "shopping-bag",
        "priority": 1,
        "sample_companies": ["Zepto", "Blinkit", "Hindustan Unilever", "ITC", "Nestle", "DMart", "Britannia"],
        "sample_roles": ["Dark Store Manager", "Area Sales Manager", "Category Manager", "Hub Incharge", "Supply Chain Executive"],
    },
    {
        "code": "bfsi_audit",
        "name": "Banking, Financial Services & Audit",
        "description": "Commercial banking, NBFC lending, insurance underwriting, statutory audit, taxation, risk management",
        "icon": "landmark",
        "priority": 2,
        "sample_companies": ["HDFC Bank", "ICICI Bank", "Bajaj Finance", "Deloitte", "PwC", "EY", "KPMG", "SBI Life"],
        "sample_roles": ["Chartered Accountant", "Branch Manager", "Credit Analyst", "Internal Auditor", "Compliance Officer"],
    },
    {
        "code": "manufacturing_industrial",
        "name": "Manufacturing, Automotive & Industrial",
        "description": "Heavy engineering, plant operations, automotive OEMs, tier-1 auto components, steel, chemicals",
        "icon": "factory",
        "priority": 3,
        "sample_companies": ["Larsen & Toubro", "Tata Steel", "Maruti Suzuki", "Siemens", "Mahindra", "Cummins", "Bosch"],
        "sample_roles": ["Plant Manager", "Production Manager", "Quality Engineer", "Maintenance Engineer", "EHS Manager"],
    },
    {
        "code": "construction_testing",
        "name": "Construction, Building Materials & Testing",
        "description": "Civil infrastructure, geotechnical & soil testing, materials analysis, architectural systems MNCs",
        "icon": "hard-hat",
        "priority": 4,
        "sample_companies": ["Bureau Veritas", "SGS India", "Saint-Gobain", "UltraTech Cement", "Asian Paints", "Hilti", "Pidilite"],
        "sample_roles": ["Site Engineer", "Soil Testing Specialist", "Lab Technician", "Materials Engineer", "Project Manager"],
    },
    {
        "code": "healthcare_pharma",
        "name": "Healthcare, Hospital Networks & Pharmaceuticals",
        "description": "Multi-speciality hospital chains, diagnostic labs, formulation & API plants, medical devices",
        "icon": "activity",
        "priority": 5,
        "sample_companies": ["Apollo Hospitals", "Dr Lal PathLabs", "Cipla", "Dr. Reddy's", "Fortis", "Max Healthcare", "Sun Pharma"],
        "sample_roles": ["Hospital Administrator", "Quality Control Chemist", "Clinical Research Associate", "Pharmacist"],
    },
    {
        "code": "ai_governance",
        "name": "AI Governance, Safety & Adoption",
        "description": "Non-coding AI management: responsible AI frameworks, enterprise model policy, evaluation, AI audit",
        "icon": "shield-check",
        "priority": 6,
        "sample_companies": ["Enterprise AI Units", "Global In-House Centers (GICs)", "Big 4 AI Assurance"],
        "sample_roles": ["AI Governance Lead", "Responsible AI Program Manager", "AI Risk Specialist", "Model Evaluator"],
    },
    {
        "code": "hospitality",
        "name": "Hospitality & Hotel Operations",
        "description": "Guest services, housekeeping, food and beverage, and hotel operations",
        "icon": "building-2",
        "priority": 7,
        "sample_companies": ["Accor"],
        "sample_roles": ["Guest Service Associate", "Housekeeping Supervisor", "Income Auditor"],
    },
]


def list_sectors() -> list[dict[str, Any]]:
    return SECTOR_TAXONOMY


def list_companies(
    query: str = "",
    sector: str | None = None,
    ats_platform: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    """Retrieve source-reviewed employer groups with pagination."""
    from src.company_sources.registries.unified_directory import search_directory

    all_matched = search_directory(query=query, sector=sector, ats_platform=ats_platform)
    total = len(all_matched)

    start_idx = (page - 1) * page_size
    end_idx = start_idx + page_size
    slice_data = all_matched[start_idx:end_idx]

    return {
        "items": [c.to_dict() for c in slice_data],
        "total": total,
        "page": page,
        "pageSize": page_size,
        "totalPages": (total + page_size - 1) // page_size if page_size else 1,
    }


def get_hiring_contacts(company_name: str, domain: str) -> list[dict[str, Any]]:
    """Read public leadership evidence for the reviewed employer identity."""
    from src.company_sources.registries.unified_directory import get_all_directory_companies

    key = domain.strip().casefold().removeprefix("www.")
    name = company_name.strip().casefold()
    for employer in get_all_directory_companies():
        if employer.domain == key and employer.name.casefold() == name:
            return [contact.model_dump(mode="json") for contact in employer.decision_makers]
    return []


def draft_proactive_outreach(
    user: User,
    candidate_name: str,
    target_role: str,
    target_sector: str,
    company_name: str,
    recipient_name: str,
    recipient_title: str,
    recipient_email: str,
    is_hr: bool = True,
    experience_years: int = 3,
    credentials: str = "",
    key_achievement: str = "",
    candidate_phone: str = "",
    candidate_linkedin: str = "",
) -> dict[str, Any]:
    """Draft speculative proactive outreach for unposted openings."""
    from src.contact_intelligence.proactive_outreach import ProactiveOutreachComposer

    composer = ProactiveOutreachComposer()
    draft = composer.compose_draft(
        candidate_name=candidate_name or user.full_name or "Candidate",
        target_role=target_role,
        target_sector=target_sector,
        company_name=company_name,
        recipient_name=recipient_name,
        recipient_title=recipient_title,
        recipient_email=recipient_email,
        is_hr=is_hr,
        experience_years=experience_years,
        credentials=credentials,
        key_achievement=key_achievement,
        candidate_phone=candidate_phone or (user.phone if hasattr(user, "phone") else ""),
        candidate_linkedin=candidate_linkedin,
    )

    return {
        "recipientName": draft.recipient_name,
        "recipientTitle": draft.recipient_title,
        "recipientEmail": draft.recipient_email,
        "companyName": draft.company_name,
        "targetRole": draft.target_role,
        "targetSector": draft.target_sector,
        "subjectLine": draft.subject_line,
        "body": draft.body,
        "differentiator": draft.differentiator_highlight,
    }
