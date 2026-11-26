"""ATS Platform Detection and Career Page Discovery.

Identifies the underlying Applicant Tracking System (ATS) powering a company's
career portal (e.g. Workday, Taleo, SuccessFactors, iCIMS, Greenhouse, Lever,
Ashby, SmartRecruiters, BambooHR, Zoho Recruit, Darwinbox, Keka).

Used for crawling direct career pages of enterprise, FMCG, BFSI, manufacturing,
and construction employers without relying on commercial job board APIs.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urlparse


@dataclass(frozen=True, slots=True)
class ATSDetectionResult:
    platform: str
    confidence: float
    ats_slug: Optional[str] = None
    endpoint_url: Optional[str] = None
    is_direct_feed_available: bool = False


# Well-known ATS URL domain signatures and regex patterns
ATS_URL_SIGNATURES: dict[str, list[str]] = {
    "workday": [
        r"myworkdayjobs\.com",
        r"wd\d+\.myworkdayjobs\.com",
    ],
    "taleo": [
        r"taleo\.net",
        r"oraclecloud\.com/hcmUI/CandidateExperience",
    ],
    "successfactors": [
        r"successfactors\.com",
        r"jobs\.sap\.com",
        r"career\d+\.sapsf\.com",
    ],
    "icims": [
        r"icims\.com",
        r"careers-[a-zA-Z0-9-]+\.icims\.com",
    ],
    "greenhouse": [
        r"boards\.greenhouse\.io",
        r"boards-api\.greenhouse\.io",
    ],
    "lever": [
        r"jobs\.lever\.co",
        r"api\.lever\.co",
    ],
    "ashby": [
        r"jobs\.ashbyhq\.com",
        r"ashbyhq\.com",
    ],
    "smartrecruiters": [
        r"smartrecruiters\.com",
        r"jobs\.smartrecruiters\.com",
    ],
    "bamboohr": [
        r"[a-zA-Z0-9-]+\.bamboohr\.com/careers",
        r"[a-zA-Z0-9-]+\.bamboohr\.com/jobs",
    ],
    "zoho_recruit": [
        r"recruit\.zoho\.(com|in)",
        r"[a-zA-Z0-9-]+\.zohorecruit\.com",
    ],
    "freshteam": [
        r"[a-zA-Z0-9-]+\.freshteam\.com",
    ],
    "darwinbox": [
        r"[a-zA-Z0-9-]+\.darwinbox\.(in|com)",
    ],
    "keka": [
        r"[a-zA-Z0-9-]+\.keka\.com/careers",
    ],
    "rippling": [
        r"ats\.rippling\.com",
    ],
    "recruitee": [
        r"[a-zA-Z0-9-]+\.recruitee\.com",
    ],
    "teamtailor": [
        r"[a-zA-Z0-9-]+\.teamtailor\.com",
    ],
}

# HTML page body/script signatures when the portal is on a custom domain (e.g. careers.company.com)
ATS_HTML_SIGNATURES: dict[str, list[str]] = {
    "workday": [
        r"myworkdayjobs\.com",
        r"WorkdayJobApplication",
        r"workday-job-search",
    ],
    "taleo": [
        r"taleo\.net",
        r"TaleoConfig",
        r"oracle\.taleo",
    ],
    "successfactors": [
        r"successfactors\.com",
        r"sapsf\.com",
        r"sap-career-site",
    ],
    "icims": [
        r"icims\.com",
        r"iCIMS\.JobSearch",
    ],
    "greenhouse": [
        r"boards\.greenhouse\.io",
        r"grnh\.se",
        r"gh_jid",
    ],
    "lever": [
        r"jobs\.lever\.co",
        r"lever-analytics",
    ],
    "ashby": [
        r"jobs\.ashbyhq\.com",
        r"ashby-job-board",
    ],
    "smartrecruiters": [
        r"smartrecruiters\.com",
        r"st-apply",
    ],
    "zoho_recruit": [
        r"recruit\.zoho",
        r"zohorecruit",
    ],
    "darwinbox": [
        r"darwinbox",
    ],
}


def detect_ats_from_url(url: str) -> ATSDetectionResult:
    """Analyze a URL string to determine if it points directly to a known ATS platform."""
    if not url:
        return ATSDetectionResult(platform="custom", confidence=0.0)

    parsed = urlparse(url)
    full_target = f"{parsed.netloc}{parsed.path}".lower()

    for platform, patterns in ATS_URL_SIGNATURES.items():
        for pat in patterns:
            if re.search(pat, full_target, re.IGNORECASE):
                slug = _extract_slug(platform, url, parsed)
                has_api = platform in {"greenhouse", "lever", "ashby", "smartrecruiters", "workday", "taleo", "successfactors"}
                return ATSDetectionResult(
                    platform=platform,
                    confidence=0.95,
                    ats_slug=slug,
                    endpoint_url=url,
                    is_direct_feed_available=has_api,
                )

    return ATSDetectionResult(platform="custom", confidence=0.0)


def detect_ats_from_html(html_content: str, current_url: str = "") -> ATSDetectionResult:
    """Inspect page HTML content for embedded ATS scripts, iframes, or tracking tags."""
    if not html_content:
        return detect_ats_from_url(current_url)

    url_result = detect_ats_from_url(current_url)
    if url_result.confidence >= 0.9:
        return url_result

    for platform, patterns in ATS_HTML_SIGNATURES.items():
        for pat in patterns:
            if re.search(pat, html_content, re.IGNORECASE):
                has_api = platform in {"greenhouse", "lever", "ashby", "smartrecruiters", "workday"}
                return ATSDetectionResult(
                    platform=platform,
                    confidence=0.85,
                    endpoint_url=current_url or None,
                    is_direct_feed_available=has_api,
                )

    return ATSDetectionResult(platform="custom", confidence=0.2, endpoint_url=current_url or None)


def _extract_slug(platform: str, url: str, parsed) -> Optional[str]:
    """Helper to extract organization slug from well-known ATS URL structures."""
    path = parsed.path.strip("/").split("/")
    netloc = parsed.netloc.lower()

    if platform == "greenhouse" and len(path) >= 1:
        return path[0]
    elif platform == "lever" and len(path) >= 1:
        return path[0]
    elif platform == "ashby" and len(path) >= 1:
        return path[0]
    elif platform == "smartrecruiters" and len(path) >= 1:
        return path[0]
    elif platform == "workday":
        # pattern: tenant.wdN.myworkdayjobs.com/site
        parts = netloc.split(".")
        if len(parts) >= 4 and "myworkdayjobs" in parts[2]:
            tenant = parts[0]
            site = path[0] if path and path[0] else "External"
            return f"{tenant}|{site}"
    elif platform == "bamboohr":
        # pattern: company.bamboohr.com
        parts = netloc.split(".")
        if len(parts) >= 3 and parts[1] == "bamboohr":
            return parts[0]
    return None


STANDARD_CAREER_PATHS = [
    "/careers",
    "/jobs",
    "/career",
    "/work-with-us",
    "/join-us",
    "/current-openings",
    "/vacancies",
]


def candidate_career_urls(domain: str) -> list[str]:
    """Generate the standard canonical career URLs for probing a company domain."""
    clean_domain = domain.strip().lower()
    if clean_domain.startswith("www."):
        clean_domain = clean_domain[4:]
    if clean_domain.startswith("http://") or clean_domain.startswith("https://"):
        clean_domain = urlparse(clean_domain).netloc

    candidates = [
        f"https://www.{clean_domain}{path}" for path in STANDARD_CAREER_PATHS
    ]
    candidates.insert(1, f"https://careers.{clean_domain}")
    candidates.insert(2, f"https://jobs.{clean_domain}")
    return candidates
