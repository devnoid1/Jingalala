"""Native job applications on employer sites. Only a positively identified same-origin
HTTPS application form may receive data. The worker uses a pinned public IP and TLS
hostname verification for each request. No employer script runs in this adapter.
"""
from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import socket
import ssl
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlencode, urljoin, urlsplit

import httpx
import urllib3
from bs4 import BeautifulSoup

from . import portals
from .fields import FieldResult, FormField, Report, signature
from .mapping import choose
from .submit import Outcome, confirmation_line

LIMIT = 2_000_000
MANUAL = "Open the original posting to finish. This employer uses a form Jingalala could not verify."
APPLY = re.compile(r"^(apply( now| here| for (this|the) (job|role|position))?|submit( (my|your))? application|send application)$", re.I)


class ClosedPostingError(ValueError):
    pass


class EmployerSite:
    def __init__(self, url):
        self.host = urlsplit(url).hostname
        self.cookies = httpx.Cookies()

    def request(self, url, method="GET", body=None, content_type=None):
        if not portals.external_site(url) or urlsplit(url).hostname != self.host:
            raise ValueError(MANUAL)
        addresses = socket.getaddrinfo(self.host, 443, family=socket.AF_INET, type=socket.SOCK_STREAM)
        ips = [ipaddress.ip_address(row[4][0]) for row in addresses]
        if not ips or any(not ip.is_global or ip.is_multicast for ip in ips):
            raise ValueError(MANUAL)
        req = httpx.Request(method, url)
        self.cookies.set_cookie_header(req)
        headers = {"Host": self.host, "Accept": "text/html", "Accept-Encoding": "identity"}
        if "Cookie" in req.headers:
            headers["Cookie"] = req.headers["Cookie"]
        if content_type:
            headers.update({"Content-Type": content_type, "Origin": "https://" + self.host})
        target = urlsplit(url)
        with urllib3.HTTPSConnectionPool(str(ips[0]), port=443, server_hostname=self.host,
                                         assert_hostname=self.host, ssl_context=ssl.create_default_context()) as pool:
            response = pool.urlopen(method, (target.path or "/") + ("?" + target.query if target.query else ""),
                                    headers=headers, body=body, retries=False, redirect=False, preload_content=False,
                                    timeout=urllib3.Timeout(connect=5, read=12))
            try:
                data = response.read(LIMIT + 1, decode_content=False)
                if len(data) > LIMIT:
                    raise ValueError(MANUAL)
                self.cookies.extract_cookies(httpx.Response(response.status, headers=list(response.headers.items()), request=req))
                return response.status, response.headers, data
            finally:
                response.close()

    def page(self, url, *, allow_hosted=False):
        for _ in range(4):
            status, headers, data = self.request(url)
            if status in (301, 302, 303, 307, 308) and headers.get("location"):
                url = urljoin(url, headers["location"])
                if allow_hosted and (hosted := _hosted_url(url)):
                    return hosted, None
                continue
            if status in (404, 410):
                raise ClosedPostingError(portals.CLOSED)
            if status != 200 or "html" not in headers.get("content-type", "").lower():
                break
            return url, BeautifulSoup(data, "html.parser")
        raise ValueError(MANUAL)


@dataclass
class NativeForm:
    url: str
    action: str
    enctype: str
    fields: list
    controls: list
    hidden: list
    before: str

    def fingerprint(self):
        references = [(name, value) for name, value in self.hidden if re.search(r"job|posting|req(uisition)?_?id|vacancy", name, re.I)]
        shape = [self.url, self.action, self.enctype, signature(self.fields), self.controls, references]
        return hashlib.sha256(json.dumps(shape, sort_keys=True).encode()).hexdigest()


def _label(form, el):
    label = form.find("label", attrs={"for": el["id"]}) if el.get("id") else None
    label = label or el.find_parent("label")
    return (label.get_text(" ", strip=True) if label else el.get("aria-label") or el.get("placeholder") or el.get("name", "")).strip()


def _application_form(doc):
    found = []
    for form in doc.find_all("form"):
        buttons = form.select('button:not([type]),button[type=submit],input[type=submit]')
        if len(buttons) != 1 or form.get("method", "").lower() != "post":
            continue
        button = buttons[0]
        caption = button.get_text(" ", strip=True) or button.get("value", "")
        if not (APPLY.fullmatch(caption) or (caption.lower() == "submit" and re.search(r"job application|apply for", form.get_text(" ", strip=True), re.I))):
            continue
        found.append((form, button))
    if len(found) != 1:
        raise ValueError(MANUAL)
    form, button = found[0]
    if (doc.find("base") or doc.select_one("[form], [formaction], [formmethod], [formenctype]") or
            button.has_attr("disabled") or form.has_attr("onsubmit") or button.has_attr("onclick") or
            form.select_one('[type=password],iframe,[class*=captcha i],[name*=captcha i],[role=combobox],fieldset[disabled]')):
        raise ValueError(MANUAL)
    return form, button


