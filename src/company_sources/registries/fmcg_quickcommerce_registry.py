"""FMCG, Consumer Goods, and Quick Commerce / Fast E-commerce Company Registry.

Covers major enterprise employers across FMCG, packaged goods, quick commerce dark-store
networks, last-mile operations, and fast retail across India and global operations.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class FMCGCompany:
    name: str
    domain: str
    sub_sector: str  # "FMCG", "Quick Commerce", "Food & Beverage", "Retail Operations"
    careers_url: str
    ats_platform: str  # "workday", "taleo", "successfactors", "darwinbox", "greenhouse", "custom"
    hq_location: str
    employee_count_range: str
    hiring_functions: List[str] = field(default_factory=lambda: [
        "Area Sales", "Trade Marketing", "Brand Management", "Supply Chain",
        "Dark Store Operations", "Procurement", "Inventory Management", "HR"
    ])
    key_roles: List[str] = field(default_factory=lambda: [
        "Area Sales Manager", "Category Manager", "Trade Marketing Manager",
        "Dark Store Manager", "Supply Chain Executive", "Key Account Manager"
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


FMCG_QUICKCOMMERCE_COMPANIES: List[FMCGCompany] = [
    # Quick Commerce & Fast E-commerce
    FMCGCompany("Zepto", "zeptonow.com", "Quick Commerce", "https://www.zeptonow.com/careers", "greenhouse", "Mumbai", "10,000+"),
    FMCGCompany("Blinkit", "blinkit.com", "Quick Commerce", "https://blinkit.com/careers", "greenhouse", "Gurugram", "15,000+"),
    FMCGCompany("Swiggy Instamart", "swiggy.com", "Quick Commerce", "https://careers.swiggy.com", "workday", "Bengaluru", "25,000+"),
    FMCGCompany("BigBasket", "bigbasket.com", "Quick Commerce", "https://www.bigbasket.com/careers", "darwinbox", "Bengaluru", "20,000+"),
    FMCGCompany("Flipkart Minutes", "flipkart.com", "Quick Commerce", "https://www.flipkartcareers.com", "workday", "Bengaluru", "50,000+"),
    FMCGCompany("Dunzo", "dunzo.com", "Quick Commerce", "https://www.dunzo.com/careers", "greenhouse", "Bengaluru", "2,000+"),
    FMCGCompany("JioMart", "jiomart.com", "Quick Commerce", "https://relianceretail.com/careers.html", "successfactors", "Navi Mumbai", "50,000+"),
    FMCGCompany("Amazon Fresh India", "amazon.in", "Quick Commerce", "https://amazon.jobs", "custom", "Bengaluru / Hyderabad", "100,000+"),

    # Top FMCG & Consumer Goods Conglomerates
    FMCGCompany("Hindustan Unilever Limited (HUL)", "hul.co.in", "FMCG", "https://www.hul.co.in/careers/", "workday", "Mumbai", "21,000+"),
    FMCGCompany("ITC Limited", "itcportal.com", "FMCG", "https://www.itcportal.com/careers/", "taleo", "Kolkata", "35,000+"),
    FMCGCompany("Nestle India", "nestle.in", "FMCG", "https://www.nestle.in/jobs", "successfactors", "Gurugram", "9,000+"),
    FMCGCompany("Britannia Industries", "britannia.co.in", "FMCG", "https://britannia.co.in/careers", "successfactors", "Bengaluru", "5,000+"),
    FMCGCompany("Dabur India", "dabur.com", "FMCG", "https://www.dabur.com/careers", "taleo", "Ghaziabad", "7,500+"),
    FMCGCompany("Marico Limited", "marico.com", "FMCG", "https://marico.com/india/careers", "darwinbox", "Mumbai", "2,500+"),
    FMCGCompany("Godrej Consumer Products", "godrejcp.com", "FMCG", "https://www.godrejcp.com/careers", "successfactors", "Mumbai", "12,000+"),
    FMCGCompany("Procter & Gamble India (P&G)", "pg.com", "FMCG", "https://www.pgcareers.com", "workday", "Mumbai", "5,000+"),
    FMCGCompany("Colgate-Palmolive India", "colgatepalmolive.co.in", "FMCG", "https://jobs.colgate.com", "successfactors", "Mumbai", "2,500+"),
    FMCGCompany("Tata Consumer Products", "tataconsumer.com", "FMCG", "https://www.tataconsumer.com/careers", "successfactors", "Mumbai", "4,500+"),
    FMCGCompany("Amul (GCMMF)", "amul.com", "Food & Beverage", "https://amul.com/m/careers", "custom", "Anand, Gujarat", "10,000+"),
    FMCGCompany("Parle Products", "parleproducts.com", "FMCG", "https://www.parleproducts.com/careers", "custom", "Mumbai", "15,000+"),
    FMCGCompany("Haldiram's", "haldirams.com", "Food & Beverage", "https://www.haldirams.com/careers", "custom", "Noida / Nagpur", "12,000+"),
    FMCGCompany("Varun Beverages (PepsiCo Bottler)", "varunbeverages.com", "Food & Beverage", "https://varunpepsi.com/careers/", "custom", "Gurugram", "10,000+"),
    FMCGCompany("Adani Wilmar (Fortune)", "adaniwilmar.com", "FMCG", "https://www.adaniwilmar.com/careers", "successfactors", "Ahmedabad", "5,000+"),
    FMCGCompany("Mother Dairy", "motherdairy.com", "Food & Beverage", "https://www.motherdairy.com/careers", "custom", "Noida", "4,000+"),
    FMCGCompany("Bikaji Foods", "bikaji.com", "Food & Beverage", "https://www.bikaji.com/careers", "custom", "Bikaner", "3,000+"),
    FMCGCompany("Emami Limited", "emamiltd.in", "FMCG", "https://www.emamiltd.in/careers/", "custom", "Kolkata", "3,500+"),
    FMCGCompany("Jyothy Labs (Ujala, Henko)", "jyothylabs.com", "FMCG", "https://jyothylabs.com/careers/", "custom", "Mumbai", "4,000+"),

    # Fast Retail & Supermarket Chains
    FMCGCompany("Avenue Supermarts (DMart)", "dmartindia.com", "Retail Operations", "https://www.dmartindia.com/careers", "custom", "Mumbai", "13,000+"),
    FMCGCompany("Reliance Retail", "relianceretail.com", "Retail Operations", "https://relianceretail.com/careers.html", "successfactors", "Mumbai", "200,000+"),
    FMCGCompany("Trent Limited (Zudio / Westside)", "mywestside.com", "Retail Operations", "https://www.trentlimited.com/careers", "darwinbox", "Mumbai", "15,000+"),
    FMCGCompany("Shoppers Stop", "shoppersstop.com", "Retail Operations", "https://www.shoppersstop.com/careers", "darwinbox", "Mumbai", "8,000+"),
    FMCGCompany("Spencer's Retail", "spencersretail.com", "Retail Operations", "https://www.spencersretail.com/careers", "custom", "Kolkata", "5,000+"),
]


def get_all_fmcg_companies() -> List[FMCGCompany]:
    return list(FMCG_QUICKCOMMERCE_COMPANIES)
