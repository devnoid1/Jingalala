"""Auto-apply Phase 2b: a Workday application after one approval (account, email check, every page, submit).

The browser tests run ``forms.workday_apply`` against a fictional Workday-shaped career site served
from memory (sign in, create account with an agreement box, a verification link, two wizard pages, a
review page and a thank-you page). They prove the account is made with the inbox address, the agreement
is ticked only when the candidate ticked it, a page with an unanswered question is never saved, and the
final Submit is pressed once. The service tests stub the engine and cover the one-tap route, credits,
the ``needs`` round trip, the notifications, the login vault and tenant isolation.
"""

import json
import secrets
import threading
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import pytest
from cryptography.fernet import Fernet

from src.core.config import settings
from src.core.models import Application, MailboxAccount, User
from src.core.models.apply import ApplyAnswer, ApplyDraft, PortalAccount
from src.core.models.mail import InboundRecruiterMessage
from src.jobify.apply import accounts, notify, runs
from src.jobify.apply.forms import portals
from tests.test_apply_drafts import _job, _user, ws  # noqa: F401  (pytest fixture)
from tests.test_apply_forms import browser, cand  # noqa: F401  (pytest fixtures)

WD_URL = "https://northwind.wd5.myworkdayjobs.com/en-US/External/job/Pune/Backend-Engineer_R1"
AGREE = "I agree to the Northwind Labs candidate privacy notice"
CERTIFY = "I certify that the information I provided is true"
WHY = "Why do you want to work at Northwind Labs?"

# ── a fictional Workday-shaped site ──────────────────────────────────────────────────────────────────

HEAD = '<!doctype html><html><head><meta charset="utf-8"><title>Northwind Labs Careers</title></head><body>'
POST_JS = """<script>
async function post(path, body) {
  const r = await fetch(path, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
  const data = await r.json();
  if (data.error) { const e = document.querySelector('[data-automation-id="errorMessage"]'); e.textContent = data.error; e.style.display = "block"; }
  else location.href = data.next;
}
function values() {
  const out = {};
  for (const el of document.querySelectorAll("input, textarea")) {
    if (el.type === "radio" || el.type === "checkbox") { if (el.checked) out[el.name || el.id] = el.value; }
    else out[el.id] = el.value;
  }
  for (const b of document.querySelectorAll('[aria-haspopup="listbox"]')) out[b.id] = b.textContent.trim();
  return out;
}
</script><div data-automation-id="errorMessage" role="alert" style="display:none"></div>"""
LISTBOX_JS = """<script>
let open = null;
const close = () => { if (open) { open.remove(); open = null; } };
for (const b of document.querySelectorAll('[aria-haspopup="listbox"]')) {
  b.addEventListener("click", () => {
    close();
    const ul = document.createElement("ul"); ul.setAttribute("role", "listbox");
    for (const o of b.dataset.options.split("|")) {
      const li = document.createElement("li"); li.setAttribute("role", "option"); li.textContent = o;
      li.addEventListener("click", () => { b.textContent = o; close(); });
      ul.appendChild(li);
    }
    b.after(ul); open = ul;
  });
}
document.addEventListener("keydown", (e) => { if (e.key === "Escape") close(); });
</script>"""