def _controls(form):
    fields, controls, hidden = [], [], []
    for el in form.select("input,select,textarea"):
        name = el.get("name", "")
        kind = el.get("type", "text").lower() if el.name == "input" else el.name
        if el.has_attr("disabled") or kind in ("submit", "button", "reset"):
            continue
        if not name:
            if el.has_attr("required"):
                raise ValueError(MANUAL)
            continue
        if kind == "hidden":
            hidden.append((name, el.get("value", "")))
            continue
        if kind not in ("text", "email", "tel", "url", "date", "number", "textarea", "file", "select", "checkbox", "radio") or el.has_attr("multiple"):
            raise ValueError(MANUAL)
        label = _label(form, el)
        required = el.has_attr("required") or el.get("aria-required") == "true" or label.endswith("*")
        label, options = _choices(el, kind, label)
        duplicate = next((i for i, control in enumerate(controls) if control[0] == name), None)
        if duplicate is not None:
            if kind != "radio" or fields[duplicate].kind != kind or fields[duplicate].label != label.rstrip(" *"):
                raise ValueError(MANUAL)
            if controls[duplicate][1].keys() & options.keys():
                raise ValueError(MANUAL)
            controls[duplicate][1].update(options)
            fields[duplicate].options.extend(options)
            fields[duplicate].required |= required
            continue
        fields.append(FormField(str(len(fields)), label.rstrip(" *"), kind, required, list(options), name))
        controls.append((name, options))
    if not fields or not any(re.search(r"name|email|résumé|resume", f.label, re.I) for f in fields):
        raise ValueError(MANUAL)
    return fields, controls, hidden


def _choices(el, kind, label):
    options = {}
    if kind == "select":
        for option in el.find_all("option"):
            if option.has_attr("disabled") or option.find_parent("optgroup", disabled=True):
                continue
            caption = option.get_text(" ", strip=True)
            value = option.get("value", caption)
            if not value:
                continue
            if not caption or caption in options:
                raise ValueError(MANUAL)
            options[caption] = value
        if not options:
            raise ValueError(MANUAL)
    if kind in ("checkbox", "radio"):
        options = {label: el.get("value", "on")}
    if kind == "radio":
        group = el.find_parent("fieldset")
        legend = group.find("legend") if group else None
        if not legend:
            raise ValueError(MANUAL)
        label = legend.get_text(" ", strip=True)
    return label, options


def _parse(url, doc):
    form, button = _application_form(doc)
    action = urljoin(url, form.get("action") or url)
    if not portals.external_site(action) or urlsplit(action).hostname != urlsplit(url).hostname:
        raise ValueError(MANUAL)
    fields, controls, hidden = _controls(form)
    if button.get("name"):
        hidden.append((button["name"], button.get("value", "")))
    if {name for name, _ in hidden} & {name for name, _ in controls}:
        raise ValueError(MANUAL)
    enctype = form.get("enctype", "application/x-www-form-urlencoded").lower()
    return NativeForm(url.split("#", 1)[0], action, enctype, fields, controls, hidden, doc.get_text(" ", strip=True))


def _load(site, url):
    url, doc = site.page(url, allow_hosted=True)
    if doc is None:
        return HostedForm(url)
    return _destination(site, url, doc, follow=True)


@dataclass
class HostedForm:
    url: str

    def fingerprint(self, signature_value):
        return hashlib.sha256(json.dumps([self.url, signature_value]).encode()).hexdigest()


def _hosted_url(url):
    if portals.external_site(url) and portals.detect(url) in portals.SUBMITTABLE:
        return portals.clean_link(url)
    return None


