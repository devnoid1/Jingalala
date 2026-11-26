"""Job niches the shared catalog searches beyond software engineering (pure data + one rotation function).

Why: the catalog used to search five software-engineering titles only (workers/catalog.SCRAPE_QUERIES), so product,
leadership, AI/ML, design, security, sales, marketing, operations and support roles barely appeared. These are job-board
title searches, written the way postings title the role.

How they are used (src/workers/catalog.py):
  * every scheduled refresh adds a rotating slice of `settings.catalog_niche_queries_per_run` of them (`rotating_slice`),
    so each one comes round every couple of days without making one run huge;
  * niche searches skip the pay-per-use sources (`settings.ondemand_exclude_sources`), so the paid quotas do not grow;
  * `python -m src.cli catalog-niches` / `POST /api/admin/catalog-niches` search all of them once (a backfill).

Keep each title short and common. Adding a niche is a data change here; nothing else needs to know.
"""

from __future__ import annotations

from datetime import UTC, datetime

NICHES: dict[str, tuple[str, ...]] = {
    "Product": (
        "Product Manager", "Product Owner", "Technical Product Manager", "Senior Product Manager", "Product Analyst",
    ),
    "Leadership": (
        "Vice President", "VP of Engineering", "VP of Product", "Head of Engineering", "Director of Engineering",
        "Engineering Manager", "Chief Technology Officer", "Chief of Staff",
    ),
    "AI and machine learning": (
        "AI Engineer", "Machine Learning Engineer", "MLOps Engineer", "LLMOps Engineer", "Generative AI Engineer",
        "Data Scientist", "Applied Scientist", "Computer Vision Engineer", "NLP Engineer",
    ),
    "Data": ("Data Engineer", "Data Analyst", "Analytics Engineer", "Business Intelligence Analyst", "Business Analyst"),
    "Design": ("UI UX Designer", "UX Designer", "Product Designer", "UI Developer", "UX Researcher"),
    "Infrastructure": (
        "DevOps Engineer", "Site Reliability Engineer", "Platform Engineer", "Cloud Engineer", "Cloud Architect",
        "Kubernetes Engineer",
    ),
    "Security": (
        "Cybersecurity Engineer", "Security Engineer", "Security Analyst", "Application Security Engineer",
        "Penetration Tester", "SOC Analyst",
    ),
    "Customer-facing engineering": (
        "Forward Deployed Engineer", "Solutions Architect", "Solutions Engineer", "Sales Engineer",
        "Technical Account Manager", "Developer Advocate", "Implementation Engineer",
    ),
    "Other engineering": (
        "Frontend Engineer", "Mobile Developer", "iOS Developer", "Android Developer", "QA Engineer",
        "Test Automation Engineer", "Embedded Software Engineer", "Blockchain Developer", "Game Developer",
    ),
    "Sales": (
        "Sales Development Representative", "Account Executive", "Business Development Manager", "Account Manager",
        "Sales Manager", "Inside Sales Representative",
    ),
    "Marketing": (
        "Marketing Manager", "Digital Marketing Manager", "Growth Marketing Manager", "Product Marketing Manager",
        "Content Marketing Manager", "SEO Specialist", "Social Media Manager", "Performance Marketing Manager",
    ),
    "Operations": (
        "Operations Manager", "Business Operations Manager", "Program Manager", "Project Manager",
        "Revenue Operations", "Supply Chain Manager",
    ),
    "Customer support and success": (
        "Customer Success Manager", "Customer Support Specialist", "Customer Support Representative",
        "Technical Support Engineer", "Customer Experience Manager",
    ),
    "Call centre and voice support": (
        "Call Center Representative", "Customer Service Representative", "Telecaller", "Voice Process Executive",
        "Telesales Executive",
    ),
    "People and finance": (
        "Recruiter", "Talent Acquisition Specialist", "Talent Acquisition Manager", "Recruitment Coordinator",
        "HR Business Partner", "HR Generalist", "HR Operations Specialist", "People Operations Manager",
        "Learning and Development Specialist", "Financial Analyst", "Finance Manager", "Financial Controller",
        "Accountant", "Accounts Payable Specialist", "Accounts Receivable Specialist", "Bookkeeper", "Auditor",
        "Payroll Specialist", "Tax Accountant",
    ),
    "Administration and facilities": (
        "Administrative Assistant", "Administrative Coordinator", "Executive Assistant", "Office Manager",
        "Operations Coordinator", "Facilities Manager", "Procurement Specialist", "Receptionist",
    ),
    "Healthcare and care": (
        "Registered Nurse", "Nursing Assistant", "Medical Assistant", "Medical Receptionist", "Clinic Manager",
        "Healthcare Administrator", "Pharmacist", "Care Assistant", "Home Health Aide", "Patient Coordinator",
    ),
    "Education": (
        "Teacher", "Primary School Teacher", "Special Education Teacher", "School Administrator",
        "Academic Advisor", "Admissions Counselor", "Curriculum Specialist", "Teaching Assistant",
    ),
    "Retail and hospitality": (
        "Retail Sales Associate", "Store Manager", "Cashier", "Restaurant Manager", "Hotel Manager",
        "Hotel Receptionist", "Chef", "Housekeeping Supervisor", "Food Service Worker",
    ),
    "Logistics and manufacturing": (
        "Logistics Coordinator", "Warehouse Associate", "Warehouse Manager", "Supply Chain Analyst",
        "Supply Chain Manager", "Delivery Driver", "Production Supervisor", "Machine Operator",
        "Quality Inspector", "Maintenance Technician", "Electrician", "Plumber",
    ),
    "Real estate and legal": (
        "Real Estate Agent", "Leasing Consultant", "Property Manager", "Paralegal", "Legal Assistant",
        "Compliance Officer",
    ),
}


def all_queries() -> list[str]:
    """Every niche title, in order, de-duplicated case-insensitively."""
    seen: set[str] = set()
    out: list[str] = []
    for titles in NICHES.values():
        for t in titles:
            if t.lower() not in seen:
                seen.add(t.lower())
                out.append(t)
    return out


def rotating_slice(count: int, now: datetime | None = None, *, window_hours: int = 12) -> list[str]:
    """`count` niche titles for the refresh running at `now`, rotating every `window_hours` (one refresh slot), so every
    title is searched within ceil(len / count) windows. Deterministic: the same window always picks the same titles."""
    titles = all_queries()
    if count <= 0 or not titles:
        return []
    if count >= len(titles):
        return titles
    now = now or datetime.now(UTC)
    slot = int(now.timestamp() // (window_hours * 3600))
    start = (slot * count) % len(titles)
    return [titles[(start + i) % len(titles)] for i in range(count)]