PAGES = {
    "/wd/job": '<h1>Backend Engineer</h1><a data-automation-id="adventureButton" href="/wd/choose">Apply</a>',
    "/wd/choose": '<a data-automation-id="applyManually" href="/wd/start">Apply Manually</a>',
    "/wd/signin": POST_JS + """<h2>Sign In</h2>
<label for="em">Email Address</label><input id="em" type="email" data-automation-id="email">
<label for="pw">Password</label><input id="pw" type="password" data-automation-id="password">
<div role="button" data-automation-id="signInSubmitButton"
  onclick="post('/wd/login', {email: em.value, password: pw.value})">Sign In</div>
<a data-automation-id="createAccountLink" href="/wd/create">Create Account</a>""",
    "/wd/create": POST_JS + f"""<h2>Create Account</h2>
<label for="em">Email Address</label><input id="em" type="email" data-automation-id="email">
<label for="pw">Password</label><input id="pw" type="password" data-automation-id="password">
<label for="pw2">Verify New Password</label><input id="pw2" type="password" data-automation-id="verifyPassword">
<label><input type="checkbox" id="agree" data-automation-id="createAccountCheckbox"> {AGREE}</label>
<div role="button" data-automation-id="createAccountSubmitButton"
  onclick="post('/wd/register', {{email: em.value, password: pw.value, verify: pw2.value, agree: agree.checked}})">Create Account</div>""",
    "/wd/page/1": POST_JS + """<div data-automation-id="applyFlowPage"><h2>My Information</h2>
<label for="country">Country*</label>
<button type="button" id="country" aria-haspopup="listbox" aria-required="true" data-options="India|United States of America|Germany">Select One</button>
<label for="fn">Given Name(s)*</label><input id="fn" type="text" aria-required="true">
<label for="ln">Family Name*</label><input id="ln" type="text" aria-required="true">
<label for="ph">Phone Number*</label><input id="ph" type="tel" aria-required="true">
<button type="button" data-automation-id="bottom-navigation-next-button" onclick="post('/wd/save/1', values())">Save and Continue</button>
</div>""" + LISTBOX_JS,
    "/wd/page/2": POST_JS + f"""<div data-automation-id="applyFlowPage"><h2>Application Questions</h2>
<label for="why">{WHY}*</label><textarea id="why" aria-required="true"></textarea>
<fieldset><legend>Have you previously worked for Northwind Labs?*</legend>
  <label><input type="radio" name="prev" value="Yes"> Yes</label><label><input type="radio" name="prev" value="No"> No</label></fieldset>
<label><input type="checkbox" id="certify" name="certify" value="yes" aria-required="true"> {CERTIFY}</label>
<button type="button" data-automation-id="bottom-navigation-next-button" onclick="post('/wd/save/2', values())">Save and Continue</button>
</div>""",
    "/wd/review": POST_JS + """<div data-automation-id="reviewJobApplicationPage"><h2>Review</h2>
<button type="button" data-automation-id="bottom-navigation-next-button" onclick="post('/wd/submit', {})">Submit</button></div>""",
    "/wd/done": "<h2>Thank you for applying to Northwind Labs. We have received your application.</h2>",
}


@pytest.fixture
def wd():
    state = SimpleNamespace(accounts={}, tokens={}, sessions=set(), posts=[], saved={}, submits=0, bad_phone=False)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _session(self):
            cookie = self.headers.get("Cookie") or ""
            return next((c.split("=", 1)[1] for c in cookie.split("; ") if c.startswith("wd=")), None) in state.sessions

        def _html(self, body, code=200):
            data = (HEAD + body + "</body></html>").encode()
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(data)

        def _redirect(self, to):
            self.send_response(302)
            self.send_header("Location", to)
            self.end_headers()

        def do_GET(self):
            u = urlparse(self.path)
            if u.path == "/wd/start":
                return self._redirect("/wd/page/1" if self._session() else "/wd/signin")
            if u.path == "/wd/verify":
                email = state.tokens.pop(parse_qs(u.query).get("token", [""])[0], None)
                if email:
                    state.accounts[email]["verified"] = True
                return self._html("<p>Your account is verified.</p>" if email else "<p>Invalid link</p>")
            if u.path.startswith("/wd/page/") or u.path == "/wd/review":
                if not self._session():
                    return self._redirect("/wd/signin")
            if u.path not in PAGES:
                return self._html("not found", 404)
            return self._html(PAGES[u.path])

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            path = urlparse(self.path).path
            state.posts.append(path)
            out, cookie = {}, None
            if path == "/wd/register":
                if not body.get("agree"):
                    out = {"error": "Accept the privacy notice."}
                elif body["password"] != body["verify"]:
                    out = {"error": "Passwords don't match."}
                else:
                    state.accounts[body["email"]] = {"password": body["password"], "verified": False}
                    token = secrets.token_hex(8)
                    state.tokens[token] = body["email"]
                    state.verify_link = f"{state.base}/wd/verify?token={token}"
                    out = {"next": "/wd/signin"}
            elif path == "/wd/login":
                acct = state.accounts.get(body.get("email"))
                if not acct or acct["password"] != body.get("password"):
                    out = {"error": "Wrong email address or password."}
                elif not acct["verified"]:
                    out = {"error": "Verify your email address first."}
                else:
                    sid = secrets.token_hex(8)
                    state.sessions.add(sid)
                    cookie, out = f"wd={sid}; Path=/", {"next": "/wd/page/1"}
            elif path.startswith("/wd/save/"):
                page = path.rsplit("/", 1)[1]
                if page == "1" and state.bad_phone:
                    out = {"error": "Enter a valid phone number."}
                else:
                    state.saved[page] = body
                    out = {"next": "/wd/page/2" if page == "1" else "/wd/review"}
            elif path == "/wd/submit":
                state.submits += 1
                out = {"next": "/wd/done"}
            data = json.dumps(out).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            if cookie:
                self.send_header("Set-Cookie", cookie)
            self.end_headers()
            self.wfile.write(data)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    state.base = f"http://127.0.0.1:{server.server_port}"
    state.url = f"{state.base}/wd/job"
    yield state
    server.shutdown()