def _destination(site, url, doc, *, follow):
    try:
        return _parse(url, doc)
    except ValueError:
        links = {urljoin(url, a["href"]) for a in doc.select("a[href]") if APPLY.fullmatch(a.get_text(" ", strip=True))}
        # Job boards often put the destination in a data attribute instead of an anchor.
        # Follow only one unambiguous, supported ATS link. Never run JavaScript from a board.
        for button in doc.select("button[data-apply-url],button[data-href],a[data-apply-url]"):
            caption = button.get("aria-label") or button.get_text(" ", strip=True)
            if APPLY.fullmatch(caption) or caption.casefold() == "apply for this job on the company's website":
                target = urljoin(url, button.get("data-apply-url") or button.get("data-href"))
                if _hosted_url(target):
                    links.add(target)
        links.update(urljoin(url, frame["src"]) for frame in doc.select("iframe[src]")
                     if portals.detect(urljoin(url, frame["src"])) in portals.SUBMITTABLE)
        if len(links) != 1:
            raise
        target = links.pop()
        if hosted := _hosted_url(target):
            return HostedForm(hosted)
        if not follow or target.split("#")[0] == url.split("#")[0]:
            raise
        resolved, page = site.page(target, allow_hosted=True)
        return HostedForm(resolved) if page is None else _destination(site, resolved, page, follow=False)


def preview(url, candidate):
    report = Report(url=url, portal="employer", ok=False)
    try:
        form = _load(EmployerSite(url), url)
        if isinstance(form, HostedForm):
            from . import dry_run

            report = dry_run.run(form.url, candidate, inspect_only=True)
            report.url, report.portal = url, "employer"
            report.signature = form.fingerprint(report.signature)
            return report
        for f in form.fields:
            pick = choose(f, candidate)
            status = "filled" if pick.value else "ask" if f.required else "skipped"
            report.fields.append(FieldResult(f.label, f.kind, f.required, status, pick.source, pick.value,
                                             pick.reason, options=f.options))
        report.ok, report.signature = True, form.fingerprint()
    except ClosedPostingError:
        report.error = portals.CLOSED
    except (OSError, ValueError, urllib3.exceptions.HTTPError):
        report.error = MANUAL
    return report


def _encode(form, answers):
    parts = list(form.hidden)
    for field, (name, options), answer in zip(form.fields, form.controls, answers, strict=True):
        value = answer.get("value")
        if not value:
            if field.required:
                raise ValueError(MANUAL)
            continue
        if field.kind == "file":
            if answer.get("source") != "profile:resume" or form.enctype != "multipart/form-data":
                raise ValueError(MANUAL)
            value = ("Resume.pdf", Path(value).read_bytes(), "application/pdf")
        elif options:
            value = options[value]
        parts.append((name, value))
    if form.enctype == "multipart/form-data":
        body, content = urllib3.encode_multipart_formdata(parts)
    elif form.enctype == "application/x-www-form-urlencoded":
        body, content = urlencode(parts).encode(), form.enctype
    else:
        raise ValueError(MANUAL)
    return body, content


def send(url, answers, fingerprint, authorize, *, application_code=None):
    attempted = False
    try:
        site = EmployerSite(url)
        form = _load(site, url)
        if isinstance(form, HostedForm):
            from . import submit

            return submit.send(form.url, answers, fingerprint, authorize=authorize, bind_signature=form.fingerprint,
                               application_code=application_code if portals.detect(form.url) == "greenhouse" else None)
        if form.fingerprint() != fingerprint or len(answers) != len(form.fields):
            return Outcome("changed", "The employer changed the application form.")
        body, content = _encode(form, answers)
        authorize()
        attempted = True
        status, headers, data = site.request(form.action, "POST", body, content)
        receipt_url = form.action
        if status in (302, 303) and headers.get("location"):
            receipt_url, doc = site.page(urljoin(form.action, headers["location"]))
        elif 200 <= status < 300 and "html" in headers.get("content-type", "").lower():
            doc = BeautifulSoup(data, "html.parser")
        else:
            raise ValueError(MANUAL)
        text = _confirmation(doc, form.before)
        if text:
            clean_receipt = urlsplit(receipt_url)._replace(query="", fragment="").geturl()
            return Outcome("submitted", receipt={"url": clean_receipt, "text": text}, clicked=True)
    except (OSError, KeyError, ValueError, urllib3.exceptions.HTTPError):
        if not attempted:
            return Outcome("failed", MANUAL)
    return Outcome("unverified", "Check your email for the employer’s confirmation.", clicked=True)


def _confirmation(doc, before):
    for tag in doc.select('script,style,template,noscript,[hidden],[aria-hidden="true"]'):
        tag.decompose()
    for tag in doc.select('[style]'):
        if tag.attrs and re.search(r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden)\s*(?:!important)?\s*(?:;|$)",
                                   tag["style"], re.I):
            tag.decompose()
    if doc.select_one('form[method="post" i] :is(button[type="submit"], button:not([type]), input[type="submit"])'):
        # A returned application form can be a failed validation page with a pre-rendered success message.
        return None
    for node in doc.find_all(["h1", "h2", "h3", "p", "div", "main", "body"]):
        if text := confirmation_line(" ".join(node.stripped_strings), before):
            return text
    return None
