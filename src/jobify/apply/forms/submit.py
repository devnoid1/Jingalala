"""Send one approved application: re-read the form, fill the approved values, click submit once.

Called only by the worker task for a draft the candidate approved (``drafts.request_submit``).
The order of checks is the safety story:

1. The form is read again and its ``signature`` must equal the one the candidate approved. Any
   change (a new question, other options) stops here with ``changed``: nothing is sent and the
   draft goes back for review.
2. Every approved value is filled and read back. One field that does not hold its value stops
   here with ``failed``: nothing is sent.
3. Write requests stay blocked until the single click on the form's own submit button. There is
   no retry: whatever happens after the click, the click is never repeated.
4. A receipt is the confirmation page (thank-you text or a confirmation URL). Without one the
   result is ``unverified``: the application may or may not have arrived, the credits are
   restored, and the candidate is told to check the employer's email before trying again.
"""

from __future__ import annotations

import contextlib
import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from . import portals
from .dry_run import SAFE_METHODS, _fill_one, _same, _start_browser
from .fields import FormField, signature
from .reader import READ_SCRIPT, listbox_options, parse

RECEIPT_TEXT = re.compile(
    r"thank(s| you)[^.\n]{0,40}(appl(y|ying|ication)|submitting)"
    r"|application (was |has been )?(received|submitted|sent|complete)"
    r"|we('ve| have) (received|got) your application"
    r"|successfully (submitted|applied)",
    re.I,
)
CONFIRMATION = re.compile(
    r"(?:thank you|thanks) for (?:applying(?: to [^.!?]+)?|(?:submitting )?your application)"
    r"|(?:your )?application (?:(?:was|has been) )?(?:successfully )?(?:received|submitted)(?: successfully)?"
    r"|we(?:['’]ve| have) received your application"
    r"|you (?:have )?successfully (?:applied|submitted your application)",
    re.I,
)
PROOF_MAX_BYTES = 400_000                   # a bigger screenshot is dropped; the page text is still kept
PROOF_TEXT_CHARS = 2000
SUBMIT_BUTTONS = ("button[type=submit]", "input[type=submit]",
                  "button:has-text('Submit Application')", "button:has-text('Submit application')",
                  "button:has-text('Submit')")


@dataclass
class Outcome:
    status: str                              # submitted | unverified | changed | failed
    detail: str = ""
    receipt: dict = field(default_factory=dict)
    clicked: bool = False                    # True once the submit button was pressed (never pressed twice)
    proof: dict = field(default_factory=dict)  # {"image": JPEG bytes or None, "text": the page's text}: after the click only


def capture_proof(page) -> dict:
    """The visible page as a small JPEG and its first text, for the candidate's record. Never raises."""
    image, text = None, ""
    with contextlib.suppress(Exception):
        image = page.screenshot(type="jpeg", quality=55, full_page=False, timeout=5000)
        if image and len(image) > PROOF_MAX_BYTES:
            image = None
    with contextlib.suppress(Exception):
        text = (page.inner_text("body", timeout=3000) or "")[:PROOF_TEXT_CHARS]
    return {"image": image, "text": text} if (image or text) else {}


def _submit_button(page, root: str):
    form = page.locator(root).first
    for sel in SUBMIT_BUTTONS:
        loc = form.locator(sel)
        if loc.count():
            return loc.first
    return None


def _receipt(page, before_url: str, prior_text: str = "") -> dict | None:
    text = ""
    with contextlib.suppress(Exception):
        text = page.inner_text("body", timeout=3000)
    before, after = urlsplit(before_url), urlsplit(page.url)
    if before.netloc != after.netloc or before.scheme != after.scheme:
        return None
    for line in text.splitlines():
        if confirmation := confirmation_line(line, prior_text):
            return {"url": after._replace(query="", fragment="").geturl(), "text": confirmation}
    return None


def confirmation_line(text: str, before: str) -> str | None:
    normalized = " ".join(text.split())
    line = re.split(r"(?<=[.!])\s+", normalized, maxsplit=1)[0]
    phrase = line.rstrip(".! ")
    if (len(line) <= 200 and CONFIRMATION.fullmatch(phrase)
            and phrase.casefold() not in " ".join(before.split()).casefold()):
        return line
    return None


