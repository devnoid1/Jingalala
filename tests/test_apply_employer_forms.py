"""Exercise the employer form lifecycle with a fictional site and no external submissions."""
from unittest.mock import Mock
from urllib.parse import parse_qs

import pytest
from bs4 import BeautifulSoup
from fastapi import HTTPException

from src.jobify.apply.forms import employer, portals
from src.jobify.apply.forms.mapping import Candidate

URL = "https://careers.example.org/jobs/42"
FORM = """<form action="/applications" method="post">
<input type="hidden" name="csrf" value="fixture-token"><input type="hidden" name="job_id" value="42">
<label for="email">Email</label><input id="email" name="email" type="email" required>
<label for="city">Preferred office</label><select id="city" name="office" required>
<option value="">Choose</option><option value="b">Bengaluru</option></select>
<button type="submit">Submit application</button></form>"""


@pytest.fixture
def site(monkeypatch):
    class FixtureSite:
        def __init__(self):
            self.form, self.posts = FORM, []
            self.receipt = b"<p>Thank you for applying</p>"
            self.headers = {"content-type": "text/html; charset=utf-8"}
            self.destination = URL

        def page(self, url, **_):
            return self.destination, BeautifulSoup(self.form, "html.parser")

        def request(self, url, method, body, content):
            self.posts.append((url, method, body, content))
            return 200, self.headers, self.receipt

    fixture = FixtureSite()
    monkeypatch.setattr(employer, "EmployerSite", lambda url: fixture)
    return fixture


def test_reads_native_form_and_sends_once_to_original_site(site):
    report = employer.preview(URL, Candidate(email="student@example.net"))
    assert report.ok and not site.posts
    assert report.fields[0].value == "student@example.net" and report.fields[1].status == "ask"
    called = []
    result = employer.send(URL, [{"value": "student@example.net"}, {"value": "Bengaluru"}], report.signature,
                           lambda: called.append(True))
    assert result.status == "submitted" and result.receipt["text"] == "Thank you for applying"
    assert called == [True] and len(site.posts) == 1
    target, method, body, _ = site.posts[0]
    assert target == "https://careers.example.org/applications" and method == "POST"
    assert parse_qs(body.decode()) == {"csrf": ["fixture-token"], "job_id": ["42"], "email": ["student@example.net"], "office": ["b"]}


def test_change_and_uncertain_delivery(site):
    report = employer.preview(URL, Candidate())
    site.form = FORM.replace('value="42"', 'value="43"')
    assert employer.send(URL, [], report.signature, lambda: None).status == "changed"
    assert not site.posts
    site.form, site.receipt = FORM, b"<p>Welcome</p>"
    assert employer.send(URL, [{"value": "s@example.net"}, {"value": "Bengaluru"}], report.signature, lambda: None).status == "unverified"
    assert len(site.posts) == 1


def test_native_application_refuses_a_different_landing_page_with_the_same_form(site):
    report = employer.preview(URL, Candidate())
    site.destination = "https://careers.example.org/jobs/43"
    answers = [{"value": "s@example.net"}, {"value": "Bengaluru"}]
    result = employer.send(URL, answers, report.signature, lambda: None)
    assert result.status == "changed" and not site.posts


@pytest.mark.parametrize("markup", [FORM.replace("/applications", "https://another.example.org/send"),
                                   FORM.replace("Submit application", "Subscribe"), FORM + FORM,
                                   FORM.replace('type="email"', 'type="password"')])
def test_unrecognized_forms_finish_on_employer_site(site, markup):
    site.form = markup
    report = employer.preview(URL, Candidate())
    assert not report.ok and report.error == employer.MANUAL and not site.posts


def test_linked_hosted_form_binds_the_destination(site, monkeypatch):
    from src.jobify.apply.forms import dry_run, submit

    destination = "https://jobs.ashbyhq.com/example/42"
    site.form = f'<a href="{destination}#application">Apply now</a>'

    def inspect(url, candidate, *, inspect_only):
        assert url == destination and inspect_only
        return employer.Report(url=url, portal="ashby", ok=True, signature="same-fields")

    monkeypatch.setattr(dry_run, "run", inspect)
    report = employer.preview(URL, Candidate())
    assert report.ok and report.url == URL
    def check(url, answers, expected, authorize, bind_signature, application_code):
        assert application_code is None
        return "ok" if bind_signature("same-fields") == expected else "changed"
    monkeypatch.setattr(submit, "send", check)
    assert employer.send(URL, [], report.signature, lambda: None) == "ok"
    site.form = site.form.replace("/42", "/24")
    assert employer.send(URL, [], report.signature, lambda: None) == "changed"


def test_hosted_greenhouse_forwards_application_handoff(site, monkeypatch):
    from src.jobify.apply.forms import submit

    target = "https://job-boards.greenhouse.io/northwind/jobs/1"
    site.form = f'<a href="{target}">Apply now</a>'
    send = Mock()
    monkeypatch.setattr(submit, "send", send)
    provider = Mock()
    employer.send(URL, [], "bound", lambda: None, application_code=provider)
    assert send.call_args.args[0] == target
    assert send.call_args.kwargs["application_code"] is provider


