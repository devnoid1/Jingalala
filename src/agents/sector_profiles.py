"""Shared non-tech sector rubrics, domain skill maps, resume rules, and interview frameworks.

Used by agents 03 (FitScorer), 04 (ResumeTailor), 06 (OutreachComposer), and
08 (InterviewPrepper) so sector intelligence stays in one place.
"""

from __future__ import annotations

from typing import Any

NON_TECH_WEIGHTS: dict[str, float] = {
    "role_match": 0.25,
    "career_level": 0.15,
    "tech_stack": 0.20,       # domain skills & certifications
    "location": 0.15,         # location matters more for on-site/field roles
    "company_stage": 0.05,    # less relevant for established enterprises
    "growth_potential": 0.10,
    "compensation": 0.10,
}

DOMAIN_SKILL_MAPS: dict[str, list[str]] = {
    "bfsi": ["CA", "CFA", "CMA", "ACCA", "SAP FICO", "Tally", "IndAS", "IFRS", "Financial Modeling", "Credit Risk", "Audit", "KYC", "AML"],
    "finance": ["CA", "CFA", "CMA", "ACCA", "SAP FICO", "Tally", "IndAS", "IFRS", "FP&A", "Statutory Audit", "Taxation"],
    "fmcg_quickcommerce": ["Dark Store", "WMS", "Last Mile", "Category Management", "Modern Trade", "General Trade", "FMCG", "Inventory", "Supply Chain", "Vendor Management"],
    "supply_chain": ["CSCP", "CPIM", "SAP MM", "Oracle SCM", "Lean Six Sigma", "WMS", "Procurement", "Logistics", "Fleet Management"],
    "manufacturing": ["Six Sigma", "Lean", "TPM", "Kaizen", "SAP PP", "PLC", "SCADA", "ISO 9001", "EHS", "Plant Operations", "Quality Control"],
    "construction_testing": ["AutoCAD", "Revit", "BIM", "Primavera P6", "MS Project", "NDT Level II", "ISO 17025", "Soil Testing", "Material Testing", "QA/QC", "Quantity Surveying"],
    "healthcare_pharma": ["NABH", "JCI", "HIPAA", "Clinical Research", "GCP", "GLP", "Pharmacovigilance", "Hospital Operations", "Medical Coding"],
    "hospitality": ["Front Office", "Guest Relations", "Property Management Systems", "Housekeeping", "Food Safety", "Hotel Operations"],
    "ai_governance": ["AI Risk Management", "Model Governance", "Model Validation", "Responsible AI", "AI Policy", "Audit Documentation"],
    "hr": ["SHRM", "CIPD", "SAP HCM", "SuccessFactors", "Workday HCM", "Talent Acquisition", "HRBP", "Compensation & Benefits"],
    "sales": ["CRM", "Salesforce", "Territory Management", "Channel Sales", "Key Account Management", "B2B Sales", "Quota"],
    "legal": ["Contract Drafting", "IP Law", "Regulatory Compliance", "Corporate Law", "Due Diligence"],
    "education": ["Curriculum Design", "Academic Operations", "Pedagogy", "L&D", "Instructional Design"],
}

SECTOR_RESUME_RULES: dict[str, dict[str, str]] = {
    "bfsi": {
        "emphasis": "Lead with ICAI/CFA/risk certifications, audit engagements, AUM/portfolio scale, and regulatory compliance.",
        "format": "Conservative, 1-page preferred, credential-first header.",
    },
    "finance": {
        "emphasis": "Lead with CA/CFA/CMA credentials, IndAS/IFRS reporting, audit engagements, and cost/tax savings.",
        "format": "Conservative, 1-page preferred.",
    },
    "fmcg_quickcommerce": {
        "emphasis": "Highlight hub/dark-store throughput, SLA adherence, inventory turns, fill rates, and GT/MT territory growth.",
        "format": "Metrics-first operational bullets.",
    },
    "manufacturing": {
        "emphasis": "Highlight plant capacity, OEE/yield improvements, downtime reduction, safety (EHS), and ISO/Six Sigma certifications.",
        "format": "Technical + operational impact metrics.",
    },
    "construction_testing": {
        "emphasis": "Highlight project values, on-time completion, ISO 17025/NDT certifications, QA/QC compliance, and safety records.",
        "format": "Project portfolio + credential style.",
    },
    "healthcare_pharma": {
        "emphasis": "Highlight clinical/regulatory credentials (NABH, GCP, GLP), patient/lab throughput, and quality accreditation.",
        "format": "Credential-heavy clinical/ops format.",
    },
    "hospitality": {
        "emphasis": "Highlight guest service, shift responsibilities, relevant systems, and evidence of service improvements.",
        "format": "Role and property experience first, followed by operating skills.",
    },
    "ai_governance": {
        "emphasis": "Highlight model risk assessments, control reviews, policy rollout, and documented remediation outcomes.",
        "format": "Lead with relevant evidence of governance and risk work.",
    },
    "sales": {
        "emphasis": "Lead with quota attainment %, territory revenue, win rates, and channel/key-account expansion.",
        "format": "Achievement-heavy, metrics-first.",
    },
    "legal": {
        "emphasis": "Highlight bar enrollment, practice areas, regulatory/contract volume, and deal/case complexity.",
        "format": "Traditional legal CV format.",
    },
}

