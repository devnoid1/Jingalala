"""Infer a job function and level from a job title, for filtering saved Network contacts.

This is an inference from the words in a title, never a claim: "Engineering Manager at Acme" says what the person
called themselves; "Engineering · Manager" is our reading of it, and the page labels it that way. The function names and
tiers follow the role taxonomy in `src/contact_intelligence/role_hierarchy.py` (founder / executive / VP / director /
manager / individual contributor, plus engineering, data, product, design, sales and so on), kept here as a small pure
module because the Network feature may not import that legacy package. Words are matched whole, so "AI" never matches
"chair" and "PM" never matches "upm".
"""

import re

FUNCTIONS = ("engineering", "data", "product", "design", "sales", "marketing", "people", "finance", "operations",
             "support", "legal", "research")
LEVELS = ("founder", "executive", "vp", "director", "manager", "senior", "individual", "entry")

FUNCTION_LABELS = {"engineering": "Engineering", "data": "Data and AI", "product": "Product", "design": "Design",
                   "sales": "Sales", "marketing": "Marketing", "people": "People and recruiting", "finance": "Finance",
                   "operations": "Operations", "support": "Customer support", "legal": "Legal", "research": "Research"}
LEVEL_LABELS = {"founder": "Founder", "executive": "Executive", "vp": "VP", "director": "Director or head",
                "manager": "Manager or lead", "senior": "Senior", "individual": "Individual contributor", "entry": "Entry level"}

# Most specific first: "data engineer" is data, "sales engineer" is sales, "product designer" is design.
_FUNCTION_WORDS: list[tuple[str, tuple[str, ...]]] = [
    ("data", ("data scientist", "data engineer", "data analyst", "machine learning", "ml", "ai", "analytics",
              "data science", "data", "scientist")),
    ("design", ("designer", "design", "ux", "ui", "user experience", "creative director", "illustrator")),
    ("sales", ("sales engineer", "account executive", "sales", "business development", "bdr", "sdr",
               "account manager", "partnerships")),
    ("people", ("recruiter", "recruiting", "talent", "talent acquisition", "human resources", "hr", "people",
                "people operations")),
    ("marketing", ("marketing", "growth", "brand", "content", "seo", "communications", "pr")),
    ("product", ("product manager", "product owner", "product", "pm", "program manager")),
    ("finance", ("finance", "financial", "accountant", "accounting", "controller", "cfo", "treasury", "fp&a")),
    ("legal", ("counsel", "lawyer", "attorney", "legal", "paralegal", "compliance")),
    ("support", ("customer success", "customer support", "support", "customer service", "solutions engineer")),
    ("research", ("researcher", "research", "phd", "professor")),
    ("engineering", ("engineer", "engineering", "developer", "software", "programmer", "devops", "sre", "architect",
                     "cto", "backend", "frontend", "full stack", "fullstack", "mobile", "ios", "android", "qa",
                     "security", "infrastructure", "platform")),
    ("operations", ("operations", "ops", "coo", "logistics", "supply chain", "chief of staff", "office manager")),
]

_LEVEL_WORDS: list[tuple[str, tuple[str, ...]]] = [
    ("founder", ("founder", "co-founder", "cofounder", "co founder")),
    ("executive", ("ceo", "cto", "cfo", "coo", "cmo", "cpo", "chief", "president", "managing director", "partner",
                   "owner")),
    ("vp", ("vp", "vice president", "svp", "evp", "avp")),
    ("director", ("director", "head of", "head")),
    ("manager", ("manager", "lead", "team lead", "tech lead", "supervisor")),
    ("senior", ("senior", "sr", "staff", "principal", "distinguished")),
    ("entry", ("intern", "internship", "trainee", "apprentice", "junior", "jr", "graduate", "associate", "entry level")),
]


def _has(text: str, phrase: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", text) is not None


def _words(title: str | None) -> str:
    return re.sub(r"[\s_/,|.()\-–—]+", " ", (title or "").casefold()).strip()


def infer(title: str | None) -> tuple[str | None, str | None]:
    """(function, level) inferred from a title, or None for each part the title does not show."""
    text = _words(title)
    if not text:
        return None, None
    function = next((name for name, phrases in _FUNCTION_WORDS if any(_has(text, p) for p in phrases)), None)
    leveled = text.replace("chief of staff", "staffrole")          # a chief of staff is not a C-suite title
    level = next((name for name, phrases in _LEVEL_WORDS if any(_has(leveled, p) for p in phrases)), None)
    if level is None and function is not None:
        level = "individual"
    return function, level
