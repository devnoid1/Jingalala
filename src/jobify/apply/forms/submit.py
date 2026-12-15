"""Send one approved application: re-read the form, fill the approved values, click submit once.

Called only by the worker task for a draft the candidate approved (``drafts.request_submit``).
The order of checks is the safety story:

1. The form is read again and its ``signature`` must equal the one the candidate approved. Any
   change (a new question, other options) stops here with ``changed``: nothing is sent and the
   draft goes back for review.
2. Every approved value is filled and read back. One field that does not hold its value stops
   here with ``failed``: nothing is sent.
3. Only an authorized profile PDF may be staged while filling. Submission remains blocked
   until the single click on the form's own submit button. That click is never retried.
4. Only an explicit per-send provider can complete a Greenhouse application email step, once.
   The default never reads a mailbox. A code is never stored in the draft.
5. A receipt is the confirmation page (thank-you text or a confirmation URL). Without one the
   result is ``unverified``: the application may or may not have arrived, the credits are
   restored, and the candidate is told to check the employer's email before trying again.
"""

from __future__ import annotations

import contextlib
import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from . import portals
from .dry_run import SAFE_METHODS, _fill_one, _same, _start_browser, wait_for_application
from .fields import FormField, signature
from .reader import READ_SCRIPT, listbox_options, parse
from .upload import ResumeUpload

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
        body = page.inner_text("body", timeout=3000) or ""
        text = body[:PROOF_TEXT_CHARS]
        if len(body) > PROOF_TEXT_CHARS:
            # Long job descriptions on hosted boards can bury the form's validation message.
            start = PROOF_TEXT_CHARS // 4
            text = body[:start] + "\n...\n" + body[-(PROOF_TEXT_CHARS - start - 5):]
    return {"image": image, "text": text} if (image or text) else {}


def _submit_button(page, root: str):
    form = page.locator(root).first
    # Some sites default every button to type=submit, including upload widgets.
    explicit = form.get_by_role("button", name=re.compile(r"^submit (my |your )?application$", re.I))
    if explicit.count():
        return explicit.first if explicit.count() == 1 else None
    for sel in SUBMIT_BUTTONS:
        # Lever has a hidden submit control ahead of the real application button.
        # Do not click hidden controls or guess between multiple visible destinations.
        loc = form.locator(f"{sel}:visible")
        if loc.count() > 1:
            return None
        if loc.count():
            return loc.first
    return None


def _actionable_button(page, root, problem):
    if problem:
        return None, problem
    button = _submit_button(page, root)
    if button is None:
        return None, "No unique submit button was found on the form."
    try:
        button.click(trial=True, timeout=5000)
    except Exception:
        return None, "The submit button was unavailable. Nothing was sent."
    return button, ""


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
    # Some hosted boards acknowledge an application with two sentences and a spelling error.
    # A generic thank-you or a description of the review process alone is insufficient.
    if (re.fullmatch(r"Thank you for your? interest in joining our team[.!] We will review your application "
                     r"as soon as possible and get back to you with an update[.!]?", normalized, re.I)
            and "we will review your application" not in " ".join(before.split()).casefold()):
        return normalized
    line = re.split(r"(?<=[.!])\s+", normalized, maxsplit=1)[0]
    phrase = line.rstrip(".! ")
    if (len(line) <= 200 and CONFIRMATION.fullmatch(phrase)
            and phrase.casefold() not in " ".join(before.split()).casefold()):
        return line
    return None


def _fill_approved(page, fields: list[FormField], approved: list[dict], upload=None) -> str:
    """Fill every approved value and read it back; the first problem, or "" when all hold."""
    for f, item in zip(fields, approved, strict=True):
        value = item.get("value")
        if value in (None, ""):
            if f.required:
                return f"'{f.label}' has no approved answer."
            continue
        staging = upload is not None and f.kind == "file" and item.get("source") == "profile:resume"
        if staging:
            upload.begin(value)
        retained = _fill_one(page, f, value)
        if staging and not upload.finish(page):
            return "The employer could not verify the resume upload. The application was not submitted."
        if not _same(f.kind, value, retained):
            return f"'{f.label}' did not keep its value."
    return ""


