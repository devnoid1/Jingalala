"""Characters that must never be stored or shown in a profile or portfolio.

PDF text extraction can hand back NUL characters (a font whose text is stored as UTF-16 comes out as "T\\x00r\\x00a\\x00..."),
and other control characters (a C1 control for a bullet glyph, a form feed between pages). One NUL in a stored string makes the
line unreadable, and PostgreSQL text columns refuse it outright.

- `strip_nul` is for raw extracted text. It removes ONLY NUL: the resume parser deliberately reads some other control
  characters as bullet markers (src/jobify/resume/tailoring/resume_parse.py), so those must survive until it has run.
- `clean_text` / `clean_data` are for what gets STORED (after parsing): they remove every control character except tab, line
  feed and carriage return, from one string or from every string inside nested dicts and lists.
"""

from __future__ import annotations

import re
from typing import Any

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")


def strip_nul(text: str) -> str:
    return text.replace("\x00", "")


def clean_text(text: str) -> str:
    return _CONTROL.sub("", text)


def clean_data(value: Any) -> Any:
    """`value` with clean_text applied to every string in it (dict values and list items, recursively)."""
    if isinstance(value, str):
        return clean_text(value)
    if isinstance(value, dict):
        return {k: clean_data(v) for k, v in value.items()}
    if isinstance(value, list):
        return [clean_data(v) for v in value]
    return value
