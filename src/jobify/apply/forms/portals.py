"""Recognise the ATS behind a posting URL and find its application-form URL."""

import re
from urllib.parse import urlparse

GREENHOUSE_HOSTS = ("boards.greenhouse.io", "job-boards.greenhouse.io", "job-boards.eu.greenhouse.io")


def detect(url: str) -> str | None:
    """'greenhouse' | 'lever' | 'ashby' | None for a public posting URL."""
    try:
        host = (urlparse(url).hostname or "").lower()
    except ValueError:
        return None
    if host in GREENHOUSE_HOSTS:
        return "greenhouse"
    if host in ("jobs.lever.co", "jobs.eu.lever.co"):
        return "lever"
    if host == "jobs.ashbyhq.com":
        return "ashby"
    return None


def form_url(url: str) -> str:
    """The page that holds the form. Lever and Ashby put it on a sub-path of the posting."""
    portal = detect(url)
    base = url.split("#", 1)[0].split("?", 1)[0].rstrip("/")
    if portal == "lever" and not base.endswith("/apply"):
        return base + "/apply"
    if portal == "ashby" and not base.endswith("/application"):
        return base + "/application"
    return url


# Where the form sits on each portal's page; the whole document is the fallback.
FORM_ROOT = {
    "greenhouse": "form#application-form, form#application_form, #application form, form",
    "lever": "form#application-form, form.application-form, form",
    "ashby": "form, [class*='application-form'], main",
}


def is_submit_text(text: str) -> bool:
    return bool(re.search(r"\b(submit|apply|send application)\b", text or "", re.I))
