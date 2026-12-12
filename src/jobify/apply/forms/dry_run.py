"""Open an application form in a headless browser, fill it, check it, and never submit.

Three independent locks keep a dry run from sending an application:

1. Every write request (any method but GET/HEAD/OPTIONS) is aborted from the moment the first
   field is filled. Writes before that cannot carry candidate data, and some portals (Ashby)
   need a POST just to load the form. Blocked requests are listed in the report.
2. Submit buttons are disabled and the document cancels every ``submit`` event.
3. The filler never clicks a button; it only types, selects and ticks.
"""

import contextlib
import os
import re
from pathlib import Path

from . import portals, workday
from .answers import AnswerMatcher
from .fields import FieldResult, FormField, Report, signature
from .mapping import Candidate, choose, match_option
from .reader import READ_SCRIPT, listbox_options, parse

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

LOCK_SCRIPT = r"""
() => {
  document.addEventListener("submit", (e) => { e.preventDefault(); e.stopImmediatePropagation(); }, true);
  for (const b of document.querySelectorAll("button, input[type=submit], input[type=button]")) {
    const t = (b.innerText || b.value || "").trim();
    if (b.type === "submit" || /\b(submit|apply|send application|save and continue|continue)\b/i.test(t)) b.disabled = true;
  }
  return true;
}
"""

READ_BACK = r"""
(ref) => {
  const els = [...document.querySelectorAll(`[data-jg-ref="${ref}"]`)];
  if (!els.length) return null;
  const el = els[0];
  if (el.type === "radio" || el.type === "checkbox") {
    return els.filter((e) => e.checked).map((e) => e.getAttribute("data-jg-opt")).join(",");
  }
  if (el.tagName === "SELECT") return el.selectedOptions.length ? el.selectedOptions[0].textContent.trim() : "";
  if (el.getAttribute("aria-haspopup") === "listbox") return (el.innerText || "").trim();
  if (el.type === "file") return el.files && el.files.length ? el.files[0].name : "";
  return el.value;
}
"""


def _fill_one(page, f: FormField, value: str) -> str:
    """Put ``value`` in the field; return what the page now holds (for the check)."""
    sel = f'[data-jg-ref="{f.ref}"]'
    if f.kind in ("radio", "checkbox"):
        i = f.options.index(value)
        page.locator(f'{sel}[data-jg-opt="{i}"]').set_checked(True, force=True, timeout=5000)
        got = page.evaluate(READ_BACK, f.ref) or ""
        return value if str(i) in got.split(",") else got
    loc = page.locator(sel).first
    if f.kind == "select":
        loc.select_option(label=value, timeout=5000)
    elif f.kind == "file":
        loc.set_input_files(value, timeout=5000)
        return value if page.evaluate(READ_BACK, f.ref) == Path(value).name else ""
    elif f.kind == "tel":
        loc.fill("", timeout=5000)
        loc.press_sequentially(value, delay=20, timeout=5000)
        loc.blur(timeout=3000)
    elif f.kind == "listbox":
        return _pick_listbox(page, loc, f, value)
    elif f.kind == "combobox":
        return _pick_combobox(page, loc, value)
    else:
        loc.fill(value, timeout=5000)
    return page.evaluate(READ_BACK, f.ref) or ""


def _pick_combobox(page, box, value: str) -> str:
    """Type into a search box and click the one suggestion that means ``value``."""
    box.click(timeout=5000)
    box.fill(value, timeout=5000)
    options = page.locator("[role=option]")
    try:
        options.first.wait_for(timeout=3000)
    except Exception:                                 # no list appeared
        page.keyboard.press("Escape")
        return ""
    texts = [t.strip() for t in options.all_inner_texts()]
    pick = match_option(value, texts)
    if pick is None:
        page.keyboard.press("Escape")
        return ""
    options.nth(texts.index(pick)).click(timeout=5000)
    retained = box.evaluate("""el => el.value || el.closest('[class*="control"]')
        ?.querySelector('[class*="single-value"], [class*="singleValue"]')?.textContent || ''""")
    return value if retained.strip() in (pick, value) else ""


def _pick_listbox(page, button, f: FormField, value: str) -> str:
    """Open a button dropdown and click the option whose text is ``value``; return what the button shows."""
    button.click(timeout=5000)
    options = page.locator("[role=listbox] [role=option], [role=option]")
    try:
        options.first.wait_for(timeout=3000)
    except Exception:                                 # no list appeared
        page.keyboard.press("Escape")
        return ""
    texts = [t.strip() for t in options.all_inner_texts()]
    if value not in texts:
        page.keyboard.press("Escape")
        return ""
    options.nth(texts.index(value)).click(timeout=5000)
    return page.evaluate(READ_BACK, f.ref) or ""


