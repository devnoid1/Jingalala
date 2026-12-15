"""Auto-apply Phase 0: reading and dry-run filling of employer forms (never submitting).

The browser tests serve fictional forms shaped like Greenhouse, Lever and Ashby pages from a local
server that records every write request, so they prove both the filling and the submit lock.
They skip when Playwright or Chromium is missing (the API image has neither).
"""

import json
import os
import threading
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from src.jobify.apply.forms import portals
from src.jobify.apply.forms.fields import FormField
from src.jobify.apply.forms.mapping import Candidate, choose, match_option

FIXTURES = Path(__file__).parent / "fixtures" / "apply_forms"

CANDIDATE = {
    "name": "Asha Rao", "email": "candidate@example.com", "phone": "+91 98765 43210",
    "location": "Bengaluru", "linkedin": "https://www.linkedin.com/in/example",
    "current_company": "Example Corp", "sponsorship": False, "relocate": True,
    "notice_days": 30, "work_auth": "Yes", "start_date": "2027-01-15",
    "answers": {"Are you legally authorized to work in India?": "Yes"},
}


def cand(**extra) -> Candidate:
    return Candidate.from_dict({**CANDIDATE, **extra})


# ── portals ──────────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize(("url", "portal", "form"), [
    ("https://job-boards.greenhouse.io/acme/jobs/123", "greenhouse", "https://job-boards.greenhouse.io/acme/jobs/123"),
    ("https://jobs.lever.co/acme/abc-def", "lever", "https://jobs.lever.co/acme/abc-def/apply"),
    ("https://jobs.lever.co/acme/abc-def/apply", "lever", "https://jobs.lever.co/acme/abc-def/apply"),
    ("https://jobs.ashbyhq.com/acme/uuid?src=x", "ashby", "https://jobs.ashbyhq.com/acme/uuid/application"),
    ("https://example.com/careers/1", None, "https://example.com/careers/1"),
])
def test_portal_detection_and_form_url(url, portal, form):
    assert portals.detect(url) == portal
    assert portals.form_url(url) == form


# ── mapping ──────────────────────────────────────────────────────────────────────────────────────────

def field(label, kind="text", options=(), required=False):
    return FormField(ref="f0", label=label, kind=kind, options=list(options), required=required)


@pytest.mark.parametrize(("label", "value"), [
    ("First Name", "Asha"), ("Last name", "Rao"), ("Full name", "Asha Rao"), ("Email address", "candidate@example.com"),
    ("Mobile number", "+91 98765 43210"), ("LinkedIn Profile", "https://www.linkedin.com/in/example"),
    ("Current company", "Example Corp"), ("Notice period", "30 days"), ("Earliest start date", "2027-01-15"),
    ("Where are you currently based?", "Bengaluru"),
])
def test_profile_rules(label, value):
    assert choose(field(label), cand()).value == value


def test_unknown_question_is_asked_not_guessed():
    fill = choose(field("Why do you want to work here?", "textarea", required=True), cand())
    assert fill.value is None and "no rule" in fill.reason


def test_missing_profile_value_is_not_invented():
    fill = choose(field("GitHub"), cand())
    assert fill.value is None and fill.source == "profile:github"


def test_cover_letter_is_never_written():
    assert choose(field("Cover Letter", "textarea"), cand()).value is None


def test_saved_answer_wins_over_rules():
    c = cand(answers={"Will you require visa sponsorship?": "No, I hold an Indian passport"})
    assert choose(field("Will you require visa sponsorship?"), c).value == "No, I hold an Indian passport"


def test_choice_needs_a_matching_option():
    assert choose(field("Do you require sponsorship?", "select", ["Yes", "No"]), cand()).value == "No"
    assert choose(field("Willing to relocate?", "radio", ["Yes, happily", "No"]), cand()).value == "Yes, happily"
    miss = choose(field("Do you require sponsorship?", "select", ["H-1B", "L-1"]), cand())
    assert miss.value is None and "not one of the options" in miss.reason


def test_voluntary_questions_decline_by_default():
    fill = choose(field("Gender", "select", ["Male", "Female", "Decline To Self Identify"]), cand())
    assert (fill.value, fill.source) == ("Decline To Self Identify", "eeo")
    assert choose(field("Veteran status", "select", ["Yes", "No"]), cand()).value is None