ANSWERS = {"Country": "India", WHY: "Your billing platform is the work I want to do next.",
           "Have you previously worked for Northwind Labs?": "No"}


def _apply(wd, browser, login, *, answers=ANSWERS, agreed=(AGREE, CERTIFY), link=True):  # noqa: F811
    from src.jobify.apply.forms import workday_apply

    return workday_apply.apply(wd.url, cand(answers=dict(answers)), login, agreed=set(agreed),
                               wait_for_link=(lambda: getattr(wd, "verify_link", None)) if link else None,
                               browser=browser, receipt_wait_ms=4000)


def _login(status="new", email="asha.k3x9@mail.example.com", password="Aa1!" + "x" * 16):
    from src.jobify.apply.forms.workday_apply import Login

    return Login(email, password, status)


def test_new_account_every_page_and_one_submit(wd, browser):  # noqa: F811
    login = _login()
    out = _apply(wd, browser, login)
    assert out.status == "submitted", out.detail
    assert out.clicked and "Thank you for applying" in out.receipt["text"]
    assert login.status == out.account == "verified" and out.pages == 2
    assert wd.accounts[login.email]["password"] == login.password            # the inbox address, the vault password
    assert wd.saved["1"] == {"country": "India", "fn": "Asha", "ln": "Rao", "ph": wd.saved["1"]["ph"]}
    assert wd.saved["2"]["why"] == ANSWERS[WHY] and wd.saved["2"]["prev"] == "No" and wd.saved["2"]["certify"] == "yes"
    assert wd.submits == 1 and wd.posts.count("/wd/submit") == 1


def test_agreement_on_the_account_page_is_never_ticked_for_the_candidate(wd, browser):  # noqa: F811
    login = _login()
    out = _apply(wd, browser, login, agreed=())
    assert out.status == "needs" and login.status == "new"
    assert [q["label"] for q in out.questions] == [AGREE] and out.questions[0]["status"] == "ask"
    assert wd.posts == [] and wd.accounts == {}                               # no account was made


def test_unanswered_question_stops_before_that_page_is_saved(wd, browser):  # noqa: F811
    answers = {k: v for k, v in ANSWERS.items() if k != WHY}
    out = _apply(wd, browser, _login(), answers=answers)
    assert out.status == "needs" and out.pages == 1 and not out.clicked
    asked = {q["label"]: q for q in out.questions}
    assert asked[WHY]["status"] == "ask" and asked["Have you previously worked for Northwind Labs?"]["value"] == "No"
    assert "2" not in wd.saved and wd.submits == 0


def test_agreement_on_a_page_needs_the_candidates_tick(wd, browser):  # noqa: F811
    out = _apply(wd, browser, _login(), agreed=(AGREE,))
    assert out.status == "needs" and {q["label"] for q in out.questions if q["status"] == "ask"} == {CERTIFY}
    assert "2" not in wd.saved and wd.submits == 0


def test_existing_login_signs_in_without_a_new_account(wd, browser):  # noqa: F811
    login = _login("verified")
    wd.accounts[login.email] = {"password": login.password, "verified": True}
    out = _apply(wd, browser, login, agreed=(CERTIFY,))
    assert out.status == "submitted", out.detail
    assert "/wd/register" not in wd.posts and wd.submits == 1


def test_wrong_password_or_missing_verification_submits_nothing(wd, browser):  # noqa: F811
    wd.accounts["asha.k3x9@mail.example.com"] = {"password": "Other1!password", "verified": True}
    out = _apply(wd, browser, _login("verified"))
    assert out.status == "failed" and "Wrong email" in out.detail and wd.submits == 0

    login = _login(email="new.one@mail.example.com")
    out = _apply(wd, browser, login, link=False)
    assert out.status == "failed" and "verification email" in out.detail
    assert login.status == "created" and wd.submits == 0                     # the next send signs in after verifying


