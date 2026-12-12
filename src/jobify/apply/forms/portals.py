"""Recognise the ATS behind a posting URL and find its application-form URL."""

import ipaddress
import re
from urllib.parse import parse_qs, urlparse

GREENHOUSE_HOSTS = ("boards.greenhouse.io", "job-boards.greenhouse.io", "job-boards.eu.greenhouse.io")


WORKDAY_SUFFIXES = (".myworkdayjobs.com", ".myworkdaysite.com")
SUBMITTABLE = ("greenhouse", "lever", "ashby", "jazzhr")     # single-page forms the worker can read and submit
ONE_TAP = ("workday",)                           # portals sent after one approval per job (drafts.start_workday)


def detect(url: str) -> str | None:
    """Return the supported portal for a public posting, or None for other sites."""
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
    if (re.fullmatch(r"[a-z0-9-]+\.applytojob\.com", host)
            and re.fullmatch(r"/apply/[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+)?/?", urlparse(url).path)):
        return "jazzhr"
    return "workday" if host.endswith(WORKDAY_SUFFIXES) else None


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
    "ashby": "body",
    "jazzhr": 'form:has(#resumator-email-value)',
    "workday": "[data-automation-id='applyFlowPage'], main, body",
}


def is_submit_text(text: str) -> bool:
    return bool(re.search(r"\b(submit|apply|send application)\b", text or "", re.I))


# Portals people paste that Jingalala cannot fill yet: (name, host suffixes). Used to say which one it is
# and to count requests, never to open the page. LinkedIn is listed so the answer is plain: apply there yourself.
KNOWN_UNSUPPORTED = {
    "smartrecruiters": ("SmartRecruiters", ("smartrecruiters.com",)),
    "workable": ("Workable", ("workable.com",)),
    "icims": ("iCIMS", ("icims.com",)),
    "taleo": ("Oracle Taleo", ("taleo.net",)),
    "oracle": ("Oracle Recruiting", ("oraclecloud.com",)),
    "successfactors": ("SAP SuccessFactors", ("successfactors.com", "successfactors.eu", "sapsf.com", "sapsf.eu")),
    "darwinbox": ("Darwinbox", ("darwinbox.in", "darwinbox.com")),
    "keka": ("Keka", ("keka.com",)),
    "zoho": ("Zoho Recruit", ("zohorecruit.com", "zohorecruit.in")),
    "naukri": ("Naukri", ("naukri.com",)),
    "linkedin": ("LinkedIn", ("linkedin.com",)),
    "indeed": ("Indeed", ("indeed.com",)),
}
NAMES = {"greenhouse": "Greenhouse", "lever": "Lever", "ashby": "Ashby", "jazzhr": "JazzHR", "workday": "Workday"}


def clean_link(url: str) -> str | None:
    """The pasted link as an https URL without credentials, fragment or odd port, or None when unusable."""
    url = (url or "").strip()
    if not url or len(url) > 2000 or any(c.isspace() for c in url):
        return None
    if "://" not in url:
        url = "https://" + url
    try:
        p = urlparse(url)
        port = p.port
    except ValueError:
        return None
    host = (p.hostname or "").lower()
    if p.scheme != "https" or not host or "." not in host or p.username or p.password or port not in (None, 443):
        return None
    return p._replace(netloc=host, fragment="").geturl()


def _host_is(host: str, suffix: str) -> bool:
    return host == suffix or host.endswith("." + suffix)


def unsupported_portal(url: str) -> str | None:
    host = (urlparse(url).hostname or "").lower()
    return next((key for key, (_, suffixes) in KNOWN_UNSUPPORTED.items() if any(_host_is(host, s) for s in suffixes)), None)