def test_single_consent_checkbox_is_left_to_the_candidate():
    assert choose(field("I agree to the privacy notice", "checkbox", ["I agree"]), cand()).value is None


def test_only_the_resume_file_is_attached():
    assert choose(field("Resume/CV", "file"), cand(resume_path="/tmp/cv.pdf")).value == "/tmp/cv.pdf"
    assert choose(field("Resume/CV", "file"), cand()).value is None


def test_match_option_refuses_ambiguity():
    assert match_option("Pune", ["Pune, India", "Pune East"]) is None
    assert match_option("yes", ["Yes", "No"]) == "Yes"


def test_candidate_from_dict():
    c = cand()
    assert (c.first_name, c.last_name, c.start_date) == ("Asha", "Rao", date(2027, 1, 15))


# ── browser: fill + lock ─────────────────────────────────────────────────────────────────────────────

ASHBY_FORM = {"fields": [
    {"id": "n", "label": "Name", "type": "text", "required": True},
    {"id": "e", "label": "Email", "type": "email", "required": True},
    {"id": "np", "label": "Notice period", "type": "text", "required": False},
    {"id": "gh", "label": "GitHub", "type": "text", "required": False},
    {"id": "sp", "label": "Do you require visa sponsorship?", "type": "yesno", "required": True},
]}


@pytest.fixture(scope="module")
def site():
    writes: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            path = FIXTURES / self.path.lstrip("/").split("?")[0]
            if not path.is_file():
                self.send_error(404)
                return
            body = path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            writes.append(self.path)
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            body = json.dumps(ASHBY_FORM if "ApiJobPosting" in self.path else {}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}", writes
    server.shutdown()


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    pw = sync_api.sync_playwright().start()
    exe = os.environ.get("JG_CHROMIUM") or ("/opt/pw-browsers/chromium" if Path("/opt/pw-browsers/chromium").exists() else None)
    try:
        b = pw.chromium.launch(executable_path=exe)
    except Exception as exc:                          # noqa: BLE001
        pw.stop()
        pytest.skip(f"Chromium not available: {exc}")
    yield b
    b.close()
    pw.stop()


def by_label(report):
    return {f.label: f for f in report.fields}


def test_greenhouse_shaped_form(site, browser, tmp_path):
    from src.jobify.apply.forms.dry_run import run

    base, writes = site
    cv = tmp_path / "cv.pdf"
    cv.write_bytes(b"%PDF-1.4 sample")
    writes.clear()
    rep = run(f"{base}/greenhouse.html", cand(resume_path=str(cv)), browser=browser)
    assert rep.ok, rep.error
    f = by_label(rep)
    for label in ("First Name", "Last Name", "Email", "Phone", "Resume/CV", "LinkedIn Profile",
                  "Are you legally authorized to work in India?",
                  "Will you now or in the future require visa sponsorship?", "Gender"):
        assert f[label].status == "filled", (label, f[label])
    assert f["First Name"].required and not f["Phone"].required
    assert f["Location (City)"].kind == "combobox" and f["Location (City)"].status == "filled"
    assert f["Why do you want to work at Northwind Labs?"].status == "ask"
    assert f["Gender"].value == "Decline To Self Identify"
    assert writes == []                               # nothing was sent


def test_lever_shaped_form(site, browser):
    from src.jobify.apply.forms.dry_run import run

    base, writes = site
    writes.clear()
    rep = run(f"{base}/lever.html", cand(), browser=browser)
    assert rep.ok, rep.error
    f = by_label(rep)
    assert f["Full name"].status == "filled" and f["Full name"].required
    assert f["Current company"].value == "Example Corp"
    assert f["Are you willing to relocate to Pune?"].kind == "radio"
    assert f["Are you willing to relocate to Pune?"].status == "filled"
    assert f["What are your salary expectations?"].status == "skipped"     # optional, not in profile
    consent = f["I agree to the privacy notice"]
    assert consent.required and consent.status == "ask"
    assert writes == []


