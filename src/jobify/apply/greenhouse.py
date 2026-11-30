"""Greenhouse Job Board integration for boards that authorize Jingalala."""

import re
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urlsplit

import httpx

from src.core.config import settings

BOARD_HOSTS = {"boards.greenhouse.io", "job-boards.greenhouse.io"}
POST_PATH = re.compile(r"/([a-zA-Z0-9_-]{1,100})/jobs/([1-9][0-9]{0,17})/?")
CUSTOM_FIELD = re.compile(r"question_[0-9]{1,20}")
CONTACT_FIELDS = {"first_name", "last_name", "email", "phone", "resume_text", "cover_letter_text"}
TEXT_TYPES = {"input_text", "textarea"}
SELECT_TYPES = {"multi_value_single_select", "multi_value_multi_select"}


class FormUnavailableError(Exception):
    """A provider error safe to report to the applicant."""


@dataclass(frozen=True, slots=True)
class Posting:
    board: str
    job_id: int

    @property
    def api_url(self) -> str:
        return f"https://boards-api.greenhouse.io/v1/boards/{self.board}/jobs/{self.job_id}"


def posting_for(url: str | None) -> Posting | None:
    try:
        parts = urlsplit(url or "")
        if parts.scheme != "https" or parts.netloc.lower() not in BOARD_HOSTS:
            return None
    except ValueError:
        return None
    match = POST_PATH.fullmatch(parts.path)
    if not match or match[1].lower() == "internal":
        return None
    return Posting(match[1], int(match[2]))


def enabled(posting: Posting | None) -> bool:
    return bool(posting and posting.board in settings.apply_greenhouse_boards)


def _field(raw: dict) -> dict | None:
    name, kind = raw["name"], raw["type"]
    if kind == "multi_value_multi_select":
        name = name.removesuffix("[]")
    if name not in CONTACT_FIELDS and not CUSTOM_FIELD.fullmatch(name):
        return None
    if kind in TEXT_TYPES:
        return {"name": name, "type": "textarea" if kind == "textarea" else "text", "options": []}
    if kind not in SELECT_TYPES or name in CONTACT_FIELDS:
        return None
    options = [{"value": str(opt["value"]), "label": str(opt["label"]), "providerValue": opt["value"]} for opt in raw["values"]]
    if not options or len({opt["value"] for opt in options}) != len(options):
        return None
    return {"name": name, "type": "multiple" if kind == "multi_value_multi_select" else "select", "options": options}


def read_form(client: httpx.Client, posting: Posting) -> dict:
    try:
        response = client.get(posting.api_url, params={"questions": "true"}, follow_redirects=False)
        response.raise_for_status()
        data = response.json()
        return _form(posting, data)
    except (httpx.HTTPError, KeyError, ValueError, TypeError, AttributeError, IndexError) as exc:
        raise FormUnavailableError("The employer form is unavailable. Open the posting to check it.") from exc


def _form(posting: Posting, data: dict) -> dict:
    if data["id"] != posting.job_id or not data["internal_job_id"]:
        raise FormUnavailableError("This employer posting is unavailable.")
    deadline = data.get("application_deadline")
    if deadline and datetime.fromisoformat(deadline) <= datetime.now(UTC):
        raise FormUnavailableError("The application deadline has passed.")
    questions = data["questions"]
    if not isinstance(questions, list) or len(questions) > 100:
        raise FormUnavailableError("This employer form uses an unsupported format.")

    fields, blocked, seen = [], [], set()
    for question in questions:
        label = str(question["label"])
        required = question["required"]
        supported = [parsed for raw in question["fields"] if (parsed := _field(raw)) is not None]
        if len(supported) == 1:
            item = supported[0]
            if item["name"] in seen:
                raise FormUnavailableError("This employer form contains duplicate fields.")
            item.update(label=label, required=required or item["name"] in {"first_name", "last_name", "email"})
            fields.append(item)
            seen.add(item["name"])
        elif required:
            blocked.append(label)
    if not {"first_name", "last_name", "email"} <= seen:
        blocked.append("Applicant contact fields")
    if _requires_manual_questions(data):
        blocked.append("Employer consent, disclosures, or location")
    return {"title": str(data["title"]), "company": str(data.get("company_name") or ""),
            "deadline": deadline, "fields": fields, "blocked": blocked}


def _requires_manual_questions(data: dict) -> bool:
    consent_flags = ("requires_consent", "requires_processing_consent", "requires_retention_consent",
                     "requires_demographic_data_consent")
    return (
        bool(data.get("include_ai_disclaimer"))
        or any(item.get("required") for item in (data.get("location_questions") or []))
        or any(item.get("required") for item in (data.get("compliance") or []))
        or any(item.get("required") for item in (data.get("demographic_questions") or {}).get("questions", []))
        or any(any(rule.get(flag) for flag in consent_flags) for rule in (data.get("data_compliance") or []))
    )


def send_application(client: httpx.Client, posting: Posting, key: str, form: dict, fields: dict) -> dict:
    """Return provider evidence only for an explicit success response."""
    payload = fields.copy()
    for field in form["fields"]:
        name = field["name"]
        if field["options"] and name in payload:
            options = {opt["value"]: opt["providerValue"] for opt in field["options"]}
            value = payload[name]
            payload[name] = [options[item] for item in value] if isinstance(value, list) else options[value]
    response = client.post(posting.api_url, json=payload, auth=(key, ""), follow_redirects=False)
    received = {}
    if response.status_code in (200, 201):
        with suppress(ValueError):
            received = response.json()
    if not isinstance(received, dict):
        received = {}
    accepted = received.get("success") is True
    remote_id = received.get("application_id")
    if accepted and isinstance(remote_id, (str, int)) and not isinstance(remote_id, bool):
        remote_id = str(remote_id) if re.fullmatch(r"[A-Za-z0-9_-]{1,120}", str(remote_id)) else None
    else:
        remote_id = None
    return {"accepted": accepted, "status": response.status_code, "reference": remote_id}
