"""Turn on in-app replies and "new reply" emails: put the Brevo SMTP login on Vercel, after proving it works.

    python -m scripts.set_inbox_smtp            # dry run: logs in to the SMTP server, changes nothing
    python -m scripts.set_inbox_smtp --apply    # sets INBOX_SMTP_USERNAME / INBOX_SMTP_PASSWORD (and HOST if given) on jobify-api

The app counts sending as configured only when INBOX_DOMAIN, INBOX_SMTP_HOST, INBOX_SMTP_USERNAME and INBOX_SMTP_PASSWORD are
all set (src/jobify/mail/inbox.py: sending_configured). On Vercel only the host was set, so replies were off.

Put these in the repo's .env first (they are secrets: nothing is typed on a command line and nothing is printed except short
fingerprints):
    INBOX_SMTP_USERNAME   Brevo: SMTP & API > SMTP tab > "Login", e.g. 1234abc001@smtp-brevo.com
    INBOX_SMTP_PASSWORD   Brevo: the SMTP *key* you generate on that tab. It is NOT your Brevo account password.
    INBOX_SMTP_HOST       optional here; Brevo's is smtp-relay.brevo.com. Only set on Vercel when given.
    INBOX_SMTP_PORT       optional, default 587 (the app uses STARTTLS)

The check mirrors what the app does when it sends (connect, STARTTLS, log in) but sends no email. The sender domain for the
product inbox, mail.jingalala.work, is already authenticated in Brevo (SPF/DKIM/DMARC); this does not touch DNS.
Values take effect at the next deployment of the API.
"""

from __future__ import annotations

import argparse
import smtplib
import ssl
import sys

from scripts import dodo_go_live as gl

DEFAULT_HOST = "smtp-relay.brevo.com"
DEFAULT_PORT = 587


def check_login(host: str, port: int, username: str, password: str, *, smtp_class=smtplib.SMTP) -> tuple[bool, str]:
    """(ok, what happened). Connects, upgrades to TLS and logs in, the same steps as the app, and sends nothing."""
    try:
        with smtp_class(host, port, timeout=20) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            smtp.login(username, password)
        return True, "the server accepted the login"
    except smtplib.SMTPAuthenticationError as exc:
        return False, (f"the server rejected the login (code {exc.smtp_code}). Check the SMTP login and that the password is the SMTP "
                       "key, not your account password")
    except (smtplib.SMTPException, OSError) as exc:
        return False, f"could not complete the login: {type(exc).__name__}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--apply", action="store_true", help="really change Vercel (without it nothing is changed)")
    args = ap.parse_args(argv)
    print(f"Brevo SMTP for in-app replies: {'APPLYING' if args.apply else 'dry run, nothing will be changed'}\n")
    try:
        env_path = gl.ROOT / ".env"
        if not env_path.exists():
            raise gl.Abort(".env not found in the repo root")
        env = gl.read_env_file(env_path)
        missing = [n for n in ("INBOX_SMTP_USERNAME", "INBOX_SMTP_PASSWORD") if not env.get(n)]
        if missing:
            raise gl.Abort("set these in .env first: " + ", ".join(missing) + " (see the top of this script for where to find them)")
        username, password = env["INBOX_SMTP_USERNAME"], env["INBOX_SMTP_PASSWORD"]
        host = env.get("INBOX_SMTP_HOST") or DEFAULT_HOST
        try:
            port = int(env.get("INBOX_SMTP_PORT") or DEFAULT_PORT)
        except ValueError:
            raise gl.Abort("INBOX_SMTP_PORT in .env is not a number") from None
        if password == username or "@" in password:
            raise gl.Abort("INBOX_SMTP_PASSWORD looks like an email address or equals the login: it must be the SMTP key from Brevo")

        print(f"Logging in to {host}:{port} as {username.split('@')[0][:4]}... ({gl.fingerprint(username)}), no email is sent:")
        ok, why = check_login(host, port, username, password)
        print(f"  {'PASS' if ok else 'FAIL'}  {why}")
        if not ok:
            raise gl.Abort("nothing was set on Vercel because the login does not work")

        values = {"INBOX_SMTP_USERNAME": username, "INBOX_SMTP_PASSWORD": password}
        if env.get("INBOX_SMTP_HOST"):
            values["INBOX_SMTP_HOST"] = env["INBOX_SMTP_HOST"]
        if env.get("INBOX_SMTP_PORT"):
            values["INBOX_SMTP_PORT"] = env["INBOX_SMTP_PORT"]
        print("\nWill set on jobify-api (production):")
        for name, value in values.items():
            shown = value if name in ("INBOX_SMTP_HOST", "INBOX_SMTP_PORT") else f"<secret {gl.fingerprint(value)}>"
            print(f"  {name} = {shown}")
        if not args.apply:
            print("\nThe login works. Nothing was changed. Re-run with --apply to set these.")
            return 0
        print("\nApplying:")
        gl.apply_changes(gl.API_PROJECT_DIR, values)
        print("\nDone. Values apply at the next deployment: redeploy the API. Then a reply sent from the Inbox panel goes out through Brevo.")
        return 0
    except gl.Abort as exc:
        print(f"\nSTOPPED: {exc}\nNothing was changed.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