def test_a_page_error_stops_the_send(wd, browser):  # noqa: F811
    wd.bad_phone = True
    out = _apply(wd, browser, _login())
    assert out.status == "failed" and "valid phone" in out.detail and wd.submits == 0 and not out.clicked


# ── service: one approval, credits, needs, notifications, the vault ──────────────────────────────────

@pytest.fixture
def vault(monkeypatch):
    monkeypatch.setattr(settings, "token_encryption_key", Fernet.generate_key().decode())
    monkeypatch.setattr(settings, "inbox_domain", "mail.example.com")


def _consent(ws, h, kind="portal_accounts"):  # noqa: F811
    assert ws.client.put(f"/api/apply/consents/{kind}", headers=h, json={"granted": True, "version": "1"}).status_code == 200


def _stub(monkeypatch, result, seen=None):
    from src.jobify.apply.forms import workday_apply

    seen = seen if seen is not None else {}

    def apply(url, candidate, login, agreed=None, wait_for_link=None, authorize=None):
        authorize()
        seen.update(url=url, cand=candidate, login=login, agreed=agreed, waiter=wait_for_link)
        login.status = result.get("account", login.status)
        return workday_apply.Result(**{k: v for k, v in result.items() if k != "account"}, account=login.status)

    monkeypatch.setattr(runs, "_workday_engine", lambda: SimpleNamespace(Login=workday_apply.Login, apply=apply))
    return seen


def test_one_tap_needs_both_consents_https_workday_and_confirm(ws, vault):  # noqa: F811
    h, _ = _user(ws)
    job = _job(ws, WD_URL)
    assert ws.client.post("/api/apply/workday", headers=h, json={"jobId": job.id, "confirm": True}).json()["error"]["code"] == "CONSENT_REQUIRED"
    _consent(ws, h)
    assert ws.client.post("/api/apply/workday", headers=h, json={"jobId": job.id, "confirm": False}).status_code == 422
    assert ws.client.post("/api/apply/workday", headers=h, json={"jobId": job.id, "confirm": "true"}).status_code == 422
    gh = _job(ws)
    assert ws.client.post("/api/apply/workday", headers=h, json={"jobId": gh.id, "confirm": True}).json()["error"]["code"] == "UNSUPPORTED_PORTAL"
    plain = _job(ws, WD_URL.replace("https://", "http://"))
    assert ws.client.post("/api/apply/workday", headers=h, json={"jobId": plain.id, "confirm": True}).json()["error"]["code"] == "UNSUPPORTED_PORTAL"
    assert ws.client.post("/api/apply/drafts", headers=h, json={"jobId": job.id}).json()["error"]["code"] == "UNSUPPORTED_PORTAL"
    assert ws.queued == []


def test_one_tap_charges_once_queues_the_send_and_makes_the_login(ws, vault):  # noqa: F811
    h, user = _user(ws)
    _consent(ws, h)
    job = _job(ws, WD_URL)
    r = ws.client.post("/api/apply/workday", headers=h, json={"jobId": job.id, "confirm": True})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["status"] == "submitting" and d["creditsCharged"] == 10 and d["portal"] == "workday"
    assert ws.queued == [("src.tasks.submit_apply_draft", [d["id"]])]
    ws.db.refresh(user)
    assert user.credits_balance == 40
    again = ws.client.post("/api/apply/workday", headers=h, json={"jobId": job.id, "confirm": True}).json()
    assert again["id"] == d["id"] and len(ws.queued) == 1                    # a double tap charges nothing more
    acct = ws.db.query(PortalAccount).one()
    assert acct.site == "northwind.wd5.myworkdayjobs.com" and acct.status == "new"
    assert acct.login_email.endswith("@mail.example.com") and acct.login_email != user.email
    assert len(accounts.password_of(acct)) == 20 and accounts.password_of(acct) not in acct.password_encrypted


