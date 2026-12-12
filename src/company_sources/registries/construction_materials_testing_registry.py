"""Construction, Building Materials, Components & Soil/Materials Testing Registry.

Specifically covers:
1. Infrastructure & Civil Construction Contractors (Site Engineers, Execution, Billing)
2. Building Materials: Cement, Paints, Adhesives, Waterproofing, Pipes, Ceramics
3. Soil Testing, Geotechnical Investigation, Material Testing & Inspection MNCs (Lab Technicians, Geotech, NDT)
4. Building Components, Architectural Hardware, Building Automation & Electrical Systems MNCs
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class ConstructionMaterialsCompany:
    name: str
    domain: str
    sub_sector: str  # "Construction & EPC", "Building Materials", "Testing & Certification MNC", "Building Components & Systems"
    careers_url: str
    ats_platform: str  # "taleo", "workday", "successfactors", "darwinbox", "custom"
    hq_location: str
    employee_count_range: str
    hiring_functions: List[str] = field(default_factory=lambda: [
        "Site Engineering", "Lab & Soil Testing", "Quality Control",
        "Technical Sales", "Quantity Surveying", "MEP Project Execution"
    ])
    key_roles: List[str] = field(default_factory=lambda: [
        "Site Engineer", "Lab Technician", "Soil Testing Specialist",
        "Materials Engineer", "Project Manager Construction", "Technical Sales Executive"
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


CONSTRUCTION_MATERIALS_COMPANIES: List[ConstructionMaterialsCompany] = [
    # ── Testing, Inspection, Certification & Soil/Lab Analysis MNCs ─────────────
    ConstructionMaterialsCompany("Bureau Veritas India", "bureauveritas.co.in", "Testing & Certification MNC", "https://careers.bureauveritas.com", "taleo", "Mumbai / Pan-India", "10,000+"),
    ConstructionMaterialsCompany("SGS India (Soil & Material Testing)", "sgs.com", "Testing & Certification MNC", "https://www.sgs.com/en-in/our-company/careers", "smartrecruiters", "Mumbai / Pan-India", "8,000+"),
    ConstructionMaterialsCompany("TÜV SÜD South Asia", "tuvsud.com", "Testing & Certification MNC", "https://www.tuvsud.com/en-in/careers", "successfactors", "Mumbai", "4,000+"),
    ConstructionMaterialsCompany("TÜV Rheinland India", "tuv.com", "Testing & Certification MNC", "https://www.tuv.com/india/en/careers/", "taleo", "Bengaluru", "3,000+"),
    ConstructionMaterialsCompany("Intertek India", "intertek.com", "Testing & Certification MNC", "https://www.intertek.com/careers/", "taleo", "New Delhi / Pan-India", "5,000+"),
    ConstructionMaterialsCompany("DNV India", "dnv.com", "Testing & Certification MNC", "https://www.dnv.com/careers/", "workday", "Mumbai / Bengaluru", "2,500+"),
    ConstructionMaterialsCompany("Shriram Institute for Industrial Research", "shriraminstitute.org", "Testing & Certification MNC", "https://www.shriraminstitute.org/careers.html", "custom", "Delhi / Gurugram", "1,000+"),

    # ── Building Components, Hardware, Automation & Systems MNCs ─────────────────
    ConstructionMaterialsCompany("Saint-Gobain India", "saint-gobain.co.in", "Building Components & Systems", "https://www.saint-gobain.com/en/careers", "taleo", "Chennai / Pan-India", "12,000+"),
    ConstructionMaterialsCompany("Schneider Electric India", "se.com", "Building Components & Systems", "https://www.se.com/in/en/about-us/careers/", "taleo", "Bengaluru / Gurugram", "35,000+"),
    ConstructionMaterialsCompany("Legrand India", "legrand.co.in", "Building Components & Systems", "https://www.legrand.co.in/careers", "custom", "Mumbai", "6,000+"),
    ConstructionMaterialsCompany("Hilti India (Construction Tools & Fasteners)", "hilti.in", "Building Components & Systems", "https://careers.hilti.group", "successfactors", "Gurugram / Pan-India", "2,000+"),
    ConstructionMaterialsCompany("Dormakaba India", "dormakaba.com", "Building Components & Systems", "https://www.dormakaba.com/in-en/careers", "successfactors", "Chennai / Pan-India", "1,500+"),
    ConstructionMaterialsCompany("Johnson Controls India (Building Automation)", "johnsoncontrols.com", "Building Components & Systems", "https://jobs.johnsoncontrols.com", "workday", "Pune / Mumbai", "8,000+"),
    ConstructionMaterialsCompany("Honeywell Building Solutions", "honeywell.com", "Building Components & Systems", "https://careers.honeywell.com", "workday", "Pune / Bengaluru", "10,000+"),
    ConstructionMaterialsCompany("Otis Elevator Company India", "otis.com", "Building Components & Systems", "https://www.otis.com/en/in/careers", "workday", "Mumbai / Pan-India", "4,500+"),
    ConstructionMaterialsCompany("Schindler India", "schindler.com", "Building Components & Systems", "https://www.schindler.com/in/internet/en/careers.html", "successfactors", "Pune / Pan-India", "5,000+"),
    ConstructionMaterialsCompany("Hafele India", "hafele.com", "Building Components & Systems", "https://www.hafeleindia.com/en/info/about-hafele/careers/2126/", "custom", "Mumbai", "2,000+"),
    ConstructionMaterialsCompany("Havells India (Building Electricals)", "havells.com", "Building Components & Systems", "https://www.havells.com/en/careers.html", "darwinbox", "Noida", "12,000+"),
    ConstructionMaterialsCompany("Polycab India (Wires, Cables & Building EPC)", "polycab.com", "Building Components & Systems", "https://polycab.com/careers/", "successfactors", "Mumbai", "8,000+"),

    # ── Cement, Paints, Adhesives, Waterproofing & Pipes ────────────────────────
    ConstructionMaterialsCompany("UltraTech Cement (Aditya Birla)", "ultratechcement.com", "Building Materials", "https://www.ultratechcement.com/about-us/careers", "taleo", "Mumbai", "22,000+"),
    ConstructionMaterialsCompany("Ambuja Cements (Adani)", "ambujacement.com", "Building Materials", "https://www.ambujacement.com/careers", "successfactors", "Mumbai", "8,000+"),
    ConstructionMaterialsCompany("ACC Limited (Adani)", "acclimited.com", "Building Materials", "https://www.acclimited.com/careers", "successfactors", "Mumbai", "6,500+"),
    ConstructionMaterialsCompany("Shree Cement", "shreecement.com", "Building Materials", "https://www.shreecement.com/careers", "darwinbox", "Kolkata", "7,000+"),
    ConstructionMaterialsCompany("Dalmia Bharat", "dalmiabharat.com", "Building Materials", "https://www.dalmiabharat.com/careers", "taleo", "New Delhi", "6,000+"),
    ConstructionMaterialsCompany("Asian Paints", "asianpaints.com", "Building Materials", "https://www.asianpaints.com/careers.html", "successfactors", "Mumbai", "15,000+"),
    ConstructionMaterialsCompany("Berger Paints India", "bergerpaints.com", "Building Materials", "https://www.bergerpaints.com/careers/", "custom", "Kolkata", "5,000+"),
    ConstructionMaterialsCompany("Pidilite Industries (Fevicol, Dr. Fixit)", "pidilite.com", "Building Materials", "https://www.pidilite.com/careers/", "taleo", "Mumbai", "8,500+"),
    ConstructionMaterialsCompany("Astral Limited (Astral Pipes)", "astralpipes.com", "Building Materials", "https://www.astralpipes.com/careers", "darwinbox", "Ahmedabad", "6,000+"),
    ConstructionMaterialsCompany("Supreme Industries", "supreme.co.in", "Building Materials", "https://supreme.co.in/careers/", "custom", "Mumbai", "7,000+"),
    ConstructionMaterialsCompany("Kajaria Ceramics", "kajariaceramics.com", "Building Materials", "https://www.kajariaceramics.com/career.php", "custom", "New Delhi", "4,500+"),
    ConstructionMaterialsCompany("Cera Sanitaryware", "cera-india.com", "Building Materials", "https://www.cera-india.com/careers", "custom", "Ahmedabad", "3,000+"),

    # ── Infrastructure & Civil Engineering EPC ──────────────────────────────────
    ConstructionMaterialsCompany("L&T Construction", "lntecc.com", "Construction & EPC", "https://www.lntecc.com/careers/", "taleo", "Chennai / Pan-India", "45,000+"),
    ConstructionMaterialsCompany("Shapoorji Pallonji Engineering & Construction", "shapoorjipallonji.com", "Construction & EPC", "https://www.shapoorjipallonji.com/careers", "custom", "Mumbai", "35,000+"),
    ConstructionMaterialsCompany("Tata Projects", "tataprojects.com", "Construction & EPC", "https://www.tataprojects.com/careers/", "taleo", "Mumbai / Noida", "8,000+"),
    ConstructionMaterialsCompany("Afcons Infrastructure", "afcons.com", "Construction & EPC", "https://www.afcons.com/en/careers", "custom", "Mumbai", "10,000+"),
    ConstructionMaterialsCompany("Dilip Buildcon", "dilipbuildcon.com", "Construction & EPC", "https://www.dilipbuildcon.com/careers.html", "custom", "Bhopal / Pan-India", "30,000+"),
    ConstructionMaterialsCompany("NCC Limited", "ncclimited.com", "Construction & EPC", "https://ncclimited.com/careers.html", "custom", "Hyderabad", "8,000+"),
]


def get_all_construction_materials_companies() -> List[ConstructionMaterialsCompany]:
    return list(CONSTRUCTION_MATERIALS_COMPANIES)
