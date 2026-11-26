"""Extract job-matching suggestions from an uploaded resume. Local and deterministic.

Rules (CLAUDE.md section 1: never invent experience):
* Everything returned is text that literally appears in the document. Skills and titles are matched
  against fixed vocabularies; years of experience is only taken from an explicit statement such as
  "5+ years of experience", otherwise it stays None (it is never estimated from date ranges).
* This module never stores or sends the file or its text. The route stores only the structured profile
  and matching fields through resume_studio; this parser returns a suggestion for the Jobs screen.

File handling is defensive: size and page caps, content sniffing instead of trusting the extension,
no XML parser for .docx (a regex over the text runs, so there is nothing for an XML bomb to attack),
and a cap on the uncompressed size of the document part (zip-bomb guard).
"""

from __future__ import annotations

import io
import re
import zipfile
from html import unescape
from typing import Any

from src.jobify.textclean import strip_nul

MAX_BYTES = 1_500_000          # request bodies are capped at 2 MB by the API (MAX_REQUEST_BYTES)
MAX_PDF_PAGES = 10
MAX_TEXT_CHARS = 200_000
MAX_DOCX_PART_BYTES = 8_000_000
MAX_SKILLS, MAX_ROLES, MAX_LOCATIONS = 30, 5, 3


class ResumeError(ValueError):
    """A user-facing reason the file could not be read (never includes document content)."""

    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


# ── text extraction ──────────────────────────────────────────────────────────

def extract_text(filename: str, data: bytes) -> tuple[str, int]:
    """(text, pages). Format is decided by the file's bytes; the extension must agree."""
    if not data:
        raise ResumeError("The file is empty.")
    if len(data) > MAX_BYTES:
        raise ResumeError(f"The file is larger than {MAX_BYTES // 1_000_000}.{(MAX_BYTES % 1_000_000) // 100_000} MB.", 413)
    ext = (filename or "").lower().rsplit(".", 1)[-1] if "." in (filename or "") else ""

    if data[:5] == b"%PDF-":
        if ext != "pdf":
            raise ResumeError("The file extension does not match its content.", 415)
        return _pdf_text(data)
    if data[:4] == b"PK\x03\x04":
        if ext != "docx":
            raise ResumeError("Only PDF, DOCX and TXT resumes are supported.", 415)
        return _docx_text(data), 1
    if ext == "txt":
        if b"\x00" in data[:4096]:
            raise ResumeError("That file is not plain text.", 415)
        return strip_nul(data.decode("utf-8", errors="replace"))[:MAX_TEXT_CHARS], 1
    raise ResumeError("Only PDF, DOCX and TXT resumes are supported.", 415)


def _pdf_text(data: bytes) -> tuple[str, int]:
    try:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ResumeError("That PDF is password-protected. Remove the password and try again.")
        pages = reader.pages[:MAX_PDF_PAGES]
        text = "\n".join((p.extract_text() or "") for p in pages)
    except ResumeError:
        raise
    except Exception as exc:
        raise ResumeError("We couldn't read that PDF.") from exc
    text = strip_nul(text)[:MAX_TEXT_CHARS]       # some PDFs come back as "T\x00r\x00a\x00..."
    if len(text.strip()) < 40:
        raise ResumeError("No readable text found. Scanned or image-only PDFs aren't supported yet; try a text PDF, DOCX or TXT.")
    return text, len(pages)


