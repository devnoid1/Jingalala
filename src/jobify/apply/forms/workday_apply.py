"""Apply on a Workday career site after the candidate's one approval: account, email check, every page, submit.

Called only by the worker (``runs.submit``) for a draft the candidate confirmed with one tap
(``drafts.start_workday``). No database access here: the login and the email check come in as plain
values and a callback, so the flow can be tested against fictional Workday-shaped pages.

The order is the safety story:

1. ``open_form`` clicks only "Apply" and "Apply Manually".
2. Account: with a login that is still ``new`` it creates the account (the candidate's Jingalala inbox
   address and a random password), then opens the verification link that ``wait_for_link`` finds in
   that inbox; with an existing login it signs in. An agreement box on the account page is ticked only
   when the candidate ticked that exact box for this application (``agreed``); otherwise it stops with
   ``needs``.
3. Each wizard page is read and filled from the candidate's own data and exact approved answers. A
   reworded-question guess is not used here (there is no per-page review to catch a wrong one). If any
   required question has no answer, or a single agreement box is not in ``agreed``, the run stops with
   ``needs`` **before** that page is saved, listing the page's questions for the candidate.
4. "Save and Continue" is pressed once per page; a Workday error on the page stops with ``failed``.
5. On the review page "Submit" is pressed once, never twice, and a confirmation page is looked for. No
   confirmation = ``unverified``.
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable
from dataclasses import asdict, dataclass, field

from src.core.application_questions import normalize_question

from . import portals, workday
from .dry_run import _fill_one, _same, _start_browser
from .fields import FieldResult, Fill, FormField
from .mapping import Candidate, choose
from .reader import READ_SCRIPT, listbox_options, parse
from .submit import _await_receipt, capture_proof

NEXT = "bottom-navigation-next-button"
ERROR_SCRIPT = r"""
() => [...document.querySelectorAll('[data-automation-id="errorMessage"], [role=alert]')]
  .filter((e) => e.offsetParent !== null).map((e) => e.innerText.trim()).filter(Boolean).join(" ")
