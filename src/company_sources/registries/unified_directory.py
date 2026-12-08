"""Unified Multi-Sector Company Directory.

Aggregates enterprise employers across all sectors:
1. FMCG & Quick Commerce (Zepto, Blinkit, HUL, ITC, Nestle, Britannia, DMart)
2. BFSI & Financial Services (HDFC, ICICI, SBI, Bajaj, Deloitte, PwC, EY, KPMG)
3. Manufacturing, Industrial & Automotive (Tata Steel, L&T, Siemens, Maruti, Cummins)
4. Construction, Building Materials, Testing & Components (Bureau Veritas, SGS, Saint-Gobain, UltraTech, Asian Paints)
5. Nifty 500 & S&P 500 Enterprise Registries (over 1,000 public corporations)
6. Tier-1 Tech Registries
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class DirectoryCompany:
    name: str
    domain: str
    sector: str
    sub_sector: str
    careers_url: str
    ats_platform: str
    hq_location: str
    employee_count_range: str
    key_roles: List[str] = field(default_factory=list)
    source_registry: str = ""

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


_UNIFIED_CACHE: Optional[List[DirectoryCompany]] = None


def get_all_directory_companies() -> List[DirectoryCompany]:
    """Return all companies merged across sector registries, Nifty 500, S&P 500, and Tier-1."""
    global _UNIFIED_CACHE
    if _UNIFIED_CACHE is not None:
        return _UNIFIED_CACHE

    results: List[DirectoryCompany] = []
    seen_domains: set[str] = set()

    # 0. 5,000+ Non-Tech Enterprise Registry
    try:
        from .nontech_5000_registry import get_all_nontech_5000_companies
        for c in get_all_nontech_5000_companies():
            d = c.domain.lower()
            if d not in seen_domains:
                seen_domains.add(d)
                results.append(DirectoryCompany(
                    name=c.name,
                    domain=c.domain,
                    sector=c.sector,
                    sub_sector=c.sub_sector,
                    careers_url=c.careers_url,
                    ats_platform=c.ats_platform,
                    hq_location=c.hq_location,
                    employee_count_range=c.employee_count_range,
                    key_roles=c.key_roles,
                    source_registry=c.source_registry,
                ))
    except Exception:
        pass

    # 1. FMCG & Quick Commerce
    try:
        from .fmcg_quickcommerce_registry import get_all_fmcg_companies
        for c in get_all_fmcg_companies():
            d = c.domain.lower()
            if d not in seen_domains:
                seen_domains.add(d)
                results.append(DirectoryCompany(
                    name=c.name,
                    domain=c.domain,
                    sector="FMCG & Quick Commerce",
                    sub_sector=c.sub_sector,
                    careers_url=c.careers_url,
                    ats_platform=c.ats_platform,
                    hq_location=c.hq_location,
                    employee_count_range=c.employee_count_range,
                    key_roles=c.key_roles,
                    source_registry="fmcg_quickcommerce",
                ))
    except Exception:
        pass

    # 2. BFSI
    try:
        from .bfsi_registry import get_all_bfsi_companies
        for c in get_all_bfsi_companies():
            d = c.domain.lower()
            if d not in seen_domains:
                seen_domains.add(d)
                results.append(DirectoryCompany(
                    name=c.name,
                    domain=c.domain,
                    sector="BFSI & Audit",
                    sub_sector=c.sub_sector,
                    careers_url=c.careers_url,
                    ats_platform=c.ats_platform,
                    hq_location=c.hq_location,
                    employee_count_range=c.employee_count_range,
                    key_roles=c.key_roles,
                    source_registry="bfsi",
                ))
    except Exception:
        pass

    # 3. Manufacturing
    try:
        from .manufacturing_registry import get_all_manufacturing_companies
        for c in get_all_manufacturing_companies():
            d = c.domain.lower()
            if d not in seen_domains:
                seen_domains.add(d)
                results.append(DirectoryCompany(
                    name=c.name,
                    domain=c.domain,
                    sector="Manufacturing & Industrial",
                    sub_sector=c.sub_sector,
                    careers_url=c.careers_url,
                    ats_platform=c.ats_platform,
                    hq_location=c.hq_location,
                    employee_count_range=c.employee_count_range,
                    key_roles=c.key_roles,
                    source_registry="manufacturing",
                ))
    except Exception:
        pass

    # 4. Construction, Building Materials & Testing
    try:
        from .construction_materials_testing_registry import get_all_construction_materials_companies
        for c in get_all_construction_materials_companies():
            d = c.domain.lower()
            if d not in seen_domains:
                seen_domains.add(d)
                results.append(DirectoryCompany(
                    name=c.name,
                    domain=c.domain,
                    sector="Construction & Materials Testing",
                    sub_sector=c.sub_sector,
                    careers_url=c.careers_url,
                    ats_platform=c.ats_platform,
                    hq_location=c.hq_location,
                    employee_count_range=c.employee_count_range,
                    key_roles=c.key_roles,
                    source_registry="construction_materials_testing",
                ))
    except Exception:
        pass

    # 5. Nifty 500
    try:
        from .nifty500_registry import get_all_nifty500_companies
        for c in get_all_nifty500_companies():
            d = c.domain.lower()
            if d not in seen_domains:
                seen_domains.add(d)
                results.append(DirectoryCompany(
                    name=c.name,
                    domain=c.domain,
                    sector=c.industry,
                    sub_sector="Nifty 500 Listed",
                    careers_url=c.careers_url or f"https://www.{c.domain}/careers",
                    ats_platform="custom",
                    hq_location="India",
                    employee_count_range="Large Enterprise",
                    key_roles=c.key_roles,
                    source_registry="nifty500",
                ))
    except Exception:
        pass

    # 6. S&P 500
    try:
        from .sp500_registry import get_all_sp500_companies
        for c in get_all_sp500_companies():
            d = c.domain.lower()
            if d not in seen_domains:
                seen_domains.add(d)
                results.append(DirectoryCompany(
                    name=c.name,
                    domain=c.domain,
                    sector=getattr(c, "sector", "Global Enterprise"),
                    sub_sector="S&P 500 Listed",
                    careers_url=getattr(c, "careers_url", None) or f"https://www.{c.domain}/careers",
                    ats_platform="custom",
                    hq_location="United States / Global",
                    employee_count_range="Enterprise",
                    key_roles=[],
                    source_registry="sp500",
                ))
    except Exception:
        pass

    _UNIFIED_CACHE = results
    return results


def search_directory(
    query: str = "",
    sector: Optional[str] = None,
    ats_platform: Optional[str] = None,
) -> List[DirectoryCompany]:
    """Filter unified directory by keyword search, sector, or ATS."""
    companies = get_all_directory_companies()
    out = []
    q_lower = query.strip().lower() if query else ""
    s_lower = sector.strip().lower() if sector else ""
    ats_lower = ats_platform.strip().lower() if ats_platform else ""

    for c in companies:
        if s_lower and s_lower not in c.sector.lower() and s_lower not in c.sub_sector.lower():
            continue
        if ats_lower and ats_lower != c.ats_platform.lower():
            continue
        if q_lower:
            text = f"{c.name} {c.domain} {c.sector} {c.sub_sector} {' '.join(c.key_roles)}".lower()
            if q_lower not in text:
                continue
        out.append(c)

    return out
