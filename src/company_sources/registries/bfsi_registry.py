"""Banking, Financial Services, Insurance (BFSI) & Audit Company Registry.

Covers major commercial banks, NBFCs, life and general insurance carriers,
asset management companies, and accounting/audit firms across India.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class BFSICompany:
    name: str
    domain: str
    sub_sector: str  # "Banking", "NBFC", "Life Insurance", "General Insurance", "Audit & Tax", "AMC"
    careers_url: str
    ats_platform: str  # "taleo", "workday", "successfactors", "darwinbox", "custom"
    hq_location: str
    employee_count_range: str
    hiring_functions: List[str] = field(default_factory=lambda: [
        "Branch Banking", "Credit Underwriting", "Statutory Audit", "Taxation",
        "Risk & Compliance", "Wealth Management", "Claims Processing", "Operations"
    ])
    key_roles: List[str] = field(default_factory=lambda: [
        "Chartered Accountant", "Relationship Manager", "Credit Analyst",
        "Internal Auditor", "Branch Manager", "Compliance Officer"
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


BFSI_COMPANIES: List[BFSICompany] = [
    # Major Commercial Banks
    BFSICompany("HDFC Bank", "hdfcbank.com", "Banking", "https://www.hdfcbank.com/personal/about-us/careers", "taleo", "Mumbai", "175,000+"),
    BFSICompany("ICICI Bank", "icicibank.com", "Banking", "https://www.icicicareers.com", "custom", "Mumbai", "130,000+"),
    BFSICompany("State Bank of India (SBI)", "sbi.co.in", "Banking", "https://sbi.co.in/web/careers", "custom", "Mumbai", "230,000+"),
    BFSICompany("Axis Bank", "axisbank.com", "Banking", "https://www.axisbank.com/careers", "taleo", "Mumbai", "90,000+"),
    BFSICompany("Kotak Mahindra Bank", "kotak.com", "Banking", "https://www.kotak.com/en/about-us/careers.html", "taleo", "Mumbai", "70,000+"),
    BFSICompany("IndusInd Bank", "indusind.com", "Banking", "https://www.indusind.com/in/en/personal/careers.html", "darwinbox", "Mumbai", "35,000+"),
    BFSICompany("Bank of Baroda", "bankofbaroda.in", "Banking", "https://www.bankofbaroda.in/career", "custom", "Vadodara / Mumbai", "80,000+"),
    BFSICompany("Punjab National Bank", "pnbindia.in", "Banking", "https://www.pnbindia.in/Recruitments.aspx", "custom", "New Delhi", "100,000+"),
    BFSICompany("Federal Bank", "federalbank.co.in", "Banking", "https://www.federalbank.co.in/career", "custom", "Kochi", "14,000+"),
    BFSICompany("IDFC First Bank", "idfcfirstbank.com", "Banking", "https://careers.idfcfirstbank.com", "darwinbox", "Mumbai", "30,000+"),
    BFSICompany("Yes Bank", "yesbank.in", "Banking", "https://www.yesbank.in/about-us/careers", "taleo", "Mumbai", "25,000+"),
    BFSICompany("AU Small Finance Bank", "aubank.in", "Banking", "https://www.aubank.in/careers", "darwinbox", "Jaipur", "28,000+"),

    # Leading NBFCs & Lending Houses
    BFSICompany("Bajaj Finance Limited", "bajajfinserv.in", "NBFC", "https://www.bajajfinserv.in/careers", "successfactors", "Pune", "40,000+"),
    BFSICompany("Tata Capital", "tatacapital.com", "NBFC", "https://www.tatacapital.com/careers.html", "successfactors", "Mumbai", "15,000+"),
    BFSICompany("Muthoot Finance", "muthootfinance.com", "NBFC", "https://www.muthootfinance.com/careers", "custom", "Kochi", "26,000+"),
    BFSICompany("Cholamandalam Investment & Finance", "cholamandalam.com", "NBFC", "https://www.cholamandalam.com/careers", "darwinbox", "Chennai", "12,000+"),
    BFSICompany("Shriram Finance", "shriramfinance.in", "NBFC", "https://www.shriramfinance.in/careers", "custom", "Chennai", "55,000+"),
    BFSICompany("Mahindra & Mahindra Financial Services", "mahindrafinance.com", "NBFC", "https://www.mahindrafinance.com/careers", "darwinbox", "Mumbai", "24,000+"),
    BFSICompany("Aditya Birla Capital", "adityabirlacapital.com", "NBFC", "https://careers.adityabirlacapital.com", "taleo", "Mumbai", "30,000+"),
    BFSICompany("L&T Finance", "ltfs.com", "NBFC", "https://www.ltfs.com/careers", "successfactors", "Mumbai", "18,000+"),

    # Major Insurance Carriers
    BFSICompany("HDFC Life Insurance", "hdfclife.com", "Life Insurance", "https://www.hdfclife.com/careers", "taleo", "Mumbai", "30,000+"),
    BFSICompany("SBI Life Insurance", "sbilife.co.in", "Life Insurance", "https://www.sbilife.co.in/en/about-us/careers", "custom", "Mumbai", "20,000+"),
    BFSICompany("ICICI Prudential Life Insurance", "iciciprulife.com", "Life Insurance", "https://www.iciciprulife.com/about-us/careers.html", "custom", "Mumbai", "16,000+"),
    BFSICompany("Max Life Insurance", "maxlifeinsurance.com", "Life Insurance", "https://www.maxlifeinsurance.com/careers", "darwinbox", "Gurugram", "15,000+"),
    BFSICompany("ICICI Lombard General Insurance", "icicilombard.com", "General Insurance", "https://www.icicilombard.com/careers", "custom", "Mumbai", "11,000+"),
    BFSICompany("Star Health and Allied Insurance", "starhealth.in", "General Insurance", "https://www.starhealth.in/careers", "custom", "Chennai", "15,000+"),
    BFSICompany("Bajaj Allianz General Insurance", "bajajallianz.com", "General Insurance", "https://www.bajajallianz.com/careers", "successfactors", "Pune", "10,000+"),
    BFSICompany("HDFC ERGO General Insurance", "hdfcergo.com", "General Insurance", "https://www.hdfcergo.com/careers", "taleo", "Mumbai", "9,000+"),

    # Audit, Advisory & Accounting Firms
    BFSICompany("Deloitte India", "deloitte.com", "Audit & Tax", "https://jobsindia.deloitte.com", "icims", "Mumbai / Gurugram", "50,000+"),
    BFSICompany("PwC India (PricewaterhouseCoopers)", "pwc.in", "Audit & Tax", "https://www.pwc.in/careers.html", "workday", "Kolkata / Mumbai", "25,000+"),
    BFSICompany("EY India (Ernst & Young)", "ey.com", "Audit & Tax", "https://www.ey.com/en_in/careers", "taleo", "Gurugram / Mumbai", "40,000+"),
    BFSICompany("KPMG India", "kpmg.com", "Audit & Tax", "https://kpmg.com/in/en/home/careers.html", "taleo", "Mumbai / Gurugram", "20,000+"),
    BFSICompany("Grant Thornton Bharat", "grantthornton.in", "Audit & Tax", "https://www.grantthornton.in/careers/", "darwinbox", "New Delhi", "7,000+"),
    BFSICompany("BDO India", "bdo.in", "Audit & Tax", "https://www.bdo.in/en-gb/careers", "custom", "Mumbai", "5,000+"),
]


def get_all_bfsi_companies() -> List[BFSICompany]:
    return list(BFSI_COMPANIES)