def _check_text_values(page, fields, approved) -> str:
    """Uploads and dependent questions can reset earlier controls on a reactive form.
    Restore only a blank, previously filled control. Refuse conflicting values or a second reset.
    """
    for check in range(2):
        values = page.evaluate("""() => Object.fromEntries(
          [...document.querySelectorAll('input[data-jg-ref], textarea[data-jg-ref]')]
            .filter(el => !el.disabled && el.getClientRects().length)
            .map(el => [el.dataset.jgRef, el.value]))""")
        restored = False
        for control, item in zip(fields, approved, strict=True):
            value = item.get("value")
            if not value or control.kind not in ("text", "email", "tel", "number", "url", "textarea", "date"):
                continue
            got = values.get(control.ref)
            if got is not None and _same(control.kind, value, got):
                continue
            if check or got != "" or not _same(control.kind, value, _fill_one(page, control, value)):
                return f"'{control.label}' changed before submission. Nothing was sent."
            restored = True
        if not restored:
            return ""
        page.wait_for_timeout(300)
    return ""


def _await_receipt(page, before_url: str, wait_ms: int, prior_text: str = "", *, stop_for_code=False) -> dict | None:
    # A pending verification cannot issue a receipt until the code is entered. Let the handoff
    # start immediately, while still giving a submitted form the entire confirmation window.
    elapsed = 0
    while elapsed < wait_ms:
        delay = min(250 if elapsed < 2000 else 1000, wait_ms - elapsed)
        page.wait_for_timeout(delay)
        elapsed += delay
        got = _receipt(page, before_url, prior_text)
        if got:
            return got
        if stop_for_code and page.locator('input[maxlength="1"]:visible, input[maxlength="8"]:visible').count():
            with contextlib.suppress(Exception):
                if _application_verification(page.inner_text("body", timeout=1000)):
                    return None
    return None


def _application_verification(text: str) -> bool:
    body = " ".join(text.casefold().split())
    return ("a verification code was sent to" in body
            and "to submit your application, enter the 8-character code" in body
            and "security code" in body)


def _enter_application_code(page, value: str) -> bool:
    """Enter a candidate-provided Greenhouse application code. Refuse partial or ambiguous fields."""
    box = page.get_by_label(re.compile("^Security code", re.I))
    if (not re.fullmatch(r"[a-zA-Z0-9]{8}", value) or box.count() != 1
            or not box.is_editable() or box.input_value()):
        return False
    if box.evaluate("el => el.maxLength") == 1:
        boxes = page.locator('input[maxlength="1"]:visible')
        if boxes.count() != len(value) or not box.evaluate("""el => el === Array.from(
            document.querySelectorAll('input')).filter(e => e.maxLength === 1 && e.getClientRects().length)[0]"""):
            return False
        for i, char in enumerate(value):
            bit = boxes.nth(i)
            if not bit.is_editable() or bit.input_value():
                return False
            bit.press_sequentially(char, delay=60, timeout=1500)
        return boxes.evaluate_all("els => els.map(e => e.value).join('')") == value
    if box.evaluate("el => el.maxLength") != len(value):
        return False
    box.fill(value, timeout=4000)
    return box.input_value() == value


def _pending_code(page, url: str, email: str) -> bool:
    if urlsplit(page.url).scheme != "https" or urlsplit(url).scheme != "https" or urlsplit(page.url).netloc != urlsplit(url).netloc:
        return False
    if not email or portals.detect(url) != "greenhouse" or not portals.same_hosted_posting(url, page.url):
        return False
    text = " ".join(page.inner_text("body", timeout=3000).split())
    recipient = re.search(r"A verification code was sent to (\S+)", text)
    if not _application_verification(text) or not recipient or recipient[1].rstrip(".") != email:
        return False
    return not (page.locator("input[type=password]:visible").count()
                or page.locator('iframe[src*="captcha"]:visible').evaluate_all(
                    "els => els.some(el => !el.closest('.grecaptcha-badge'))"))


