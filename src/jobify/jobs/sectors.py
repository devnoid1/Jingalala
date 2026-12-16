"""Classify job titles by occupation using rules shared by browse and enrichment.

An employer's industry, a city, and a skill appearing in a listing are not evidence
of the occupation. Ambiguous titles can still appear under All roles and search.
"""

from __future__ import annotations

import re
from typing import Literal

OccupationKind = Literal["tech", "non_tech", "unclassified"]


def _title_pattern(*phrases: str) -> re.Pattern[str]:
    """Match complete role phrases across the punctuation found in ATS titles."""
    alternatives = "|".join(phrase.replace(" ", r"[\s/_–—-]+") for phrase in phrases)
    return re.compile(rf"(?:^|[^a-z0-9])(?:{alternatives})(?:$|[^a-z0-9])")


TECH_TITLE = _title_pattern(
    r"(?:software|backend|back end|frontend|front end|full stack|web|mobile|android|ios) (?:engineer|engineering|developer|architect|programmer|tester|analyst|intern)",
    r"(?:java|python|react|ruby|golang|dotnet|salesforce|servicenow|sap|wordpress|flutter) developer",
    r"(?:site reliability|devops|cloud|platform|data|ai|ml|machine learning|network|cybersecurity|cyber security|information security) (?:engineer|engineering|developer|architect|intern)",
    r"(?:it|information technology) (?:support|infrastructure|technician|administrator|architect|engineer)",
    r"(?:software development engineer in test|sdet|qa automation|test automation|penetration tester|systems administrator|database administrator)",
    r"(?:data scientist|security analyst|soc analyst|software development|technology lead|ai researcher|machine learning researcher)",
)

SECTOR_TITLES = {
    "construction_testing": _title_pattern(
        r"(?:civil|structural|geotechnical) (?:engineer|engineering|design|drafter|draftsman|technician|inspector)",
        r"(?:site|construction|mep|billing) (?:engineer|supervisor|coordinator|foreman|manager|technician)",
        r"(?:materials? testing|soil testing|concrete testing|ndt|non destructive testing|quantity survey(?:or|ing)?|bim (?:modeler|modeller|coordinator)|land surveyor|building inspector|project architect)",
        r"(?:construction project manager|construction superintendent|construction estimator|civil site|hvac (?:engineer|technician)|plumbing technician)",
    ),
    "bfsi_audit": _title_pattern(
        r"(?:chartered accountant|accountant|bookkeeper|accounts? (?:officer|executive|assistant|payable|receivable)|fp&a)",
        r"(?:finance|financial|credit|tax|treasury|accounting|investment|banking|internal audit|statutory audit|costing) (?:analyst|manager|lead|controller|officer|executive|assistant|trainee|director|associate|specialist|adviser|advisor)",
        r"(?:internal|external|statutory|income|financial) auditor|(?:underwriter|collection officer|collections officer|bank teller|loan officer|branch banker|relationship banker|wealth manager|investment banker|insurance broker|claims adjuster|costing|trainee finance)",
    ),
    "manufacturing_industrial": _title_pattern(
        r"(?:plant|factory|manufacturing|industrial|automotive|process) (?:manager|engineer|technician|supervisor|operator|maintenance|quality|operations)",
        r"(?:production|assembly|shop floor) (?:manager|supervisor|shift supervisor|operator|technician|planner|team lead|associate|worker)",
        r"(?:mechanical|electrical|industrial|equipment|machine) maintenance|(?:maintenance (?:engineer|mechanic|technician|fitter)|machinist|millwright|welder|cnc (?:operator|machinist|programmer)|quality inspector|quality control (?:chemist|inspector|technician|engineer)|supplier quality|lean manufacturing|six sigma|htl production)",
        r"(?:ehs|hse|occupational health and safety|health and safety) (?:officer|manager|specialist|engineer|coordinator)|(?:global safety|industrial safety|environmental health and safety)",
    ),
    "fmcg_quickcommerce": _title_pattern(
        r"(?:supply chain|warehouse|warehousing|logistics|dark store|last mile|fulfilment|fulfillment|dispatch|fleet operations|trade marketing)",
        r"(?:inventory (?:planner|analyst|specialist|manager|controller)|distribution (?:manager|supervisor)|brand manager|category (?:manager|buyer)|field sales|area sales manager|retail (?:associate|sales|store manager)|store supervisor)",
    ),
    "healthcare_pharma": _title_pattern(
        r"(?:nurse|nursing|pharmacist|pharmacy technician|physician|surgeon|dentist|paramedic|physiotherapist|occupational therapist|medical assistant|medical officer|medical coder|radiographer|phlebotomist)",
        r"(?:clinical research|clinical trial|pharmacovigilance|drug safety|regulatory affairs|laboratory (?:technician|manager|scientist|assistant|specialist)|lab technician|hospital (?:administrator|operations|manager)|medical laboratory)",
        r"clinical (?:affairs (?:manager|specialist)|data (?:manager|coordinator|associate))",
        r"(?:medical advis(?:or|er)|medical coding|pharmacovigilance physician|pv physician)",
        r"(?:biomedical (?:technician|scientist|engineer)|pathologist|patient care (?:coordinator|assistant)|healthcare assistant|quality control chemist|pharmaceutical production)",
    ),
    "ai_governance": _title_pattern(
        r"(?:ai governance|responsible ai|ai (?:ethics|policy|audit|risk|compliance)|model (?:validation|risk|governance)|algorithmic (?:audit|accountability))",
    ),
    "hospitality": _title_pattern(
        r"(?:housekeeping|housekeeper|front office (?:manager|agent|associate|supervisor)|guest services?|guest relations|hotel (?:manager|operations|receptionist)|food and beverage|f&b|income auditor)",
        r"(?:chef|cook|baker|bartender|barista|waiter|waitress|restaurant (?:manager|supervisor|server)|concierge|room attendant|kitchen steward)",
    ),
}

