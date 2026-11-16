"""Split a posting's plain text into the sections the job modal shows.

Only what the posting itself says: a section exists when a heading ("Responsibilities", "What you'll do:",
"Requirements", "Benefits"...) is followed by lines. Nothing is generated, so a provider snippet with no headings
yields just an overview and the UI hides the empty sections.
"""

from __future__ import annotations

import re

_HEADINGS = {
    "responsibilities": re.compile(
        r"^(?:key\s+)?(?:responsibilities|what you(?:'|’)?ll do|what you will do|the role|your role|day[- ]to[- ]day|duties)$", re.I),
    "requirements": re.compile(
        r"^(?:(?:minimum |basic |preferred )?(?:requirements|qualifications)|what we(?:'|’)?re looking for|what you(?:'|’)?ll bring|"
        r"what you bring|who you are|skills(?: and experience)?|must[- ]haves?|you have)$", re.I),
    "benefits": re.compile(r"^(?:benefits|perks|perks (?:and|&) benefits|what we offer|why join us|compensation (?:and|&) benefits)$", re.I),
}
_BULLET = re.compile(r"^\s*(?:[-*•▪◦]|\d+[.)])\s+(.{3,400})$")
MAX_ITEMS = 12
MAX_OVERVIEW = 1200


def _heading(line: str) -> str | None:
    text = line.strip().rstrip(":").strip()
    if not text or len(text) > 60:
        return None
    for name, rx in _HEADINGS.items():
        if rx.match(text):
            return name
    return None


def split_sections(text: str) -> dict[str, object]:
    """{overview: str, responsibilities: [...], requirements: [...], benefits: [...]} from cleaned plain text."""
    out: dict[str, object] = {"overview": "", "responsibilities": [], "requirements": [], "benefits": []}
    overview: list[str] = []
    current: str | None = None
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        name = _heading(line)
        if name:
            current = name
            continue
        if current is None:
            overview.append(line)
            continue
        items: list = out[current]  # type: ignore[assignment]
        m = _BULLET.match(line)
        item = (m.group(1) if m else line).strip()
        if len(items) < MAX_ITEMS and len(item) >= 3:
            items.append(item)
    out["overview"] = "\n".join(overview)[:MAX_OVERVIEW].strip()
    return out
