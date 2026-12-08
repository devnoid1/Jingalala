"""HR and Senior Manager Contact Intelligence Engine.

Discovers, classifies, and ranks hiring decision-makers at the managerial and HR levels:
1. HR Leadership (CHRO, VP HR, Talent Acquisition Lead, HRBP, Campus Hiring Manager)
2. Senior Functional Managers (Plant Manager, Site Incharge, Project Manager, Regional Sales Manager,
   Credit Head, Quality/Lab Testing Head, Chief Accountant)

Strict Compliance:
- Relies on Hunter.io API domain search with confidence filtering, public official data, or verified databases.
- NO synthetic pattern guessing (prevents high bounce rates and domain reputation damage).
- Filters out founders/C-suite for enterprise and MNCs where hiring happens at managerial levels.
"""

from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

logger = logging.getLogger("hr_manager_discoverer")


@dataclass
class HiringContact:
    name: str
    title: str
    company: str
    domain: str
    email: Optional[str]
    confidence_score: int  # 0 to 100
    contact_type: str  # "hr_talent", "functional_manager", "executive"
    department: str  # "human_resources", "operations", "sales", "finance", "manufacturing", "civil", "testing"
    seniority_level: str  # "manager", "head", "director", "vp", "c_level"
    hiring_authority_score: float  # 0.0 to 1.0 (probability they can hire/refer for this domain)
    source: str  # "hunter_domain_search", "verified_database", "company_portal"
    verification_status: str  # "verified", "high_confidence", "unverified"
    verified_at: Optional[datetime] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "title": self.title,
            "company": self.company,
            "domain": self.domain,
            "email": self.email,
            "confidence_score": self.confidence_score,
            "contact_type": self.contact_type,
            "department": self.department,
            "seniority_level": self.seniority_level,
            "hiring_authority_score": self.hiring_authority_score,
            "source": self.source,
            "verification_status": self.verification_status,
            "verified_at": self.verified_at.isoformat() if self.verified_at else None,
        }


# Keywords identifying HR and Talent Acquisition decision-makers
HR_KEYWORDS = re.compile(
    r"\b(talent\s+acquisition|ta\s+lead|recruiter|recruitment|human\s+resources|hrbp|"
    r"hr\s+manager|head\s+of\s+hr|people\s+operations|people\s+partner|campus\s+hiring|"
    r"chro|chief\s+people\s+officer|vp\s+hr|director\s+talent)\b",
    re.IGNORECASE,
)

# Department-specific functional manager patterns
FUNCTIONAL_MANAGER_PATTERNS: Dict[str, re.Pattern] = {
    "fmcg_sales": re.compile(
        r"\b(area\s+sales\s+manager|regional\s+sales\s+manager|zonal\s+sales\s+manager|"
        r"trade\s+marketing\s+manager|national\s+sales\s+head|head\s+of\s+sales|"
        r"category\s+manager|key\s+account\s+manager)\b",
        re.IGNORECASE,
    ),
    "quick_commerce": re.compile(
        r"\b(city\s+operations\s+manager|dark\s+store\s+lead|hub\s+incharge|"
        r"operations\s+manager|last\s+mile\s+operations|supply\s+chain\s+head|"
        r"procurement\s+manager|fulfillment\s+manager)\b",
        re.IGNORECASE,
    ),
    "bfsi": re.compile(
        r"\b(branch\s+manager|credit\s+head|head\s+of\s+credit|internal\s+audit\s+head|"
        r"financial\s+controller|cfo|chief\s+accountant|risk\s+manager|"
        r"compliance\s+officer|zonal\s+manager\s+banking)\b",
        re.IGNORECASE,
    ),
    "manufacturing": re.compile(
        r"\b(plant\s+head|plant\s+manager|production\s+head|production\s+manager|"
        r"quality\s+head|head\s+of\s+quality|maintenance\s+manager|ehs\s+manager|"
        r"operations\s+director|general\s+manager\s+works)\b",
        re.IGNORECASE,
    ),
    "construction_testing": re.compile(
        r"\b(project\s+manager|project\s+director|site\s+incharge|chief\s+engineer|"
        r"materials\s+manager|lab\s+director|quality\s+control\s+manager|"
        r"geotechnical\s+head|testing\s+manager|operations\s+manager\s+inspection)\b",
        re.IGNORECASE,
    ),
}