"""


@dataclass
class Login:
    email: str
    password: str
    status: str = "new"                       # new | created | verified (``PortalAccount.status``)


@dataclass
class Result:
    status: str                               # submitted | unverified | needs | failed
    detail: str = ""
    receipt: dict = field(default_factory=dict)
    clicked: bool = False                     # True once the final Submit was pressed (never pressed twice)
    account: str = ""                         # the login's status after this run
    questions: list[dict] = field(default_factory=list)   # ``needs``: this page's questions (FieldResult dicts)
    proof: dict = field(default_factory=dict)             # the final page after Submit (``submit.capture_proof``)
    pages: int = 0                            # wizard pages saved


class Stop(Exception):  # noqa: N818  (control flow, not an error type)
    def __init__(self, result: Result):
        super().__init__(result.detail)
        self.result = result


FINGERPRINT = "() => location.href + '\\n' + (document.body ? document.body.innerText.slice(0, 4000) : '')"


def _settle(page) -> None:
    with contextlib.suppress(Exception):
        page.wait_for_load_state("networkidle", timeout=8000)


def _print(page) -> str:
    try:
        return page.evaluate(FINGERPRINT)
    except Exception:                                         # mid-navigation: the page is changing
        return ""


def _click_and_wait(page, automation_id: str, wait_ms: int = 15000) -> None:
    """Click a Workday button, then wait until the page shows something new (next step, or an error)."""
    before = _print(page)
    _id(page, automation_id).click(timeout=5000)
    while wait_ms > 0:
        page.wait_for_timeout(250)
        wait_ms -= 250
        now = _print(page)
        if now and now != before:
            break
    _settle(page)


def _id(page, automation_id: str):
    return page.locator(f'[data-automation-id="{automation_id}"]').first


def _has(page, automation_id: str) -> bool:
    return page.locator(f'[data-automation-id="{automation_id}"]').count() > 0


def _page_error(page) -> str:
    with contextlib.suppress(Exception):
        return (page.evaluate(ERROR_SCRIPT) or "")[:300]
    return ""


def _agreement_boxes(fields: list[FormField]) -> list[FormField]:
    return [f for f in fields if f.kind == "checkbox" and len(f.options) == 1]


def _as_result(f: FormField, fill: Fill, status: str, reason: str = "") -> dict:
    return asdict(FieldResult(label=f.label, kind=f.kind, required=f.required, status=status, source=fill.source,
                              value=fill.value, reason=reason or fill.reason, options=list(f.options)))


def _plan(fields: list[FormField], cand: Candidate, agreed: set[str]) -> tuple[list[tuple[FormField, Fill]], list[dict]]:
    """Choose every value on one page; also return the page as questions when something is missing."""
    plan, rows, missing = [], [], False
    for f in fields:
        if f.kind == "checkbox" and len(f.options) == 1:
            ok = normalize_question(f.label) in agreed
            fill = Fill(f.options[0] if ok else None, "candidate" if ok else "",
                        "" if ok else "agreement boxes are ticked only by you")
        else:
            fill = choose(f, cand, None)                       # no reworded guesses without a review
        if fill.value is not None and f.kind == "file" and not cand.resume_path:
            fill = Fill(None, fill.source, "no resume to attach")
        need = f.required and fill.value is None
        missing = missing or need
        plan.append((f, fill))
        rows.append(_as_result(f, fill, "ask" if need else ("filled" if fill.value is not None else "skipped")))
    return plan, (rows if missing else [])


def _fill_page(page, plan: list[tuple[FormField, Fill]]) -> str:
    """Fill the planned values and read each back; the first problem, or ""."""
    for f, fill in plan:
        if fill.value is None or f.kind == "unknown":
            continue
        try:
            got = _fill_one(page, f, fill.value)
        except Exception as exc:
            return f"'{f.label}' could not be filled ({type(exc).__name__})."
        if not _same(f.kind, fill.value, got):
            return f"'{f.label}' did not keep its value."
    return ""


def _read(page, root: str = "body") -> list[FormField]:
    fields = parse(page.evaluate(READ_SCRIPT, root))
    listbox_options(page, fields)
    return fields


# ── account ──────────────────────────────────────────────────────────────────────────────────────────────

def _create_account(page, login: Login, agreed: set[str], authorize) -> None:
    if not _has(page, "createAccountSubmitButton") and _has(page, "createAccountLink"):
        _id(page, "createAccountLink").click(timeout=5000)
        _settle(page)
    boxes = _agreement_boxes(_read(page))
    plan, questions = _plan(boxes, Candidate(), agreed)
    if any(fill.value is None for _, fill in plan):            # every agreement box here needs the candidate
        rows = questions or [_as_result(f, fill, "ask") for f, fill in plan]
        for r in rows:
            r["required"] = True
            r["status"] = "ask" if r["value"] is None else r["status"]
        raise Stop(Result("needs", "Workday's account page has an agreement for you to accept.", account=login.status,
                          questions=rows))
    _id(page, "email").fill(login.email, timeout=5000)
    _id(page, "password").fill(login.password, timeout=5000)
    _id(page, "verifyPassword").fill(login.password, timeout=5000)
    problem = _fill_page(page, plan)
    if problem:
        raise Stop(Result("failed", problem, account=login.status))
    authorize()
    _click_and_wait(page, "createAccountSubmitButton")
    error = _page_error(page)
    if error:
        raise Stop(Result("failed", f"Workday didn't create the account: {error}", account=login.status))
    login.status = "created"


def _verify(page, login: Login, wait_for_link: Callable[[], str | None] | None, url: str, authorize) -> None:
    link = wait_for_link() if wait_for_link else None
    if not link:
        raise Stop(Result("failed", "Workday's verification email didn't arrive in your Jingalala inbox in time. "
                                    "Nothing was submitted.", account=login.status))
    authorize()
    page.goto(link, wait_until="domcontentloaded")
    _settle(page)
    login.status = "verified"
    page.goto(url, wait_until="domcontentloaded")
    _settle(page)
    workday.open_form(page)


def _sign_in(page, login: Login) -> None:
    _id(page, "email").fill(login.email, timeout=5000)
    _id(page, "password").fill(login.password, timeout=5000)
    _click_and_wait(page, "signInSubmitButton")
    if workday.page_kind(page) in ("sign_in", "create_account"):
        error = _page_error(page) or "Workday didn't accept the saved login."
        raise Stop(Result("failed", error, account=login.status))


def _account(page, login: Login, agreed: set[str], wait_for_link, url: str, authorize) -> None:
    if login.status == "new":
        _create_account(page, login, agreed, authorize)
    if login.status == "created":
        _verify(page, login, wait_for_link, url, authorize)
    if workday.page_kind(page) in ("sign_in", "create_account"):
        authorize()
        _sign_in(page, login)


# ── the wizard ───────────────────────────────────────────────────────────────────────────────────────────

def _wizard_page(page, cand: Candidate, agreed: set[str], login: Login, saved: int, authorize, answers) -> None:
    fields = _read(page, portals.FORM_ROOT["workday"])
    plan, questions = _plan(fields, cand, agreed)
    if questions:
        raise Stop(Result("needs", "Workday asks a question Jingalala has no answer for.", account=login.status,
                          questions=questions, pages=saved))
    problem = _fill_page(page, plan)
    if problem:
        raise Stop(Result("failed", problem, account=login.status, pages=saved))
    for f, fill in plan:
        item = _as_result(f, fill, "filled" if fill.value else "skipped")
        if f.kind == "file" and fill.value:
            item["value"] = "resume"
        answers.append(item)
    before = [f.label for f in fields]
    authorize()
    _click_and_wait(page, NEXT)                               # "Save and Continue": saves this page to the employer
    error = _page_error(page)
    if error:
        raise Stop(Result("failed", f"Workday didn't accept a page: {error}", account=login.status, pages=saved))
    if workday.page_kind(page) == "wizard" and [f.label for f in _read(page, portals.FORM_ROOT["workday"])] == before:
        raise Stop(Result("failed", "Workday stayed on the same page after saving.", account=login.status, pages=saved))


def _submit(page, login: Login, saved: int, receipt_wait_ms: int) -> Result:
    before = page.url
    prior_text = page.inner_text("body", timeout=3000)
    try:                                                      # from here on it may have arrived: never "failed"
        _id(page, NEXT).click(timeout=5000)                   # the one final Submit
        got = _await_receipt(page, before, receipt_wait_ms, prior_text)
    except Exception:
        got = None
    proof = capture_proof(page)
    if got:
        return Result("submitted", receipt=got, clicked=True, account=login.status, pages=saved, proof=proof)
    return Result("unverified", "Workday took the application but no confirmation page appeared.", clicked=True,
                  account=login.status, pages=saved, proof=proof)


def apply(url: str, candidate: Candidate, login: Login, *, agreed: set[str] | None = None,
          wait_for_link: Callable[[], str | None] | None = None, browser=None, timeout_ms: int = 30000,
          max_pages: int = 10, receipt_wait_ms: int = 20000, authorize=lambda: None) -> Result:
    """Run the whole Workday application once. Never raises; never presses the final Submit twice."""
    agreed = {normalize_question(a) for a in (agreed or set())}
    own = None
    if browser is None:
        own, browser = _start_browser()
    context = browser.new_context(service_workers="block", viewport={"width": 1280, "height": 1800})
    saved = 0
    answers = []
    try:
        page = context.new_page()
        page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
        _settle(page)
        stage = workday.open_form(page)
        if stage in ("sign_in", "create_account"):
            _account(page, login, agreed, wait_for_link, url, authorize)
        for _ in range(max_pages):
            stage = workday.page_kind(page)
            if stage == "review":
                authorize()
                result = _submit(page, login, saved, receipt_wait_ms)
                result.receipt["answers"] = answers
                return result
            if stage != "wizard":
                return Result("failed", workday.STOP_REASON.get(stage, workday.STOP_REASON["unknown"]),
                              account=login.status, pages=saved)
            _wizard_page(page, candidate, agreed, login, saved, authorize, answers)
            saved += 1
        return Result("failed", "Workday's application had more pages than expected.", account=login.status, pages=saved)
    except Stop as stop:
        return stop.result
    except Exception as exc:
        return Result("failed", f"{type(exc).__name__}: {str(exc)[:200]}", account=login.status, pages=saved)
    finally:
        context.close()
        if own is not None:
            browser.close()
            own.stop()
