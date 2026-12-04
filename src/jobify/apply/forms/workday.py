"""Workday career sites: where in the apply flow a page is, and getting to the form. Never writes.

A Workday application is a wizard behind an account: posting -> "Apply" -> "Apply Manually" ->
sign in or create an account (plus email verification) -> pages such as My Information, My
Experience, Application Questions, Voluntary Disclosures -> Review -> Submit. Later pages appear only
after the earlier ones are saved with "Save and Continue", which sends data to the employer.

This module only recognises the stage (``page_kind``) from Workday's stable ``data-automation-id``
markers and clicks through the read-only steps (``open_form``: "Apply", "Apply Manually"). It never
signs in, creates an account or presses "Save and Continue"; a dry run reads and fills the page it
reaches and stops. Accounts and saving pages wait for the candidate's decision on how much Jingalala
may save before the final review.
"""

from __future__ import annotations

import contextlib

KIND_SCRIPT = r"""
() => {
  const has = (id) => !!document.querySelector(`[data-automation-id="${id}"]`);
  const nextText = (document.querySelector('[data-automation-id="bottom-navigation-next-button"]') || {}).innerText || "";
  if (has("verifyPassword") || has("createAccountSubmitButton")) return "create_account";
  if (has("signInSubmitButton") || has("signInLink") || has("createAccountLink")) return "sign_in";
  if (has("reviewJobApplicationPage") || /^\s*submit\s*$/i.test(nextText)) return "review";
  if (has("bottom-navigation-next-button") || has("applyFlowPage")) return "wizard";
  if (has("applyManually")) return "choose_apply";
  if (has("adventureButton")) return "posting";
  return "unknown";
}
"""

STOP_REASON = {
    "sign_in": "Workday asks for an account before the form shows. Jingalala doesn't sign in or create accounts yet.",
    "create_account": "Workday asks for an account before the form shows. Jingalala doesn't sign in or create accounts yet.",
    "review": "This Workday application is already at its review page.",
    "posting": "Workday's Apply button didn't open the form.",
    "choose_apply": "Workday's Apply Manually option didn't open the form.",
    "unknown": "This doesn't look like a Workday application page.",
}


def page_kind(page) -> str:
    """posting | choose_apply | sign_in | create_account | wizard | review | unknown."""
    return page.evaluate(KIND_SCRIPT)


def _click(page, automation_id: str) -> None:
    page.locator(f'[data-automation-id="{automation_id}"]').first.click(timeout=5000)
    with contextlib.suppress(Exception):
        page.wait_for_load_state("networkidle", timeout=8000)


def open_form(page, max_steps: int = 3) -> str:
    """Click "Apply" then "Apply Manually" when shown; return the stage reached. Navigation clicks only."""
    kind = page_kind(page)
    for _ in range(max_steps):
        if kind == "posting":
            _click(page, "adventureButton")
        elif kind == "choose_apply":
            _click(page, "applyManually")
        else:
            break
        kind = page_kind(page)
    return kind