SECTOR_INTERVIEW_FRAMEWORKS: dict[str, dict[str, list[str]]] = {
    "bfsi": {
        "technical": ["Accounting standards (IndAS/IFRS)", "Credit underwriting & risk ratios", "RBI/SEBI regulatory compliance", "Financial modeling & variance analysis"],
        "case_study": ["Working capital optimization", "NPA/risk mitigation scenario", "Audit discrepancy resolution"],
        "behavioral": ["Ethics & compliance pushback", "Quarter-end deadline management"],
    },
    "fmcg_quickcommerce": {
        "technical": ["Dark-store / hub SLA & dispatch routing", "Inventory replenishment & shrinkage control", "Modern Trade vs General Trade margin structure"],
        "case_study": ["Peak-hour delivery bottleneck", "New city hub launch & vendor onboarding"],
        "behavioral": ["Cross-functional coordination with fleet/ops", "Handling stockouts under pressure"],
    },
    "manufacturing": {
        "technical": ["Lean / Six Sigma / TPM root-cause analysis", "Preventive vs predictive maintenance", "EHS & ISO 9001 quality audits"],
        "case_study": ["Line downtime reduction", "Scrap/yield improvement plan"],
        "behavioral": ["Shop-floor union/team leadership", "Safety incident escalation"],
    },
    "construction_testing": {
        "technical": ["ISO 17025 lab calibration & NDT methods", "Concrete/soil QA/QC standards", "BOQ, estimation & Primavera scheduling"],
        "case_study": ["Site material failure root-cause", "Schedule compression without safety compromise"],
        "behavioral": ["Contractor/client dispute resolution", "Site safety enforcement"],
    },
    "healthcare_pharma": {
        "technical": ["NABH/JCI accreditation & SOPs", "GCP/GLP & pharmacovigilance compliance", "Lab/hospital turnaround time optimization"],
        "case_study": ["Patient/sample flow bottleneck", "Quality audit readiness"],
        "behavioral": ["High-stakes clinical/ops escalation", "Multidisciplinary coordination"],
    },
    "hospitality": {
        "operations": ["Guest service, shift handovers and service recovery", "Front office and housekeeping coordination"],
        "case_study": ["Handle a guest complaint during a period of high occupancy"],
    },
    "ai_governance": {
        "technical": ["AI inventory and risk classification", "Control evidence and monitoring for deployed models"],
        "case_study": ["Review a new AI use case with missing risk documentation"],
    },
    "sales": {
        "technical": ["Territory planning & beat coverage", "Pipeline hygiene & CRM forecasting", "Distributor/channel ROI"],
        "case_study": ["Cold pitch & objection handling", "Reviving a declining territory"],
        "behavioral": ["Missing/beating quota under market headwinds", "Key account negotiation"],
    },
}


def normalize_sector(raw: str | None) -> str:
    """Normalize arbitrary sector strings to canonical keys in DOMAIN_SKILL_MAPS."""
    val = (raw or "").strip().lower()
    if not val:
        return ""
    val = {
        "bfsi_audit": "bfsi",
        "manufacturing_heavy": "manufacturing",
        "manufacturing_industrial": "manufacturing",
    }.get(val, val)
    aliases = {
        "banking": "bfsi",
        "insurance": "bfsi",
        "fintech": "bfsi",
        "fmcg": "fmcg_quickcommerce",
        "quick_commerce": "fmcg_quickcommerce",
        "retail": "fmcg_quickcommerce",
        "logistics": "supply_chain",
        "operations": "supply_chain",
        "construction": "construction_testing",
        "materials": "construction_testing",
        "testing": "construction_testing",
        "healthcare": "healthcare_pharma",
        "pharma": "healthcare_pharma",
    }
    if val in DOMAIN_SKILL_MAPS:
        return val
    for k, target in aliases.items():
        if k in val:
            return target
    return val


def is_nontech_sector(sector: str | None) -> bool:
    norm = normalize_sector(sector)
    return bool(norm and norm in DOMAIN_SKILL_MAPS)


def sector_skills_for(sector: str | None) -> list[str]:
    return list(DOMAIN_SKILL_MAPS.get(normalize_sector(sector), []))


def get_sector_interview_focus(sector: str | None) -> list[str]:
    fw: dict[str, Any] = SECTOR_INTERVIEW_FRAMEWORKS.get(normalize_sector(sector), {})
    if not fw:
        return []
    out: list[str] = []
    for bucket, items in fw.items():
        out.extend(f"[{bucket.replace('_', ' ').title()}] {item}" for item in items)
    return out
