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
    "People and HR": (
        "Recruiter", "Talent Acquisition Specialist", "Talent Acquisition Lead", "HR Business Partner",
        "HR Manager", "Head of Human Resources", "People Operations Manager", "Campus Recruiter",
    ),
    "Finance, accounting and audit": (
        "Chartered Accountant", "Internal Auditor", "Statutory Auditor", "Tax Consultant",
        "Financial Controller", "FP&A Manager", "Finance Manager", "Cost Accountant",
        "Treasury Manager", "Accounts Manager", "Financial Analyst", "Accountant",
    ),
    "Banking and financial services": (
        "Branch Manager", "Relationship Manager", "Credit Analyst", "Credit Manager",
        "Loan Officer", "Underwriter", "Claims Manager", "Wealth Manager",
        "Risk Manager", "Compliance Officer", "Forex Manager", "Investment Banking Associate",
    ),
    "FMCG and consumer goods": (
        "Brand Manager", "Category Manager", "Trade Marketing Manager", "Modern Trade Executive",
        "Area Sales Manager", "Regional Sales Manager", "Zonal Sales Head", "Key Account Manager",
        "Territory Sales Executive", "Channel Sales Manager", "General Trade Manager",
    ),
    "Quick commerce and fast ecommerce": (
        "Dark Store Manager", "Hub Incharge", "Last Mile Operations Lead", "City Operations Manager",
        "Fulfilment Executive", "Inventory Specialist", "Supply Chain Executive", "Procurement Specialist",
        "Returns Management Executive", "Fleet Operations Manager", "Rider Operations Lead",
    ),
    "Manufacturing and industrial": (
        "Plant Manager", "Production Manager", "Quality Assurance Engineer", "Process Engineer",
        "Maintenance Engineer", "Reliability Engineer", "EHS Safety Manager", "Industrial Engineer",
        "Lean Manufacturing Specialist", "Tool Room Engineer", "Production Shift Supervisor",
    ),
    "Construction and site engineering": (
        "Site Engineer", "Civil Engineer", "Project Manager Construction", "Quantity Surveyor",
        "Estimation Engineer", "Safety Officer Construction", "MEP Engineer", "Structural Engineer",
        "Billing Engineer", "Execution Engineer", "Planning Engineer Construction",
    ),
    "Building materials, components and testing": (
        "Lab Technician", "Soil Testing Specialist", "Material Testing Engineer", "Geotechnical Engineer",
        "Quality Control Chemist", "Concrete Technologist", "NDT Inspector", "Specification Manager",
        "Technical Sales Executive Building Materials", "Architectural Hardware Consultant",
        "Building Systems Engineer", "HVAC Project Engineer",
    ),
    "AI governance, safety and adoption": (
        "AI Governance Lead", "Responsible AI Program Manager", "AI Risk Specialist", "AI Policy Manager",
        "AI Adoption Lead", "Model Evaluator", "AI Ethics Specialist", "Human Data Operations Specialist",
        "AI Transformation Lead", "AI Audit Specialist",
    ),
    "Healthcare and pharma": (
        "Hospital Administrator", "Healthcare Operations Manager", "Clinical Research Associate",
        "Pharmacovigilance Specialist", "Regulatory Affairs Manager", "Medical Representative",
        "Lab Operations Manager", "Quality Assurance Pharmacist", "Nursing Supervisor",
        "Diagnostic Center Manager", "Medical Coder", "Biomedical Engineer",
    ),
    "Education and L&D": (
        "Academic Coordinator", "Corporate Trainer", "Learning and Development Manager",
        "Instructional Designer", "Curriculum Developer", "University Lecturer",
        "Education Counselor", "School Principal", "Training Operations Lead",
    ),
    "Legal and compliance": (
        "Legal Counsel", "Corporate Lawyer", "Legal Associate", "Compliance Manager",
        "Contract Manager", "Company Secretary", "IP Manager", "Legal Operations Manager",
        "Regulatory Compliance Specialist",
    ),
    "Human resources": (
        "HR Business Partner", "HR Manager", "Talent Acquisition Lead",
        "Compensation and Benefits Manager", "HR Operations Manager", "Employee Relations Manager",
        "People Analytics Manager", "HRIS Manager", "Campus Recruitment Lead",
    ),
    "Mechanical and automotive": (
        "Mechanical Design Engineer", "Automotive Engineer", "EV Powertrain Engineer",
        "Vehicle Dynamics Engineer", "CAD Design Engineer", "Tool Design Engineer",
        "R&D Mechanical Engineer", "HVAC Design Engineer", "Thermal Engineer",
    ),
    "Electrical and electronics": (
        "Electrical Engineer", "Power Systems Engineer", "Instrumentation Engineer",
        "Control Systems Engineer", "PCB Design Engineer", "PLC Automation Engineer",
        "Substation Engineer", "Testing and Commissioning Engineer",
    ),
    "Energy and sustainability": (
        "Renewable Energy Engineer", "Solar Project Engineer", "Wind Energy Engineer",
        "Sustainability Manager", "ESG Analyst", "Energy Auditor",
        "EV Charging Infrastructure Manager", "Environmental Engineer",
    ),
    "Hospitality and travel": (
        "Hotel General Manager", "Front Office Manager", "F&B Operations Manager",
        "Revenue Manager Hospitality", "Corporate Travel Manager", "Event Operations Manager",
        "Executive Chef", "Housekeeping Manager",
    ),
    "Real estate and facilities": (
        "Facilities Manager", "Property Manager", "Leasing Manager",
        "Real Estate Asset Manager", "Corporate Real Estate Manager", "Township Operations Manager",
    ),
    "Media, content and communications": (
        "Corporate Communications Manager", "Public Relations Manager", "Content Strategist",
        "Creative Director", "Video Producer", "Editorial Lead", "Social Media Manager",
    ),
    "Government and public policy": (
        "Public Policy Analyst", "Government Relations Manager", "Program Officer Development Sector",
        "Urban Planner", "Public Procurement Specialist",
    ),
    "Retail and store operations": (
        "Store Manager", "Visual Merchandiser", "Retail Operations Manager",
        "Category Buyer", "Loss Prevention Manager", "Mall Operations Manager",
        "Franchise Operations Manager", "Retail Area Manager",
    ),
    "Telecom and network operations": (
        "Telecom Network Engineer", "RF Engineer", "Fiber Optics Engineer",
        "NOC Operations Manager", "Tower Infrastructure Manager", "Telecom Project Manager",
        "5G Deployment Lead",
    ),
    "Consulting and advisory": (
        "Management Consultant", "Strategy Consultant", "Risk Advisory Consultant",
        "Tax Advisory Manager", "ESG Consultant", "Supply Chain Consultant",
        "Transformation Manager", "Change Management Consultant",
    ),
    "Agri, food and textiles": (
        "Food Technologist", "Quality Assurance Manager Food", "Agronomist",
        "Dairy Plant Manager", "Textile Production Manager", "Merchandiser Apparel",
        "Cold Chain Operations Manager",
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