def _fill_approved(page, fields: list[FormField], approved: list[dict]) -> str:
    """Fill every approved value and read it back; the first problem, or "" when all hold."""
    for f, item in zip(fields, approved, strict=True):
        value = item.get("value")
        if value in (None, ""):
            if f.required:
                return f"'{f.label}' has no approved answer."
            continue
        if not _same(f.kind, value, _fill_one(page, f, value)):
            return f"'{f.label}' did not keep its value."
    return ""


def _await_receipt(page, before_url: str, wait_ms: int, prior_text: str = "") -> dict | None:
    while wait_ms > 0:
        page.wait_for_timeout(1000)
        wait_ms -= 1000
        got = _receipt(page, before_url, prior_text)
        if got:
            return got
    return None


class PostingRedirectError(ValueError):
    pass


def _check_destination(url, page):
    portal = portals.detect(url)
    if portal in portals.SUBMITTABLE and not portals.same_hosted_posting(url, page.url):
        raise PostingRedirectError("The employer redirected to a different posting.")
    if problem := portals.form_problem(page, portal):
        raise PostingRedirectError(problem)


def _open_form(context, url, timeout_ms):
    page = context.new_page()
    response = page.goto(portals.form_url(url), wait_until="domcontentloaded", timeout=timeout_ms)
    if response and response.status >= 400:
        raise PostingRedirectError(portals.CLOSED if response.status in (404, 410) else "The employer could not load the form.")
    with contextlib.suppress(Exception):
        page.wait_for_load_state("networkidle", timeout=10000)
    _check_destination(url, page)
    return page


def send(url: str, approved: list[dict], approved_signature: str, *, timeout_ms: int = 30000,
         browser=None, receipt_wait_ms: int = 20000, authorize=None, bind_signature=None) -> Outcome:
    """Submit ``approved`` (the draft's field list with values) to the form at ``url``, at most once."""
    portal = portals.detect(url)
    own = None
    if browser is None:
        own, browser = _start_browser()
    context = browser.new_context(service_workers="block", viewport={"width": 1280, "height": 1800})
    gate = {"blocking": False}
    attempted = False

    def guard(route):
        if gate["blocking"] and route.request.method not in SAFE_METHODS:
            return route.abort("blockedbyclient")
        return route.continue_()

    try:
        context.route("**/*", guard)
        page = _open_form(context, url, timeout_ms)
        root = portals.FORM_ROOT.get(portal or "", "form")
        fields: list[FormField] = parse(page.evaluate(READ_SCRIPT, root))
        listbox_options(page, fields)
        current_signature = signature(fields)
        if bind_signature is not None:
            current_signature = bind_signature(current_signature)
        if not fields or current_signature != approved_signature or len(fields) != len(approved):
            return Outcome("changed", "The employer's form changed since you approved it.")
        gate["blocking"] = True
        if authorize and portal in portals.SUBMITTABLE:
            authorize()
        problem = _fill_approved(page, fields, approved)
        button = None if problem else _submit_button(page, root)
        if problem or button is None:
            return Outcome("failed", problem or "No submit button was found on the form.")
        before = page.url
        prior_text = page.inner_text("body", timeout=3000)
        if authorize:
            authorize()
        _check_destination(url, page)
        attempted = True
        gate["blocking"] = False                       # the one moment a write may leave the page
        button.click(timeout=5000)
        got = _await_receipt(page, before, receipt_wait_ms, prior_text)
        proof = capture_proof(page)
        return (Outcome("submitted", receipt=got, clicked=True, proof=proof) if got else
                Outcome("unverified", "The form was sent but no confirmation page appeared.", clicked=True, proof=proof))
    except PostingRedirectError as exc:
        return Outcome("changed", str(exc))
    except Exception as exc:                           # the outcome carries the error
        if attempted:
            return Outcome("unverified", "The submit action was interrupted. Check the employer inbox.", clicked=True)
        return Outcome("failed", f"{type(exc).__name__}: {str(exc)[:200]}")
    finally:
        context.close()
        if own is not None:
            browser.close()
            own.stop()