def test_send_submits_records_the_application_and_notifies(ws, vault, monkeypatch):  # noqa: F811
    h, user = _user(ws)
    _consent(ws, h)
    job = _job(ws, WD_URL)
    d = ws.client.post("/api/apply/workday", headers=h, json={"jobId": job.id, "confirm": True}).json()
    mails = []
    monkeypatch.setattr(notify.inbox, "sending_configured", lambda: True)
    monkeypatch.setattr(notify.inbox, "_smtp_send", lambda msg: mails.append(msg))
    seen = _stub(monkeypatch, {"status": "submitted", "receipt": {"url": "x", "text": "Thank you for applying"},
                               "clicked": True, "account": "verified", "pages": 2})
    assert runs.submit(ws.db, d["id"]) == "submitted"
    assert seen["login"].email == ws.db.query(PortalAccount).one().login_email
    assert seen["cand"].first_name == "Asha" and seen["cand"].resume_path.endswith(".pdf")
    assert ws.db.query(PortalAccount).one().status == "verified"
    assert ws.db.query(Application).filter_by(user_id=user.id, source="auto_apply").count() == 1
    ws.db.refresh(user)
    assert user.credits_balance == 40
    subjects = [m["Subject"] for m in mails]
    assert subjects == ["Your application to Northwind Labs is being submitted", "Your application to Northwind Labs was submitted"]
    assert all(m["To"] == user.email for m in mails) and all("password" not in m.get_content().lower() for m in mails)
    assert runs.submit(ws.db, d["id"]) == "skipped"                          # never a second send


@pytest.mark.parametrize("requested", [False, True])
def test_needs_round_trip_restores_credits_and_sends_the_answers(ws, vault, monkeypatch, requested):  # noqa: F811
    h, user = _user(ws)
    _consent(ws, h)
    job = _job(ws, WD_URL)
    path, target = ("/api/apply/drafts", {"apply": True}) if requested else ("/api/apply/workday", {"confirm": True})
    d = ws.client.post(path, headers=h, json={"jobId": job.id, **target}).json()
    questions = [
        {"label": WHY, "kind": "textarea", "required": True, "status": "ask", "source": "", "value": None, "reason": "",
         "guessed": False, "matched": "", "options": []},
        {"label": CERTIFY, "kind": "checkbox", "required": True, "status": "ask", "source": "", "value": None,
         "reason": "agreement boxes are ticked only by you", "guessed": False, "matched": "", "options": [CERTIFY]},
        {"label": "Given Name(s)", "kind": "text", "required": True, "status": "filled", "source": "profile:first_name",
         "value": "Asha", "reason": "", "guessed": False, "matched": "", "options": []},
    ]
    _stub(monkeypatch, {"status": "needs", "detail": "Workday asks a question Jingalala has no answer for.",
                        "questions": questions, "account": "verified", "pages": 1})
    assert runs.submit(ws.db, d["id"]) == ("awaiting_answers" if requested else "review")
    ws.db.refresh(user)
    assert user.credits_balance == 50                                         # restored
    d = ws.client.get(f"/api/apply/drafts/{d['id']}", headers=h).json()
    assert d["missing"] == [WHY, CERTIFY] and d["error"]
    d = ws.client.put(f"/api/apply/drafts/{d['id']}/fields", headers=h, json={"revision": d["revision"], "values": [
        {"index": 0, "value": "Your billing platform."}, {"index": 1, "value": CERTIFY}]}).json()
    if requested:
        assert d["status"] == "submitting"
    else:
        d = ws.client.post(f"/api/apply/drafts/{d['id']}/approve", headers=h, json={"revision": d["revision"]}).json()
        assert d["status"] == "approved"
    assert ws.db.query(ApplyAnswer).filter_by(user_id=user.id, question_text=WHY).one().approved   # saved for next time
    assert ws.db.query(ApplyAnswer).filter_by(user_id=user.id, question_text=CERTIFY).first() is None  # ticks never saved
    if not requested:
        r = ws.client.post(f"/api/apply/drafts/{d['id']}/submit", headers=h, json={"revision": d["revision"], "confirm": True})
        assert r.status_code == 200, r.text
    seen = _stub(monkeypatch, {"status": "submitted", "receipt": {"text": "Thank you for applying"}, "clicked": True})
    assert runs.submit(ws.db, d["id"]) == "submitted"
    assert seen["cand"].answers[WHY] == "Your billing platform." and seen["agreed"] == {CERTIFY}


@pytest.mark.parametrize(("status", "clicked", "final"), [("failed", False, "failed"), ("failed", True, "unverified"),
                                                         ("unverified", True, "unverified")])