def test_same_origin_apply_link_can_redirect_to_the_hosted_form(monkeypatch):
    site = employer.EmployerSite(URL)
    hosted = "https://jobs.ashbyhq.com/example/42"

    def request(url):
        if url == URL:
            return 200, {"content-type": "text/html"}, b'<a href="/apply/42">Apply now</a>'
        assert url == "https://careers.example.org/apply/42"
        return 302, {"location": hosted}, b""

    monkeypatch.setattr(site, "request", request)
    assert employer._load(site, URL) == employer.HostedForm(hosted)


def test_hosted_adapter_checks_the_actual_posting_before_reading_or_filling():
    from src.jobify.apply.forms import dry_run, submit

    browser = Mock()
    page = browser.new_context.return_value.new_page.return_value
    page.goto.return_value.status = 200
    page.url = "https://jobs.ashbyhq.com/example/other-role/application"
    expected = "https://jobs.ashbyhq.com/example/42"
    report = dry_run.run(expected, Candidate(email="student@example.net"), browser=browser, inspect_only=True)
    result = submit.send(expected, [{"value": "student@example.net"}], "signature", browser=browser)
    assert not report.ok and "different posting" in report.error
    assert result.status == "changed" and not result.clicked
    page.evaluate.assert_not_called()


@pytest.mark.parametrize("receipt", [
    b"<p>Could not confirm that your application was submitted.</p>",
    b'<p hidden>Thank you for applying</p>',
    b'<p style="display: none !important">Thank you for applying</p>',
    FORM.encode() + b"<p>Thank you for applying</p>",
])
def test_native_application_needs_a_new_confirmation(site, receipt):
    site.receipt = receipt
    report = employer.preview(URL, Candidate())
    result = employer.send(URL, [{"value": "s@example.net"}, {"value": "Bengaluru"}], report.signature, lambda: None)
    assert result.status == "unverified" and result.clicked and not result.receipt
    assert len(site.posts) == 1


def test_native_application_checks_final_authorization_before_writing(site):
    report = employer.preview(URL, Candidate())

    def revoked():
        raise HTTPException(409, "Permission changed")

    with pytest.raises(HTTPException, match="Permission changed"):
        employer.send(URL, [{"value": "s@example.net"}, {"value": "Bengaluru"}], report.signature, revoked)
    assert not site.posts


@pytest.mark.parametrize("url", ["http://example.org", "https://localhost/path", "https://127.0.0.1/",
                                 "https://employer.local/jobs", "https://a.linkedin.com/jobs/1", "https://x.com/job",
                                 "https://some.example.org:8888/job", "https://user@some.example.org/job"])
def test_worker_only_accepts_public_employer_https(url):
    assert not portals.external_site(url)


def test_private_dns_is_refused_before_opening_a_connection(monkeypatch):
    monkeypatch.setattr(employer.socket, "getaddrinfo", lambda *a, **kw: [(None, None, None, None, ("10.0.0.1", 443))])
    with pytest.raises(ValueError, match="original posting"):
        employer.EmployerSite(URL).request(URL)


def test_native_query_postings_are_distinct():
    assert portals.identity(URL + "?vacancy=1") != portals.identity(URL + "?vacancy=2")


def test_multipart_application_carries_the_snapshot_and_refuses_external_action(site, tmp_path):
    site.form = FORM.replace('method="post"', 'method="post" enctype="multipart/form-data"').replace(
        "<button", '<label>Resume<input type="file" name="resume" required></label><button')
    pdf = tmp_path / "Resume.pdf"
    pdf.write_bytes(b"%PDF-fixture")
    report = employer.preview(URL, Candidate(email="student@example.net", resume_path=str(pdf)))
    assert report.ok and report.fields[-1].source == "profile:resume"
    answers = [{"value": "student@example.net"}, {"value": "Bengaluru"}, {"value": str(pdf), "source": "profile:resume"}]
    assert employer.send(URL, answers, report.signature, lambda: None).status == "submitted"
    assert b"application/pdf" in site.posts[0][2] and b"%PDF-fixture" in site.posts[0][2]
    assert site.posts[0][3].startswith("multipart/form-data;")


def test_board_button_resolves_exact_jazzhr_posting_and_rejects_ambiguity(site):
    target = "https://northwind.applytojob.com/apply/abc123/Backend-Engineer"
    site.form = f'<button data-apply-url="{target}">Apply now</button>'
    assert employer._load(site, URL).url == target
    assert portals.detect(target) == "jazzhr" and portals.employer_hint(target) == "Northwind"
    assert portals.same_hosted_posting(target, target + "?source=board")
    assert not portals.same_hosted_posting(target, target.replace("abc123", "xyz789"))
    assert not portals.detect(target.replace(".com/", ".com.example/"))
    site.form += '<button data-href="https://jobs.lever.co/other/abc">Apply</button>'
    assert not employer.preview(URL, Candidate()).ok and not site.posts


def test_employer_site_identifies_gone_pages_without_submitting(monkeypatch):
    monkeypatch.setattr(employer.EmployerSite, "request", lambda *args: (410, {}, b""))
    assert employer.preview(URL, Candidate()).error == portals.CLOSED