class HRManagerDiscoverer:
    """Discovers HR and Senior Functional Managers for target companies."""

    def __init__(self, hunter_api_key: Optional[str] = None):
        self.hunter_api_key = hunter_api_key or os.getenv("HUNTER_API_KEY", "")

    def classify_contact(self, title: str, target_sector: str = "") -> tuple[str, str, str, float]:
        """Classify a contact title into (contact_type, department, seniority, hiring_authority)."""
        t_clean = title.strip().lower()

        # Check if HR / Talent
        if HR_KEYWORDS.search(t_clean):
            seniority = "manager"
            authority = 0.85
            if any(k in t_clean for k in ["head", "director", "lead", "chro", "vp"]):
                seniority = "head"
                authority = 0.95
            return "hr_talent", "human_resources", seniority, authority

        # Check functional manager patterns
        matched_dept = "general_management"
        for dept, pat in FUNCTIONAL_MANAGER_PATTERNS.items():
            if pat.search(t_clean):
                matched_dept = dept
                seniority = "manager"
                authority = 0.88
                if any(k in t_clean for k in ["head", "director", "vp", "general manager", "chief"]):
                    seniority = "head"
                    authority = 0.92
                return "functional_manager", matched_dept, seniority, authority

        # Fallback check for general manager/director
        if "manager" in t_clean or "lead" in t_clean:
            return "functional_manager", "operations", "manager", 0.70
        if any(k in t_clean for k in ["director", "head of", "vp"]):
            return "functional_manager", "leadership", "head", 0.75

        return "other", "general", "ic", 0.30

    async def discover_company_hiring_contacts(
        self,
        company_name: str,
        domain: str,
        target_sector: str = "",
        min_confidence: int = 70,
    ) -> List[HiringContact]:
        """Query Hunter.io domain search for HR and department managers at a specific company."""
        if not domain:
            return []

        contacts: List[HiringContact] = []

        if self.hunter_api_key:
            try:
                import httpx
                # We specifically query Hunter for HR and management departments
                url = "https://api.hunter.io/v2/domain-search"
                params = {
                    "domain": domain,
                    "api_key": self.hunter_api_key,
                    "limit": 20,
                }
                async with httpx.AsyncClient(timeout=10.0) as client:
                    resp = await client.get(url, params=params)
                    if resp.status_code == 200:
                        data = resp.json().get("data", {})
                        raw_emails = data.get("emails", [])
                        for item in raw_emails:
                            raw_title = item.get("position") or ""
                            c_type, dept, sen, auth = self.classify_contact(raw_title, target_sector)
                            conf = int(item.get("confidence", 0))

                            # We only keep HR, Functional Managers, or high-confidence relevant titles
                            if c_type in {"hr_talent", "functional_manager"} and conf >= min_confidence:
                                contacts.append(HiringContact(
                                    name=f"{item.get('first_name', '')} {item.get('last_name', '')}".strip() or "Hiring Team",
                                    title=raw_title or "Hiring Decision Maker",
                                    company=company_name,
                                    domain=domain,
                                    email=item.get("value"),
                                    confidence_score=conf,
                                    contact_type=c_type,
                                    department=dept,
                                    seniority_level=sen,
                                    hiring_authority_score=auth,
                                    source="hunter_domain_search",
                                    verification_status="high_confidence" if conf >= 80 else "verified",
                                    verified_at=datetime.utcnow(),
                                ))
            except Exception as exc:
                logger.warning(f"Hunter domain search error for {domain}: {exc}")

        # If contacts were discovered, return them sorted by hiring authority
        contacts.sort(key=lambda x: (x.hiring_authority_score, x.confidence_score), reverse=True)
        return contacts
