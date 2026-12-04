"""Recognise the ATS behind a posting URL and find its application-form URL."""

import re
from urllib.parse import urlparse

GREENHOUSE_HOSTS = ("boards.greenhouse.io", "job-boards.greenhouse.io", "job-boards.eu.greenhouse.io")


WORKDAY_SUFFIXES = (".myworkdayjobs.com", ".myworkdaysite.com")
SUBMITTABLE = ("greenhouse", "lever", "ashby")     # portals with a reviewed draft (read, review, approve, send)
ONE_TAP = ("workday",)                           # portals sent after one approval per job (drafts.start_workday)


def detect(url: str) -> str | None:
    """'greenhouse' | 'lever' | 'ashby' | 'workday' | None for a public posting URL."""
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
    if host.endswith(WORKDAY_SUFFIXES):
        return "workday"
    return None


def form_url(url: str) -> str:
    """The page that holds the form. Lever and Ashby put it on a sub-path of the posting."""
    portal = detect(url)
    base = url.split("#", 1)[0].split("?", 1)[0].rstrip("/")
    if portal == "lever" and not base.endswith("/apply"):
        return base + "/apply"
    if portal == "ashby" and not base.endswith("/application"):
        return base + "/application"
    if portal == "workday" and "/apply" not in base:
        return base + "/apply/applyManually"     # skips the "Autofill with resume" choice
    return url


# Where the form sits on each portal's page; the whole document is the fallback.
FORM_ROOT = {
    "greenhouse": "form#application-form, form#application_form, #application form, form",
    "lever": "form#application-form, form.application-form, form",
    "ashby": "form, [class*='application-form'], main",
    "workday": "[data-automation-id='applyFlowPage'], main, body",
}


def is_submit_text(text: str) -> bool:
    return bool(re.search(r"\b(submit|apply|send application)\b", text or "", re.I))