_OTHER_NON_TECH = _title_pattern(
    r"(?:account executive|sales (?:associate|manager|executive|representative|consultant)|business development (?:associate|executive|representative|manager)|retail assistant|cashier|customer service (?:agent|representative|associate))",
    r"(?:human resources|hr (?:generalist|manager|business partner|executive|coordinator)|recruiter|talent acquisition|paralegal|legal counsel|lawyer|teacher|teaching assistant|lecturer|social worker)",
    r"(?:marketing (?:manager|specialist|executive|coordinator)|content (?:writer|editor)|graphic designer|electrician|plumber|carpenter|truck driver|delivery driver|security guard|administrative assistant|office administrator)",
)

SECTOR_ALIASES = {
    "all": "",
    "bfsi": "bfsi_audit",
    "finance": "bfsi_audit",
    "construction": "construction_testing",
    "manufacturing": "manufacturing_industrial",
    "manufacturing_heavy": "manufacturing_industrial",
    "fmcg": "fmcg_quickcommerce",
    "healthcare": "healthcare_pharma",
}


def normalize_sector(value: str) -> str:
    sector = value.strip().lower()
    return SECTOR_ALIASES.get(sector, sector)


def job_sectors(title: str) -> frozenset[str]:
    """The supported non-tech sectors evidenced by a job title."""
    normalized = title.lower()
    if TECH_TITLE.search(normalized):
        return frozenset()
    return frozenset(sector for sector, pattern in SECTOR_TITLES.items() if pattern.search(normalized))


def matches_sector(title: str, sector: str) -> bool:
    normalized = title.lower()
    is_tech = bool(TECH_TITLE.search(normalized))
    if sector == "tech":
        return is_tech
    pattern = SECTOR_TITLES.get(sector)
    return not is_tech and pattern is not None and bool(pattern.search(normalized))


def occupation_kind(title: str) -> OccupationKind:
    """The broad occupation split, leaving insufficient title evidence unclassified."""
    normalized = title.lower()
    if TECH_TITLE.search(normalized):
        return "tech"
    if _OTHER_NON_TECH.search(normalized) or any(pattern.search(normalized) for pattern in SECTOR_TITLES.values()):
        return "non_tech"
    return "unclassified"
