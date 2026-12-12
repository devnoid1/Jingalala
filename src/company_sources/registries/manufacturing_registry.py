"""Manufacturing, Industrial, Automotive & Heavy Engineering Company Registry.

Covers major industrial employers across automotive OEMs, tier-1 suppliers, steel,
metals, heavy machinery, power equipment, and chemical process manufacturing.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class ManufacturingCompany:
    name: str
    domain: str
    sub_sector: str  # "Automotive OEM", "Auto Components", "Steel & Metals", "Heavy Engineering", "Chemicals"
    careers_url: str
    ats_platform: str  # "taleo", "workday", "successfactors", "darwinbox", "custom"
    hq_location: str
    employee_count_range: str
    hiring_functions: List[str] = field(default_factory=lambda: [
        "Plant Operations", "Production Engineering", "Quality Assurance",
        "Maintenance & Reliability", "EHS Safety", "Process Engineering", "Supply Chain"
    ])
    key_roles: List[str] = field(default_factory=lambda: [
        "Plant Manager", "Production Manager", "Quality Engineer",
        "Maintenance Engineer", "EHS Safety Manager", "Process Engineer"
    ])

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "domain": self.domain,
            "sub_sector": self.sub_sector,
            "careers_url": self.careers_url,
            "ats_platform": self.ats_platform,
            "hq_location": self.hq_location,
            "employee_count_range": self.employee_count_range,
            "hiring_functions": self.hiring_functions,
            "key_roles": self.key_roles,
        }


MANUFACTURING_COMPANIES: List[ManufacturingCompany] = [
    # Heavy Engineering & Capital Equipment
    ManufacturingCompany("Larsen & Toubro (L&T)", "larsentoubro.com", "Heavy Engineering", "https://www.larsentoubro.com/corporate/careers/", "taleo", "Mumbai", "50,000+"),
    ManufacturingCompany("Siemens India", "siemens.com", "Heavy Engineering", "https://jobs.siemens.com", "successfactors", "Mumbai", "15,000+"),
    ManufacturingCompany("ABB India", "abb.com", "Heavy Engineering", "https://careers.abb/global/en", "workday", "Bengaluru", "10,000+"),
    ManufacturingCompany("Thermax Limited", "thermaxglobal.com", "Heavy Engineering", "https://www.thermaxglobal.com/careers/", "successfactors", "Pune", "5,000+"),
    ManufacturingCompany("Bharat Heavy Electricals (BHEL)", "bhel.com", "Heavy Engineering", "https://careers.bhel.in", "custom", "New Delhi", "30,000+"),
    ManufacturingCompany("Cummins India", "cummins.com", "Heavy Engineering", "https://www.cummins.com/careers", "taleo", "Pune", "10,000+"),
    ManufacturingCompany("Honeywell Automation India", "honeywell.com", "Heavy Engineering", "https://careers.honeywell.com", "workday", "Pune", "8,000+"),

    # Automotive & EV OEMs
    ManufacturingCompany("Tata Motors", "tatamotors.com", "Automotive OEM", "https://www.tatamotors.com/careers/", "successfactors", "Mumbai", "50,000+"),
    ManufacturingCompany("Maruti Suzuki India", "marutisuzuki.com", "Automotive OEM", "https://www.marutisuzuki.com/corporate/careers", "custom", "New Delhi / Gurugram", "16,000+"),
    ManufacturingCompany("Mahindra & Mahindra", "mahindra.com", "Automotive OEM", "https://www.mahindra.com/careers", "successfactors", "Mumbai", "40,000+"),
    ManufacturingCompany("Bajaj Auto", "bajajauto.com", "Automotive OEM", "https://www.bajajauto.com/careers", "taleo", "Pune", "10,000+"),
    ManufacturingCompany("Hero MotoCorp", "heromotocorp.com", "Automotive OEM", "https://jobs.heromotocorp.com", "successfactors", "New Delhi", "9,000+"),
    ManufacturingCompany("TVS Motor Company", "tvsmotor.com", "Automotive OEM", "https://www.tvsmotor.com/careers", "darwinbox", "Hosur / Chennai", "12,000+"),
    ManufacturingCompany("Eicher Motors (Royal Enfield)", "royalenfield.com", "Automotive OEM", "https://www.royalenfield.com/in/en/careers/", "successfactors", "Chennai / Gurugram", "8,000+"),

    # Auto Components & Tier-1 Suppliers
    ManufacturingCompany("Bharat Forge", "bharatforge.com", "Auto Components", "https://www.bharatforge.com/careers", "custom", "Pune", "8,000+"),
    ManufacturingCompany("Samvardhana Motherson International", "motherson.com", "Auto Components", "https://www.motherson.com/careers", "successfactors", "Noida", "100,000+"),
    ManufacturingCompany("Bosch India", "bosch.in", "Auto Components", "https://www.bosch.in/careers/", "smartrecruiters", "Bengaluru", "38,000+"),
    ManufacturingCompany("Sona BLW Precision Forgings", "sonacomstar.com", "Auto Components", "https://sonacomstar.com/careers", "custom", "Gurugram", "4,000+"),
    ManufacturingCompany("Uno Minda Limited", "unominda.com", "Auto Components", "https://www.unominda.com/careers", "darwinbox", "Gurugram", "25,000+"),

    # Steel, Metals & Mining
    ManufacturingCompany("Tata Steel", "tatasteel.com", "Steel & Metals", "https://www.tatasteel.com/careers/", "taleo", "Mumbai / Jamshedpur", "65,000+"),
    ManufacturingCompany("JSW Steel", "jsw.in", "Steel & Metals", "https://www.jsw.in/careers", "successfactors", "Mumbai", "40,000+"),
    ManufacturingCompany("Hindalco Industries (Aditya Birla)", "hindalco.com", "Steel & Metals", "https://www.hindalco.com/careers", "taleo", "Mumbai", "35,000+"),
    ManufacturingCompany("Vedanta Limited", "vedantalimited.com", "Steel & Metals", "https://www.vedantalimited.com/eng/careers.php", "darwinbox", "Mumbai", "25,000+"),
    ManufacturingCompany("Jindal Steel & Power (JSPL)", "jindalsteelpower.com", "Steel & Metals", "https://www.jindalsteelpower.com/careers.html", "custom", "New Delhi", "15,000+"),
    ManufacturingCompany("Steel Authority of India (SAIL)", "sail.co.in", "Steel & Metals", "https://sail.co.in/en/careers", "custom", "New Delhi", "60,000+"),

    # Chemicals & Process Industries
    ManufacturingCompany("SRF Limited", "srf.com", "Chemicals", "https://www.srf.com/careers/", "successfactors", "Gurugram", "8,000+"),
    ManufacturingCompany("Aarti Industries", "aarti-industries.com", "Chemicals", "https://www.aarti-industries.com/careers", "darwinbox", "Mumbai", "6,000+"),
    ManufacturingCompany("Deepak Nitrite", "godeepak.com", "Chemicals", "https://www.godeepak.com/careers/", "custom", "Vadodara", "3,500+"),
    ManufacturingCompany("UPL Limited", "upl-ltd.com", "Chemicals", "https://www.upl-ltd.com/careers", "successfactors", "Mumbai", "12,000+"),
    ManufacturingCompany("Tata Chemicals", "tatachemicals.com", "Chemicals", "https://www.tatachemicals.com/careers", "taleo", "Mumbai", "4,500+"),
]


def get_all_manufacturing_companies() -> List[ManufacturingCompany]:
    return list(MANUFACTURING_COMPANIES)