def test_ashby_shaped_form_loads_by_post_and_autosave_is_blocked(site, browser):
    from src.jobify.apply.forms.dry_run import run

    base, writes = site
    writes.clear()
    rep = run(f"{base}/ashby.html", cand(), browser=browser)
    assert rep.ok, rep.error
    f = by_label(rep)
    assert f["Name"].status == "filled" and f["Notice period"].value == "30 days"
    assert f["Do you require visa sponsorship?"].status == "filled"
    assert f["GitHub"].status == "skipped"
    assert writes == ["/api/non-user-graphql?op=ApiJobPosting"]           # the load, before filling
    assert rep.blocked_requests and all(b.startswith("POST ") and b.endswith("/api/non-user-graphql") for b in rep.blocked_requests)


def test_submit_is_impossible_even_if_clicked(site, browser):
    """The lock disables the button and cancels the submit event; a forced click sends nothing."""
    from src.jobify.apply.forms.dry_run import LOCK_SCRIPT

    base, writes = site
    writes.clear()
    page = browser.new_page()
    page.goto(f"{base}/greenhouse.html")
    page.evaluate(LOCK_SCRIPT)
    assert page.locator("button[type=submit]").is_disabled()
    page.evaluate("document.querySelector('form').requestSubmit()")
    page.wait_for_timeout(300)
    assert page.url.endswith("/greenhouse.html") and writes == []
    page.close()


def test_page_without_a_form_reports_it(site, browser):
    from src.jobify.apply.forms.dry_run import run

    base, _ = site
    rep = run(f"{base}/missing.html", cand(), browser=browser)
    assert not rep.ok and rep.error


def test_reworded_saved_answer_is_filled_and_flagged(site, browser):
    from src.jobify.apply.forms.answers import AnswerMatcher
    from src.jobify.apply.forms.dry_run import run

    base, writes = site
    writes.clear()
    c = cand(answers={"What are your compensation expectations?": "As per market standards"})
    rep = run(f"{base}/lever.html", c, browser=browser, matcher=AnswerMatcher(c.answers))
    salary = by_label(rep)["What are your salary expectations?"]
    assert salary.status == "filled" and salary.guessed
    assert salary.matched == "What are your compensation expectations?"
    assert rep.summary["guessed"] == 1 and writes == []


def test_visa_answers_are_specific_to_the_jurisdiction():
    c = cand()
    assert choose(field("Are you legally authorized to work in India?"), c).value == "Yes"
    assert choose(field("Are you legally authorized to work in the United States?"), c).value is None
    assert choose(field("Will you require sponsorship to work in the US?"), c).value is None


def test_pending_application_code_is_distinct_from_a_receipt_or_login():
    from src.jobify.apply.forms import submit

    challenge = ("A verification code was sent to test@example.com.\n"
                 "To submit your application, enter the 8-character code to confirm you're a human.\nSecurity code")
    assert "email code" in submit._uncertain_reason(None, {"text": challenge})
    assert not submit.confirmation_line(challenge, "")
    assert not submit._application_verification(challenge.replace("submit your application", "sign in"))
    assert not submit._application_verification("Security code")


@pytest.mark.parametrize(("label", "expected"), [
    ("ZIP Code/Postal Code", "012345"), ("State/Province", "Example State"),
    ("Mailing address", "Private Street"), ("Current city", "Example City"),
    ("In what country are you located?", "India"), ("Are you serving your notice period?", "No"),
    ("Notice period in days", "0"), ("Have you resigned from your current employer?", None),
    ("School", "Example University"), ("Discipline", "Engineering"), ("Graduation year", "2022"),
    ("What is your last working date?", "2026-08-01"), ("Total years of experience", "3"),
    ("Are you legally authorized to work in India?", "Yes"), ("Are you authorized to work in the US?", None),
    ("Will you require visa sponsorship to work in the United States in the future?", "Yes"),
    ("Will you need visa sponsorship to work in India?", "No"), ("Can you work US Eastern hours from India?", "Yes"),
    ("Can you work US Pacific hours from India?", None), ("Are you open to hybrid work?", "Yes"),
    ("Current CTC", "1200000"), ("What is your expected CTC in INR?", "1800000"),
    ("Current variable compensation", "0"), ("Current fixed compensation", None),
    ("What is your current total annual compensation?", "1200000"), ("Expected CTC in LPA", None),
    ("Expected CTC in USD", None), ("Are you serving notice period? If so, what is your last day?", None),
    ("How many years of experience do you have with Rust?", None), ("Have you previously worked at Example?", None),
])
def test_screening_answers_respect_scope_and_units(label, expected):
    c = Candidate(country="India", location="Example City, India", notice_days=0, salary="INR 1800000",
                  details={"postal_code": "012345", "region": "Example State", "city": "Example City",
                           "address": "Private Street", "serving_notice": False, "last_working_date": "2026-08-01",
                           "school": "Example University", "discipline": "Engineering", "graduation_year": 2022,
                           "experience_years": 3, "india_work_auth": True, "india_sponsorship": False,
                           "us_future_sponsorship": True, "eastern_hours": True, "hybrid": True,
                           "current_ctc": 1200000, "expected_ctc": 1800000, "variable_ctc": 0})
    assert choose(field(label), c).value == expected


