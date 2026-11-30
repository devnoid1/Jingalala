"""Identify ATS-hosted job URLs without contacting the destination."""

from urllib.parse import urlsplit

_BOARD_HOSTS = {
    "boards.greenhouse.io": "greenhouse",
    "boards.eu.greenhouse.io": "greenhouse",
    "job-boards.greenhouse.io": "greenhouse",
    "job-boards.eu.greenhouse.io": "greenhouse",
    "jobs.lever.co": "lever",
    "jobs.eu.lever.co": "lever",
    "jobs.ashbyhq.com": "ashby",
    "jobs.smartrecruiters.com": "smartrecruiters",
    "careers.smartrecruiters.com": "smartrecruiters",
    "apply.workable.com": "workable",
}
_TENANT_DOMAINS = {
    "recruitee.com": "recruitee",
    "myworkdayjobs.com": "workday",
    "icims.com": "icims",
    "successfactors.com": "successfactors",
    "successfactors.eu": "successfactors",
}


def ats_type_for_url(url: str | None) -> str | None:
    """Recognize HTTPS employer boards by hostname, never by URL substring."""
    if not url:
        return None
    try:
        parsed = urlsplit(url)
        host = parsed.hostname
        if parsed.scheme != "https" or not host or parsed.username is not None or parsed.port not in (None, 443):
            return None
    except ValueError:
        return None

    if host in _BOARD_HOSTS:
        return _BOARD_HOSTS[host]
    return next((provider for domain, provider in _TENANT_DOMAINS.items() if host.endswith("." + domain)), None)
