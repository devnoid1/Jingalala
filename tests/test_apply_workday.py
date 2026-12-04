"""Auto-apply Phase 2a: Workday career sites, read and filled one page at a time, never written to.

Fictional Workday-shaped pages (tests/fixtures/apply_forms/workday-*.html) carry Workday's own
``data-automation-id`` markers and its button dropdowns. They prove the stage detection, the clicks
through "Apply" and "Apply Manually", dropdown reading and filling, the stop at the account step,
and that nothing is ever saved to the employer.
"""

import pytest

from src.jobify.apply.forms import portals
from tests.test_apply_forms import browser, cand, site  # noqa: F401  (pytest fixtures)


@pytest.mark.parametrize(("url", "portal", "form"), [
    ("https://acme.wd5.myworkdayjobs.com/en-US/External/job/Pune/Data-Engineer_R123",
     "workday", "https://acme.wd5.myworkdayjobs.com/en-US/External/job/Pune/Data-Engineer_R123/apply/applyManually"),
    ("https://acme.wd5.myworkdayjobs.com/External/job/Pune/Data-Engineer_R123/apply/applyManually",
     "workday", "https://acme.wd5.myworkdayjobs.com/External/job/Pune/Data-Engineer_R123/apply/applyManually"),
    ("https://wd3.myworkdaysite.com/recruiting/acme/External/job/X_R1", "workday",
     "https://wd3.myworkdaysite.com/recruiting/acme/External/job/X_R1/apply/applyManually"),
    ("https://myworkdayjobs.com.evil.example/job/1", None, "https://myworkdayjobs.com.evil.example/job/1"),
])
def test_workday_urls(url, portal, form):
    assert portals.detect(url) == portal
    assert portals.form_url(url) == form


def test_workday_is_read_only_for_now():
    assert "workday" not in portals.SUBMITTABLE


def _page(browser, url):  # noqa: F811
    ctx = browser.new_context()
    page = ctx.new_page()
    page.goto(url)
    return ctx, page


@pytest.mark.parametrize(("name", "kind"), [
    ("workday-posting.html", "posting"), ("workday-choose.html", "choose_apply"),
    ("workday-signin.html", "sign_in"), ("workday-info.html", "wizard"), ("greenhouse.html", "unknown"),
])
def test_stage_detection(site, browser, name, kind):  # noqa: F811
    from src.jobify.apply.forms import workday

    base, _ = site
    ctx, page = _page(browser, f"{base}/{name}")
    try:
        assert workday.page_kind(page) == kind
    finally:
        ctx.close()


def test_posting_to_form_page_reads_dropdowns_and_saves_nothing(site, browser):  # noqa: F811
    from src.jobify.apply.forms.dry_run import run

    base, writes = site
    writes.clear()
    rep = run(f"{base}/workday-posting.html", cand(answers={"How did you hear about us?": "Company Website"}),
              browser=browser, portal="workday")
    assert rep.ok, rep.error
    f = {x.label: x for x in rep.fields}
    assert f["How Did You Hear About Us?"].kind == "listbox"
    assert f["How Did You Hear About Us?"].options == ["LinkedIn", "Company Website", "Referral"]
    assert f["How Did You Hear About Us?"].status == "filled" and f["How Did You Hear About Us?"].value == "Company Website"
    assert f["Country"].required and f["Country"].status == "ask"           # never guessed from a city
    assert f["Given Name(s)"].value == "Asha" and f["Family Name"].value == "Rao"
    assert f["Phone Number"].status == "filled"
    assert f["Have you previously worked for Northwind Labs?"].status == "ask"
    assert writes == [] and rep.blocked_requests == []                      # Save and Continue never pressed


def test_account_step_stops_the_dry_run(site, browser):  # noqa: F811
    from src.jobify.apply.forms.dry_run import run

    base, writes = site
    writes.clear()
    rep = run(f"{base}/workday-signin.html", cand(), browser=browser, portal="workday")
    assert not rep.ok and "account" in rep.error and rep.fields == []
    assert writes == []