def test_pay_units_survive_saved_answer_lookup_and_generic_rules():
    c = Candidate(salary="INR 100000", answers={"Current CTC (₹)": "95000"}, details={"current_ctc": 90000})
    for label in ("Current CTC ($)", "Expected salary (USD)", "Expected salary (£)", "Expected salary /hr",
                  "Expected salary in LPA", "Expected salary monthly", "Expected salary (CAD)"):
        assert choose(field(label), c).value is None
    assert choose(field("Current CTC (₹)"), c).value == "95000"
    c.answers = {"Current CTC ($)": "1200"}
    assert choose(field("Current CTC ($)"), c).value == "1200"
    assert choose(field("Current CTC (₹)"), c).value == "90000"
    c.salary = "USD 60000"
    assert choose(field("Expected salary (INR)"), c).value is None
    assert choose(field("What are your salary expectations?"), c).value == "USD 60000"


def test_us_sponsorship_timeframes_are_separate():
    c = Candidate(sponsorship=True, details={"us_sponsorship": True, "us_future_sponsorship": True})
    now = field("Do you require sponsorship to work in the US?")
    assert choose(now, c).value is None
    c.details["us_current_sponsorship"] = False
    assert choose(now, c).value == "No"
    assert choose(field("Do you currently need sponsorship in the US?"), c).value == "No"
    assert choose(field("Will you need sponsorship in the US in the future?"), c).value == "Yes"
    assert choose(field("Will you now or in the future need sponsorship in the US?"), c).value == "Yes"


def test_education_years_are_scoped_and_saved_answers_win():
    from src.jobify.apply.forms.dry_run import _fill_all

    c = Candidate(details={"education_start": 2016, "graduation_year": 2020}, start_date=date(2030, 1, 1))
    questions = [FormField(str(i), label, "text") for i, label in enumerate(
        ("School", "Degree", "Discipline", "Start date year", "End date year"))]
    def values(fields):
        return [item.value for item in _fill_all(None, fields, c, None, inspect_only=True)]
    assert values(questions)[-2:] == ["2016", "2020"]
    assert values(questions[-2:]) == [None, None]
    c.answers["End date year"] = "2019"
    assert values(questions)[-1] == "2019"


def test_profile_answers_do_not_leak_across_similar_screening_topics():
    c = Candidate(details={"currently_employed": False, "rotational_shifts": True, "preferred_location": "Example",
                           "expected_annual_salary": 80000, "current_ctc": 100000, "ai_tools": "Example IDE",
                           "job_change_reason": "Returning to engineering"})
    assert choose(field("Are you currently employed?"), c).value == "No"
    assert choose(field("Are you currently employed by Example?"), c).value is None
    assert choose(field("Are you ready to work in 24*7 rotational shift timings?"), c).value == "Yes"
    assert choose(field("What is your preferred location?"), c).value == "Example"
    assert choose(field("Current Annual Salary"), c).value is None
    assert choose(field("What is your Expected Annual Salary?"), c).value == "80000"
    assert choose(field("Reason for job change"), c).value == "Returning to engineering"
    assert choose(field("What AI tools do you use in your daily work? How frequently?"), c).value == "Daily: Example IDE"