def _same(kind: str, wanted: str, got: str) -> bool:
    if kind == "tel":                                 # masks reformat phone numbers
        return re.sub(r"\D", "", wanted)[-8:] == re.sub(r"\D", "", got)[-8:]
    return wanted.strip() == (got or "").strip()


def _fill_all(page, fields: list[FormField], candidate: Candidate,
              matcher: AnswerMatcher | None, *, inspect_only: bool = False) -> list[FieldResult]:
    out = []
    for f in fields:
        fill = choose(f, candidate, matcher)
        res = FieldResult(label=f.label, kind=f.kind, required=f.required, status="ask",
                          source=fill.source, reason=fill.reason, guessed=fill.guessed, matched=fill.matched,
                          options=list(f.options))
        if fill.value is None:
            res.status = "ask" if f.required else "skipped"
        elif f.kind == "unknown":
            res.status, res.reason = "unsupported", "control type not handled yet"
        elif inspect_only:
            res.status, res.value = "filled", fill.value
        else:
            try:
                got = _fill_one(page, f, fill.value)
                ok = _same(f.kind, fill.value, got)
                res.status, res.value = ("filled" if ok else "failed"), fill.value
                if not ok:
                    res.reason = f"page holds {got!r} after filling"
            except Exception as exc:                  # one field never stops the run
                res.status, res.reason = "failed", f"{type(exc).__name__}: {str(exc)[:160]}"
        out.append(res)
    return out


def _start_browser():
    from playwright.sync_api import sync_playwright  # lazy: the API never imports Playwright

    own = sync_playwright().start()
    return own, own.chromium.launch(executable_path=os.environ.get("JG_CHROMIUM") or None)


def _http_error(status, url, landed):
    if status in (404, 410) and portals.same_hosted_posting(url, landed):
        return portals.CLOSED
    return "The employer blocked the form or is temporarily unavailable. Open the original posting."


def run(url: str, candidate: Candidate, *, screenshot: str | None = None,
        timeout_ms: int = 30000, browser=None, matcher: AnswerMatcher | None = None,
        portal: str | None = None, inspect_only: bool = False) -> Report:
    """Dry-run one posting. ``browser`` lets a batch reuse one Chromium; otherwise one is started.

    ``matcher`` reuses saved answers for reworded questions; without one, only exact wording counts.
    ``portal`` overrides URL detection (tests serve portal-shaped pages from localhost).
    ``inspect_only`` maps the answers locally without putting them into page controls.
    """
    portal = portal or portals.detect(url)
    report = Report(url=url, portal=portal, ok=False)
    own = None
    if browser is None:
        own, browser = _start_browser()
    context = browser.new_context(service_workers="block", viewport={"width": 1280, "height": 1800})
    filling = {"on": False}

    def guard(route):
        req = route.request
        if filling["on"] and req.method not in SAFE_METHODS:
            report.blocked_requests.append(f"{req.method} {req.url.split('?', 1)[0]}")
            return route.abort("blockedbyclient")
        return route.continue_()

    try:
        context.route("**/*", guard)
        page = context.new_page()
        response = page.goto(url if portal == "workday" else portals.form_url(url), wait_until="domcontentloaded", timeout=timeout_ms)
        if response and response.status >= 400:
            report.error = _http_error(response.status, url, page.url)
            return report
        with contextlib.suppress(Exception):          # busy pages never go idle
            page.wait_for_load_state("networkidle", timeout=10000)
        if portals.detect(url) in portals.SUBMITTABLE and not portals.same_hosted_posting(url, page.url):
            report.error = "The employer redirected to a different posting."
            return report
        if portal == "workday":
            stage = workday.open_form(page)
            if stage != "wizard":
                report.error = workday.STOP_REASON.get(stage, workday.STOP_REASON["unknown"])
                return report
        if problem := portals.form_problem(page, portal):
            report.error = problem
            return report
        fields = parse(page.evaluate(READ_SCRIPT, portals.FORM_ROOT.get(portal or "", "form")))
        listbox_options(page, fields)
        if not fields or not any(f.label and f.kind != "file" for f in fields):
            report.error = "No application form was found. Check that the posting is still open on the employer’s website."
            return report
        report.signature = signature(fields)
        filling["on"] = True
        page.evaluate(LOCK_SCRIPT)
        report.fields = _fill_all(page, fields, candidate, matcher, inspect_only=inspect_only)
        page.evaluate(LOCK_SCRIPT)                    # buttons a fill revealed are locked too
        if screenshot:
            page.screenshot(path=screenshot, full_page=True)
            report.screenshot = screenshot
        report.ok = True
    except Exception as exc:                          # the report carries the error
        report.error = f"{type(exc).__name__}: {str(exc)[:300]}"
    finally:
        context.close()
        if own is not None:
            browser.close()
            own.stop()
    return report
