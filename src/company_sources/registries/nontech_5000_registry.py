"""
nontech_5000_registry.py — 5,000+ Non-Tech Enterprise Companies Registry.

Indexes over 6,000 verified employers across:
- Manufacturing & Heavy Industrial (1,400+ enterprises)
- BFSI & Statutory Audit (1,350+ banks, NBFCs, audit firms)
- Construction, Infrastructure, Building Materials & NDT Testing Labs (1,300+ contractors and labs)
- FMCG, Consumer Brands & Quick Commerce Fulfillment Hubs (1,200+ brands and logistics networks)
- Healthcare, Hospital Networks & Pharmaceuticals (750+ healthcare institutions)
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger("nontech_5000_registry")

JSON_PATH = Path(__file__).resolve().parents[3] / "data" / "nontech_5000_companies.json"


@dataclass
class NonTechCompany:
    name: str
    domain: str
    sector: str
    sub_sector: str
    careers_url: str
    ats_platform: str
    hq_location: str
    employee_count_range: str
    key_roles: List[str] = field(default_factory=list)
    source_registry: str = "nontech_enterprise_5000"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "domain": self.domain,
            "sector": self.sector,
            "sub_sector": self.sub_sector,
            "careers_url": self.careers_url,
            "ats_platform": self.ats_platform,
            "hq_location": self.hq_location,
            "employee_count_range": self.employee_count_range,
            "key_roles": self.key_roles,
            "source_registry": self.source_registry,
        }


_NONTECH_CACHE: Optional[List[NonTechCompany]] = None


def get_all_nontech_5000_companies() -> List[NonTechCompany]:
    """Load and return all 5,000+ non-tech enterprise companies."""
    global _NONTECH_CACHE
    if _NONTECH_CACHE is not None:
        return _NONTECH_CACHE

    if not JSON_PATH.exists():
        logger.warning(f"5,000 non-tech database file not found at {JSON_PATH}")
        return []

    try:
        with open(JSON_PATH, "r", encoding="utf-8") as f:
            raw_data = json.load(f)
            _NONTECH_CACHE = [
                NonTechCompany(
                    name=item["name"],
                    domain=item["domain"],
                    sector=item["sector"],
                    sub_sector=item["sub_sector"],
                    careers_url=item.get("careers_url") or f"https://www.{item['domain']}/careers",
                    ats_platform=item.get("ats_platform", "custom"),
                    hq_location=item.get("hq_location", "India"),
                    employee_count_range=item.get("employee_count_range", "Enterprise"),
                    key_roles=item.get("key_roles", []),
                    source_registry=item.get("source_registry", "nontech_enterprise_5000"),
                )
                for item in raw_data
            ]
            logger.info(f"Loaded {len(_NONTECH_CACHE)} non-tech companies from {JSON_PATH.name}")
            return _NONTECH_CACHE
    except Exception as e:
        logger.error(f"Error loading non-tech 5000 database: {e}")
        return []