def _confirm_application(page, url, before, prior_text, email, provider, wait_ms, authorize):
    """Optional per-send handoff. Provider receives the exact job URL and recipient for a fresh match.

    Never retry a code or save a screenshot after entering it. No login or challenge handler.
    """
    if not _pending_code(page, url, email):
        return None
    code = provider(url, email)
    if not code:
        return None
    authorize()  # The candidate may have revoked consent while the browser waited.
    if not _pending_code(page, url, email) or not _enter_application_code(page, code):
        return None
    button = page.get_by_role("button", name=re.compile("^Submit application$", re.I))
    if button.count() != 1 or not button.is_enabled() or not _pending_code(page, url, email):
        return None
    authorize()
    if not _pending_code(page, url, email):
        return None
    button.click(timeout=5000)
    return _await_receipt(page, before, wait_ms, prior_text)


def _uncertain_reason(page, proof):
    """Never turn a missing receipt into a retry, even if a validation message is visible."""
    if _application_verification(proof.get("text") or ""):
        return "The employer requested an email code before submission. No application receipt was found."
    if "failed to upload" in (proof.get("text") or "").lower():
        return "The site reported an upload error. Check with the employer before trying again."
    with contextlib.suppress(Exception):
        if page.locator('[aria-invalid="true"]:visible, input:invalid:visible').count():
            return "The form still shows a field error. Check with the employer before trying again."
    return "The employer did not confirm receipt. Check your email before trying again."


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
    wait_for_application(page, portals.detect(url), timeout_ms)
    _check_destination(url, page)
    return page


def _after_click(page, url, before, prior_text, fields, approved, receipt_wait_ms, application_code, authorize):
    """A second click is only allowed to confirm the existing application email step."""
    got = _await_receipt(page, before, receipt_wait_ms, prior_text,
                         stop_for_code=portals.detect(url) == "greenhouse")
    if not got and application_code and portals.detect(url) == "greenhouse":
        emails = [item["value"] for f, item in zip(fields, approved, strict=True)
                  if f.label.strip().casefold() == "email" and item.get("value")]
        if len(emails) == 1 and _pending_code(page, url, emails[0]):
            got = _confirm_application(page, url, before, prior_text, emails[0], application_code, receipt_wait_ms, authorize)
            if not got:
                return Outcome("unverified", "Email verification did not produce a receipt. Check your inbox.",
                               clicked=True)
            # A confirmation dialog can sit on top of the entered code. Keep only receipt text.
            return Outcome("submitted", receipt=got, clicked=True, proof={"text": got["text"]})
    proof = capture_proof(page)
    return (Outcome("submitted", receipt=got, clicked=True, proof=proof) if got else
            Outcome("unverified", _uncertain_reason(page, proof), clicked=True, proof=proof))


def send(url: str, approved: list[dict], approved_signature: str, *, timeout_ms: int = 30000,
         browser=None, receipt_wait_ms: int = 20000, authorize=None, bind_signature=None,
         application_code=None) -> Outcome:
    """Submit ``approved`` (the draft's field list with values) to the form at ``url``, at most once."""
    portal = portals.detect(url)
    own = None
    if browser is None:
        own, browser = _start_browser()
    context = browser.new_context(service_workers="block", viewport={"width": 1280, "height": 1800})
    gate = {"blocking": False}
    attempted = False
    upload = ResumeUpload(url) if authorize and portal in ("greenhouse", "lever", "ashby") else None
    if upload:
        context.on("response", upload.completed)

    def guard(route):
        if gate["blocking"] and route.request.method not in SAFE_METHODS:
            if upload and upload.allow(route.request):
                return route.continue_()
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
        problem = _fill_approved(page, fields, approved, upload)
        button, problem = _actionable_button(page, root, problem)
        if problem := problem or _check_text_values(page, fields, approved):
            return Outcome("failed", problem)
        before = page.url
        prior_text = page.inner_text("body", timeout=3000)
        if authorize:
            authorize()
        _check_destination(url, page)
        attempted = True
        gate["blocking"] = False                       # the one moment a write may leave the page
        button.click(timeout=5000)
        return _after_click(page, url, before, prior_text, fields, approved, receipt_wait_ms,
                            application_code if authorize else None, authorize)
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