def employer_hint(url: str) -> str:
    """The employer's name as the posting URL spells it (board slug or Workday tenant), title-cased; "" if unknown."""
    p = urlparse(url)
    host, parts = (p.hostname or "").lower(), [x for x in p.path.split("/") if x]
    portal = detect(url)
    slug = ""
    if portal in ("greenhouse", "lever", "ashby") and parts:
        slug = parts[0]
    elif portal == "jazzhr":
        slug = host.split(".")[0]
    elif portal == "workday":
        slug = parts[1] if host.endswith(".myworkdaysite.com") and len(parts) > 1 and parts[0] == "recruiting" else host.split(".")[0]
    slug = re.sub(r"[^a-z0-9]+", " ", slug.lower()).strip()
    return slug.title() if slug and slug not in ("embed", "job", "jobs", "apply") else ""


def external_site(url: str) -> bool:
    """A public HTTPS employer URL. The worker also checks and pins the resolved IP before every request."""
    try:
        p = urlparse(url)
        host = (p.hostname or "").lower().rstrip(".")
        if (p.scheme != "https" or p.port not in (None, 443) or p.username is not None or p.password is not None
                or not re.fullmatch(r"[a-z0-9.-]+", host) or "." not in host or chr(92) in url
                or any(ord(c) < 33 for c in url)):
            return False
        if any(_host_is(host, part) for part in ("localhost", "local", "internal", "linkedin.com", "x.com",
                                                 "twitter.com", "google.com", "facebook.com")):
            return False
        try:
            ipaddress.ip_address(host)
        except ValueError:
            return not host.split(".")[-1].isdigit()
        return False
    except ValueError:
        return False


def application_portal(url: str, requested: bool) -> str | None:
    return detect(url) or ("employer" if requested and external_site(url) else None)


def same_hosted_posting(expected: str, landed: str) -> bool:
    """Check the browser's landing page before passing candidate data to a hosted form."""
    portal = detect(expected)
    return (portal in SUBMITTABLE and detect(landed) == portal and external_site(landed)
            and identity(expected) == identity(landed))


def identity(url: str) -> tuple[str, str]:
    """Compare board postings across tracking parameters, form links and Greenhouse host aliases."""
    parsed = urlparse(url or "")
    host = (parsed.hostname or "").lower()
    portal = detect(url or "")
    path = parsed.path.rstrip("/")
    if portal is None:
        return host, parsed.path + ("?" + parsed.query if parsed.query else "")
    if portal == "jazzhr":
        return host, "/apply/" + path.split("/")[2]
    if portal == "greenhouse":
        if host == "boards.greenhouse.io":
            host = "job-boards.greenhouse.io"
        board, _, job_id = path.strip("/").partition("/jobs/")
        if not job_id and "/" not in board:
            job_id = parse_qs(parsed.query).get("gh_jid", [""])[0]
        if job_id.isdecimal():
            return host, f"/{board}/jobs/{job_id}"
    if portal == "workday":
        path = re.sub(r"^/[a-z]{2}-[a-z]{2}/", "/", path.split("/apply/")[0], flags=re.I)
        site, marker, posting = path.partition("/job/")
        if marker and "_" in posting.rsplit("/", 1)[-1]:
            return host, f"{site}/job/{posting.rsplit('_', 1)[-1]}"
    return host, path.removesuffix("/apply").removesuffix("/application")


CLOSED = "This posting is no longer available. Choose another job."
VERIFY = "The employer requires a verification step. Finish on the employer’s website."


def form_problem(page, portal: str | None) -> str:
    """JazzHR needs a unique, same-site application form. Never submit a challenge or unrelated form."""
    if portal != "jazzhr":
        return ""
    root = page.locator(FORM_ROOT["jazzhr"])
    if root.count() != 1 or not root.evaluate("""form => {
        const target = new URL(form.action, location.href);
        return form.method.toLowerCase() === 'post' && target.origin === location.origin &&
            !target.username && !target.password && form.querySelector('#resumator-firstname-value') &&
            !form.querySelector('[formaction], [formmethod], input[type=password]') &&
            form.querySelectorAll('button[type=submit],input[type=submit]').length === 1;
    }"""):
        return "This employer’s application form could not be verified. Open the original posting."
    if page.locator('iframe[src*="captcha" i], [class*="captcha" i], [name*="captcha" i], .cf-turnstile').count():
        return VERIFY
    return ""
