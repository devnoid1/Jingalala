"""Plain data for one application form and what the dry run did with it."""

import hashlib
import json
from dataclasses import asdict, dataclass, field
from typing import Literal

Kind = Literal["text", "email", "tel", "url", "number", "date", "textarea", "select",
               "combobox", "listbox", "radio", "checkbox", "file", "unknown"]
Status = Literal["filled", "ask", "skipped", "failed", "unsupported"]


@dataclass
class FormField:
    """One question on the form. ``ref`` is the marker the reader stamped on the element."""

    ref: str
    label: str
    kind: Kind
    required: bool = False
    options: list[str] = field(default_factory=list)
    name: str = ""


@dataclass
class Fill:
    """The value chosen for a field and where it came from (``profile:<key>``, ``answers``, ``eeo``)."""

    value: str | None
    source: str
    reason: str = ""
    guessed: bool = False          # reused from a differently worded saved question: the candidate confirms it
    matched: str = ""              # that saved question


@dataclass
class FieldResult:
    label: str
    kind: str
    required: bool
    status: Status
    source: str = ""
    value: str | None = None
    reason: str = ""
    guessed: bool = False
    matched: str = ""
    options: list[str] = field(default_factory=list)


def signature(fields: list[FormField]) -> str:
    """Fingerprint of what the form asks (labels, types, required flags, options), in page order.

    A submission re-reads the form and refuses to send when this differs from what the candidate approved.
    """
    shape = [[f.label, f.kind, f.required, f.options] for f in fields]
    return hashlib.sha256(json.dumps(shape, ensure_ascii=False).encode()).hexdigest()


@dataclass
class Report:
    url: str
    portal: str | None
    ok: bool
    error: str = ""
    fields: list[FieldResult] = field(default_factory=list)
    blocked_requests: list[str] = field(default_factory=list)
    screenshot: str = ""
    signature: str = ""

    @property
    def summary(self) -> dict:
        req = [f for f in self.fields if f.required]
        return {
            "fields": len(self.fields),
            "required": len(req),
            "required_filled": sum(f.status == "filled" for f in req),
            "ask": sum(f.status == "ask" for f in self.fields),
            "guessed": sum(f.guessed and f.status == "filled" for f in self.fields),
            "failed": sum(f.status in ("failed", "unsupported") for f in self.fields),
            "blocked_requests": len(self.blocked_requests),
        }

    def to_dict(self) -> dict:
        out = asdict(self)
        out["summary"] = self.summary
        return out