def test_results_other_than_submitted_restore_credits(ws, vault, monkeypatch, status, clicked, final):  # noqa: F811
    h, user = _user(ws)
    _consent(ws, h)
    d = ws.client.post("/api/apply/workday", headers=h, json={"jobId": _job(ws, WD_URL).id, "confirm": True}).json()
    _stub(monkeypatch, {"status": status, "detail": "x", "clicked": clicked})
    assert runs.submit(ws.db, d["id"]) == final
    ws.db.refresh(user)
    assert user.credits_balance == 50


def test_no_notification_to_a_placeholder_address(ws, vault, monkeypatch):  # noqa: F811
    mails = []
    monkeypatch.setattr(notify.inbox, "sending_configured", lambda: True)
    monkeypatch.setattr(notify.inbox, "_smtp_send", lambda msg: mails.append(msg))
    d = ApplyDraft(id=1, job_id=None, status="submitted")
    assert not notify.being_submitted(ws.db, d, User(email="abc@auth.user"))
    assert notify.being_submitted(ws.db, d, User(email="asha@example.com")) and len(mails) == 1
    monkeypatch.setattr(notify.inbox, "_smtp_send", lambda msg: (_ for _ in ()).throw(OSError("smtp down")))
    assert not notify.result(ws.db, d, User(email="asha@example.com"))          # best effort, never raises


def test_verification_link_only_from_the_owners_inbox_and_the_same_host(ws, vault):  # noqa: F811
    h, alice = _user(ws)
    hb, bob = _user(ws, "bob")
    acct = accounts.get_or_create(ws.db, alice, "workday", WD_URL)
    since = datetime.utcnow() - timedelta(minutes=1)
    mine = ws.db.query(MailboxAccount).filter_by(user_id=alice.id).one()
    theirs = accounts.get_or_create(ws.db, bob, "workday", WD_URL)
    bob_box = ws.db.query(MailboxAccount).filter_by(user_id=bob.id).one()

    def mail(box, body):
        ws.db.add(InboundRecruiterMessage(mailbox_id=box.id, body_text=body, received_at=datetime.utcnow(), classified_intent="OTHER",
                                          sender_email="noreply@myworkday.com", subject="Verify"))
        ws.db.commit()

    mail(bob_box, "https://northwind.wd5.myworkdayjobs.com/en-US/External/activate/bob")
    mail(mine, "Click https://evil.example/verify?x=1 or http://northwind.wd5.myworkdayjobs.com/verify/plain")
    assert accounts.verification_link(ws.db, acct, since) is None
    mail(mine, "Verify: https://northwind.wd5.myworkdayjobs.com/en-US/External/activate/abc123).")
    assert accounts.verification_link(ws.db, acct, since) == "https://northwind.wd5.myworkdayjobs.com/en-US/External/activate/abc123"
    assert accounts.verification_link(ws.db, theirs, since).endswith("/activate/bob")


def test_logins_are_private_revealed_only_to_the_owner_and_forgotten_on_revoke(ws, vault):  # noqa: F811
    h, alice = _user(ws)
    hb, _ = _user(ws, "bob")
    _consent(ws, h)
    acct = accounts.get_or_create(ws.db, alice, "workday", WD_URL)
    items = ws.client.get("/api/apply/accounts", headers=h).json()["items"]
    assert [i["site"] for i in items] == ["northwind.wd5.myworkdayjobs.com"] and "password" not in items[0]
    assert ws.client.get("/api/apply/accounts", headers=hb).json()["items"] == []
    assert ws.client.post(f"/api/apply/accounts/{acct.id}/reveal", headers=hb).status_code == 404
    shown = ws.client.post(f"/api/apply/accounts/{acct.id}/reveal", headers=h).json()
    assert shown["password"] == accounts.password_of(acct)
    assert ws.client.put("/api/apply/consents/portal_accounts", headers=h, json={"granted": False, "version": "1"}).status_code == 200
    assert ws.db.query(PortalAccount).count() == 0


def test_site_keys_and_passwords():
    assert accounts.site_key(WD_URL) == "northwind.wd5.myworkdayjobs.com"
    assert accounts.site_key("https://wd3.myworkdaysite.com/recruiting/Acme/External/job/X") == "wd3.myworkdaysite.com/recruiting/acme"
    for _ in range(20):
        p = accounts.new_password()
        assert len(p) == 20 and any(c.isupper() for c in p) and any(c.islower() for c in p)
        assert any(c.isdigit() for c in p) and any(c in accounts.SYMBOLS for c in p)
    assert portals.ONE_TAP == ("workday",) and "workday" not in portals.SUBMITTABLE