def _docx_text(data: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            try:
                info = zf.getinfo("word/document.xml")
            except KeyError as exc:
                raise ResumeError("That isn't a Word (.docx) document.", 415) from exc
            if info.file_size > MAX_DOCX_PART_BYTES:
                raise ResumeError("That document is too large to read.", 413)
            xml = zf.read(info).decode("utf-8", errors="replace")
    except ResumeError:
        raise
    except Exception as exc:
        raise ResumeError("We couldn't read that document.") from exc
    xml = re.sub(r"</w:p>|<w:br\s*/?>|<w:tab\s*/?>", "\n", xml)
    runs = re.sub(r"<[^>]+>", "", xml)
    text = strip_nul(unescape(runs))[:MAX_TEXT_CHARS]
    if len(text.strip()) < 40:
        raise ResumeError("No readable text found in that document.")
    return text


# ── vocabularies ─────────────────────────────────────────────────────────────
# canonical name -> regex alternatives (matched case-insensitively unless noted)

_SKILLS: dict[str, tuple[str, ...]] = {
    "Python": ("python",), "Java": ("java",), "JavaScript": ("javascript", "js", "ecmascript"),
    "TypeScript": ("typescript",), "Go": ("golang",), "C++": ("c\\+\\+",), "C#": ("c#",),
    "PHP": ("php",), "Ruby": ("ruby",), "Ruby on Rails": ("rails", "ruby on rails"), "Kotlin": ("kotlin",),
    "Scala": ("scala",), "SQL": ("sql",), "PostgreSQL": ("postgres", "postgresql"),
    "MySQL": ("mysql",), "MongoDB": ("mongodb", "mongo"), "Redis": ("redis",), "Kafka": ("kafka",),
    "RabbitMQ": ("rabbitmq",), "Elasticsearch": ("elasticsearch", "opensearch"), "DynamoDB": ("dynamodb",),
    "React": ("react", "reactjs", "react\\.js"), "Next.js": ("next\\.js", "nextjs"), "Vue": ("vue", "vue\\.js", "vuejs"),
    "Angular": ("angular",), "Svelte": ("svelte",), "Node.js": ("node\\.js", "nodejs"),
    "Express": ("express\\.js", "expressjs"), "Django": ("django",), "Flask": ("flask",), "FastAPI": ("fastapi",),
    "Spring Boot": ("spring boot",), ".NET": ("\\.net", "dotnet", "asp\\.net"), "GraphQL": ("graphql",),
    "REST APIs": ("restful", "rest apis?"), "gRPC": ("grpc",), "Docker": ("docker",),
    "Kubernetes": ("kubernetes", "k8s"), "Terraform": ("terraform",), "Ansible": ("ansible",), "AWS": ("aws", "amazon web services"),
    "GCP": ("gcp", "google cloud"), "Azure": ("azure",), "Linux": ("linux",), "Git": ("git", "github", "gitlab"),
    "CI/CD": ("ci/cd", "ci-cd", "continuous integration"), "Jenkins": ("jenkins",), "GitHub Actions": ("github actions",),
    "Pandas": ("pandas",), "NumPy": ("numpy",), "TensorFlow": ("tensorflow",), "PyTorch": ("pytorch",),
    "scikit-learn": ("scikit-learn", "sklearn"), "Spark": ("pyspark",), "Airflow": ("airflow",), "dbt": ("dbt",),
    "Snowflake": ("snowflake",), "BigQuery": ("bigquery",), "Tableau": ("tableau",), "Power BI": ("power bi", "powerbi"),
    "Excel": ("excel",), "Figma": ("figma",), "Jira": ("jira",), "Agile": ("agile",), "Scrum": ("scrum",),
    "Machine Learning": ("machine learning",), "Deep Learning": ("deep learning",), "NLP": ("nlp", "natural language processing"),
    "LLMs": ("llm", "llms", "large language models"), "Computer Vision": ("computer vision",), "Selenium": ("selenium",),
    "Cypress": ("cypress",), "Jest": ("jest",), "Pytest": ("pytest",), "Android": ("android",), "iOS": ("ios",),
    "React Native": ("react native",), "Flutter": ("flutter",), "HTML": ("html", "html5"), "CSS": ("css", "css3"),
    "Tailwind CSS": ("tailwind", "tailwindcss"), "Redux": ("redux",), "Microservices": ("microservices", "micro-services"),
    "System Design": ("system design",), "Data Analysis": ("data analysis", "data analytics"), "SEO": ("seo",),
    "Product Management": ("product management",), "UI/UX": ("ui/ux", "ux design", "ui design"),
    "Cybersecurity": ("cybersecurity", "application security", "appsec"), "Celery": ("celery",), "SQLAlchemy": ("sqlalchemy",),
    "Prometheus": ("prometheus",), "Grafana": ("grafana",), "Nginx": ("nginx",), "Bash": ("bash", "shell scripting"),
    # --- BFSI, Audit & Finance ---
    "Chartered Accountant": ("chartered accountant", "icai"), "CPA": ("cpa", "certified public accountant"),
    "CFA": ("cfa", "chartered financial analyst"), "ACCA": ("acca",), "CMA": ("cma", "cost accountant"),
    "SAP FICO": ("sap fico", "fico", "sap fi", "sap co"), "Tally": ("tally", "tallyprime", "tally erp"),
    "IndAS": ("indas", "ind-as", "indian accounting standards"), "IFRS": ("ifrs",), "GST": ("gst", "goods and services tax"),
    "TDS": ("tds", "tax deducted at source"), "Statutory Audit": ("statutory audit", "statutory auditing"),
    "Internal Audit": ("internal audit", "internal auditing"), "Forensic Audit": ("forensic audit",),
    "Financial Modeling": ("financial model(?:l)?ing",), "FP&A": ("fp&a", "financial planning and analysis"),
    "AML/KYC": ("aml", "kyc", "anti-money laundering"), "Credit Analysis": ("credit analysis", "credit underwriting"),
    "Treasury": ("treasury management", "cash management"),
    # --- Construction, Civil & Soil/Materials Testing ---
    "NDT": ("ndt", "non-destructive testing", "nondestructive testing"),
    "NDT Level II": ("ndt level 2", "ndt level ii", "asnt level ii", "asnt level 2"),
    "ISO 17025": ("iso 17025", "iso/iec 17025", "nabl", "nabl accreditation"),
    "Soil Testing": ("soil testing", "geotechnical testing", "soil investigation"),
    "Soil Compaction": ("soil compaction", "proctor test", "modified proctor", "core cutter"),
    "CBR Testing": ("cbr", "california bearing ratio"),
    "Atterberg Limits": ("atterberg limits?", "liquid limit", "plastic limit"),
    "Concrete Technology": ("concrete mix design", "concrete testing", "slump test", "cube testing"),
    "Sieve Analysis": ("sieve analysis", "aggregate testing"),
    "Plate Load Test": ("plate load test", "standard penetration test", "spt"),
    "AutoCAD Civil": ("autocad", "autocad civil 3d", "civil 3d"),
    "BIM": ("bim", "building information modeling", "revit", "revit structure"),
    "Primavera P6": ("primavera", "primavera p6"), "Quantity Surveying": ("quantity surveying", "boq"),
    "Total Station": ("total station", "topographical survey"),
    "IS Codes": ("is codes?", "is 456", "is 2720", "astm standards?", "bs standards?"),
    # --- Manufacturing & Industrial Engineering ---
    "Six Sigma": ("six sigma", "lean six sigma", "green belt", "black belt"),
    "Lean Manufacturing": ("lean manufacturing", "5s", "kaizen", "tpm", "total productive maintenance"),
    "Root Cause Analysis": ("root cause analysis", "rca", "5-why", "fishbone"),
    "OEE": ("oee", "overall equipment effectiveness"),
    "CAPA": ("capa", "corrective and preventive action", "non-conformance", "ncr"),
    "PPAP/APQP": ("ppap", "apqp", "fmea"),
    "ISO 9001": ("iso 9001", "iso 9001:2015", "quality management system", "qms"),
    "ISO 14001": ("iso 14001", "environmental management system", "ems"),
    "ISO 45001": ("iso 45001", "ohsas 18001", "occupational health and safety"),
    "EHS": ("ehs", "hse", "safety management", "industrial safety"),
    "PLC/SCADA": ("plc", "scada", "programmable logic controller"),
    "CNC": ("cnc", "cnc machining", "cnc programming"), "SAP PP/QM": ("sap pp", "sap qm"),
    # --- FMCG, Logistics & Quick Commerce ---
    "Supply Chain Management": ("supply chain management", "scm", "supply chain"),
    "SAP MM": ("sap mm", "materials management"), "WMS": ("wms", "warehouse management system"),
    "Dark Store Operations": ("dark store", "dark stores", "micro-fulfillment"),
    "Last Mile Delivery": ("last mile delivery", "last-mile", "rider operations"),
    "Fleet Management": ("fleet management", "fleet operations", "dispatch management"),
    "Demand Forecasting": ("demand forecasting", "inventory replenishment", "inventory control"),
    "Vendor Management": ("vendor management", "procurement", "sourcing"),
    "Modern Trade": ("modern trade", "key account management"),
    "General Trade": ("general trade", "channel sales", "distribution management"),
    # --- AI Governance & Compliance ---
    "AI Governance": ("ai governance", "ai policy", "ai compliance"),
    "Responsible AI": ("responsible ai", "ai ethics", "trustworthy ai"),
    "EU AI Act": ("eu ai act", "ai regulatory compliance"),
    "Model Risk Management": ("model risk management", "mrm", "algorithmic bias"),
    "DPDP/GDPR": ("dpdp", "dpdp act", "gdpr", "data privacy"),
    # --- Human Resources ---
    "HRBP": ("hrbp", "hr business partner"), "Talent Acquisition": ("talent acquisition", "headhunting"),
    "HRIS": ("hris", "workday hcm", "darwinbox", "keka hrms"), "SHRM/CIPD": ("shrm", "cipd"),
    "Payroll Compliance": ("payroll", "provident fund", "gratuity", "labor laws", "labour laws"),
}
_SKILL_RES = {
    name: re.compile(r"(?<![\w+#.])(?:" + "|".join(alts) + r")(?![\w+#]|\.\w)", re.I) for name, alts in _SKILLS.items()
}
# Names that are also everyday English words ("express interest", "a swift reply", "go to market", "spring
# cleaning", "node", "rest", "spark of joy"). They count ONLY when they stand alone in a list ("Skills: Python,
# Express, Go"), never inside a sentence, so a skill is never read into ordinary prose.
_SKILLS_LISTED = {
    "Express": "Express", "Rust": "Rust", "Swift": "Swift", "Spring Boot": "Spring", "Node.js": "Node",
    "Spark": "Spark", "REST APIs": "REST", "Machine Learning": "ML", "Go": "Go",
    "GST": "GST", "TDS": "TDS", "CBR Testing": "CBR", "BIM": "BIM", "WMS": "WMS", "OEE": "OEE",
    "EHS": "EHS", "PLC/SCADA": "PLC", "CNC": "CNC", "CAPA": "CAPA", "HRBP": "HRBP", "HRIS": "HRIS",
}
_SKILL_LISTED_RES = {
    name: re.compile(r"(?:^|[,;|/•·(:])[ \t]*" + re.escape(word) + r"[ \t]*(?=[,;|/•·)]|$)", re.M)
    for name, word in _SKILLS_LISTED.items()
}

# Public aliases: the tailoring package reads claims against the same vocabulary.
SKILL_VOCABULARY = _SKILLS
SKILL_PATTERNS = _SKILL_RES
SKILL_LISTED_PATTERNS = _SKILL_LISTED_RES

_TITLES = (
    "Software Engineer", "Software Developer", "Backend Engineer", "Backend Developer", "Frontend Engineer",
    "Frontend Developer", "Full Stack Engineer", "Full Stack Developer", "Fullstack Developer", "Data Engineer",
    "Data Scientist", "Data Analyst", "Machine Learning Engineer", "ML Engineer", "AI Engineer", "DevOps Engineer",
    "Site Reliability Engineer", "Cloud Engineer", "Platform Engineer", "QA Engineer", "Test Engineer", "SDET",
    "Product Manager", "Product Designer", "UI/UX Designer", "UX Designer", "Mobile Developer", "Android Developer",
    "iOS Developer", "Security Engineer", "Engineering Manager", "Solutions Architect", "Business Analyst",
    "Project Manager", "Technical Writer", "Embedded Engineer",
    # Non-Tech Titles
    "Chartered Accountant", "Internal Auditor", "Statutory Auditor", "Tax Consultant", "Financial Controller",
    "FP&A Manager", "Finance Manager", "Credit Analyst", "Relationship Manager", "Branch Manager", "Wealth Manager",
    "Civil Engineer", "Site Engineer", "Geotechnical Engineer", "Materials Testing Engineer", "Soil Testing Specialist",
    "Quality Control Engineer", "Quality Assurance Engineer", "QA/QC Engineer", "Safety Officer", "Billing Engineer",
    "Quantity Surveyor", "Structural Engineer", "Plant Manager", "Production Manager", "Operations Manager",
    "Process Engineer", "Maintenance Engineer", "Supply Chain Manager", "Dark Store Manager", "Logistics Manager",
    "Fleet Manager", "Area Sales Manager", "Territory Manager", "Key Account Manager", "Category Manager",
    "Brand Manager", "HR Manager", "HR Business Partner", "Talent Acquisition Specialist", "AI Governance Manager",
    "AI Risk Specialist",
)
_TITLE_RES = [(t, re.compile(r"(?<![\w])(?:(?:senior|sr\.?|lead|staff|principal|junior|jr\.?|associate)\s+)?"
                             + re.escape(t).replace("\\ ", r"[\s-]+") + r"(?![\w])", re.I)) for t in _TITLES]

_PLACES = (
    ("Bengaluru", ("bengaluru", "bangalore")), ("Mumbai", ("mumbai",)), ("Delhi", ("new delhi", "delhi")),
    ("Gurugram", ("gurugram", "gurgaon")), ("Noida", ("noida",)), ("Pune", ("pune",)), ("Hyderabad", ("hyderabad",)),
    ("Chennai", ("chennai",)), ("Kolkata", ("kolkata",)), ("Ahmedabad", ("ahmedabad",)), ("Jaipur", ("jaipur",)),
    ("India", ("india",)), ("Remote", ("remote",)), ("United States", ("united states", "usa")),
    ("United Kingdom", ("united kingdom", "uk")), ("London", ("london",)), ("Berlin", ("berlin",)),
    ("Singapore", ("singapore",)), ("Dubai", ("dubai",)), ("Toronto", ("toronto",)), ("San Francisco", ("san francisco",)),
    ("New York", ("new york",)),
)

_YEARS_RES = (
    re.compile(r"(\d{1,2}(?:\.\d)?)\s*\+?\s*(?:years?|yrs?)\b[^.\n]{0,40}?\bexperience", re.I),
    re.compile(r"\bexperience\b[^.\n]{0,25}?(\d{1,2}(?:\.\d)?)\s*\+?\s*(?:years?|yrs?)\b", re.I),
)


# ── parsing ──────────────────────────────────────────────────────────────────

def parse_resume(text: str) -> dict[str, Any]:
    """Suggested profile fields from resume text. Only what the text literally says."""
    skills = [name for name, rx in _SKILL_RES.items() if rx.search(text)]
    skills += [name for name, rx in _SKILL_LISTED_RES.items() if name not in skills and rx.search(text)]

    roles: list[tuple[int, str]] = []
    for title, rx in _TITLE_RES:
        m = rx.search(text)
        if m and title not in {t for _, t in roles}:
            roles.append((m.start(), title))
    target_roles = [t for _, t in sorted(roles)][:MAX_ROLES]          # in the order they appear (usually newest first)

    years = None
    for rx in _YEARS_RES:
        vals = [float(m.group(1)) for m in rx.finditer(text)]
        vals = [v for v in vals if 0 < v <= 50]
        if vals:
            years = max(vals)
            break

    header = "\n".join(text.strip().splitlines()[:25]).lower()
    found: list[tuple[int, str]] = []          # places only count in the header block (the contact line)
    for name, alts in _PLACES:
        hits = [m.start() for alt in alts if (m := re.search(rf"\b{re.escape(alt)}\b", header))]
        if hits:
            found.append((min(hits), name))
    locations = [name for _, name in sorted(found)]

    notes = [f"Found {len(skills)} skill{'s' if len(skills) != 1 else ''} mentioned in your resume."]
    if years is None:
        notes.append("Your resume doesn't state total years of experience, so that field is left blank for you to fill in.")
    if not target_roles:
        notes.append("No recognised job titles found, so add your target roles yourself.")
    return {
        "skills": skills[:MAX_SKILLS],
        "targetRoles": target_roles,
        "yearsOfExperience": years,
        "locations": locations[:MAX_LOCATIONS],
        "notes": notes,
    }
