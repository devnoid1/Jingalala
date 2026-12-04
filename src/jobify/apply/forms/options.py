"""Match a value to a dropdown option by meaning, not spelling, for the two cases forms ask most.

- **Durations** (notice period, availability, years of experience): "30 days" is the option "1 month", and it falls
  in "15-30 days" or "Less than 2 months". The value and each option are read as a number of days (a month is
  30 days, a year 365, "immediately" 0); an option can be a point, a range ("0-15 days", "1 to 2 months"), an upper
  bound ("less than", "up to", "within") or a lower bound ("more than", "90+ days"). A bare number takes the unit
  every numbered option shares.
- **Degrees**: "B.Tech" is "Bachelor's Degree", "MCA" is "Master's", "Ph.D" is "Doctorate". The value and each
  option are read as one level (high school, diploma, associate, bachelor, master, doctorate).

Exactly one option must match, or the answer is None and the candidate is asked: two ranges that both contain the
value ("15-30 days" and "30-60 days" for 30), or two options at the same level ("Master's" and "MBA" for "M.Tech"),
are never decided here. Anything this module can't read is None too, so the caller falls back to its own rules.
"""

from __future__ import annotations

import re

DAYS = {"day": 1, "week": 7, "month": 30, "year": 365}
UNIT = r"(day|week|month|year|yr|mo|wk)s?"
NUM = r"(\d+(?:\.\d+)?)"
NOW = re.compile(r"\b(immediate(ly)?|right away|asap|no notice|zero days?|currently not serving|not serving)\b", re.I)


def _unit(word: str | None) -> int | None:
    if not word:
        return None
    word = word.lower().rstrip("s")
    return DAYS.get({"yr": "year", "mo": "month", "wk": "week"}.get(word, word))


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").lower().replace("–", "-").replace("—", "-")).strip()


MORE = re.compile(r"\+|\b(more than|over|above|greater than|at least|minimum|beyond|or more)\b")
LESS = re.compile(r"\b(less than|under|below|up to|upto|within|max(imum)?|no more than|or less|fewer than)\b")


def duration(text: str, default_unit: int | None = None) -> tuple[float, float] | None:
    """(low, high) in days, inclusive; high may be inf. None when the text isn't a duration."""
    t = _clean(text)
    if t and NOW.search(t) and not re.search(r"\d", t):
        return (0.0, 0.0)
    units = re.findall(UNIT, t)
    unit = _unit(units[-1] if units else None) or default_unit
    if unit is None or not re.search(NUM, t):
        return None
    m = re.search(rf"{NUM}\s*(?:{UNIT})?\s*(?:-|to|and)\s*{NUM}\s*(?:{UNIT})?", t)
    if m:
        return (float(m.group(1)) * (_unit(m.group(2)) or unit), float(m.group(3)) * (_unit(m.group(4)) or unit))
    m = re.search(rf"{NUM}\s*(?:{UNIT})?", t)
    return _bounded(t, float(m.group(1)) * (_unit(m.group(2)) or unit))


def _bounded(t: str, n: float) -> tuple[float, float] | None:
    if MORE.search(t):
        return (n, float("inf"))
    if LESS.search(t):
        return (0.0, n)
    return None if len(re.findall(NUM, t)) > 1 else (n, n)      # several numbers we can't place: don't guess


def _shared_unit(options: list[str]) -> int | None:
    units = {_unit(u) for o in options if re.search(r"\d", o) for u in re.findall(UNIT, _clean(o))}
    units.discard(None)
    return units.pop() if len(units) == 1 else None


def match_duration(value: str, options: list[str]) -> str | None:
    v = duration(value, _shared_unit(options) if re.fullmatch(r"\s*\d+(\.\d+)?\s*", value or "") else None)
    if v is None or v[0] != v[1]:
        return None
    x = v[0]
    read = [(o, duration(o)) for o in options]
    points = [o for o, r in read if r and r[0] == r[1] == x]
    if len(points) == 1:
        return points[0]
    if points:
        return None
    hits = [o for o, r in read if r and r[0] != r[1] and r[0] <= x <= r[1]]
    return hits[0] if len(hits) == 1 else None


# ── degrees ──────────────────────────────────────────────────────────────────────────────────────────────

LEVELS: list[tuple[str, str]] = [   # (level, pattern on the text with dots and apostrophes removed)
    ("doctorate", r"\b(phd|doctorate|doctoral|doctor of|dphil|edd)\b"),
    ("master", r"\b(masters?|mtech|msc|mca|mba|mcom|mphil|mdes|llm|post ?graduate degree)\b"),
    ("bachelor", r"\b(bachelors?|btech|bsc|bca|bcom|bba|barch|bdes|llb|mbbs|bpharm|undergraduate degree|ug degree)\b"),
    ("associate", r"\b(associates?|as degree)\b"),
    ("diploma", r"\b(diploma|polytechnic)\b"),
    ("high school", r"\b(high school|secondary|hsc|ssc|12th|10th|ged|intermediate|class (10|12)|a levels?)\b"),
]


def _degree_text(text: str) -> str:
    return re.sub(r"[^\w\s]", " ", re.sub(r"(?<=\w)[.'’](?=\w)", "", (text or "").lower()).replace(".", ""))


# Two-letter abbreviations are English words too ("to be completed", "as well"): they count only as the first word.
SHORT = {"be": "bachelor", "bs": "bachelor", "ba": "bachelor", "me": "master", "ms": "master", "ma": "master", "aa": "associate"}


def degree_level(text: str) -> str | None:
    t = _degree_text(text)
    found = {level for level, pattern in LEVELS if re.search(pattern, t)}
    words = t.split()
    if words and words[0] in SHORT:
        found.add(SHORT[words[0]])
    return found.pop() if len(found) == 1 else None


def match_degree(value: str, options: list[str]) -> str | None:
    level = degree_level(value)
    if level is None:
        return None
    same = [o for o in options if degree_level(o) == level]
    if len(same) == 1:
        return same[0]
    v = set(_degree_text(value).split())
    exact = [o for o in same if set(_degree_text(o).split()) & v - {"degree", "in", "of", "s"}]
    return exact[0] if len(exact) == 1 else None


def match_meaning(value: str, options: list[str]) -> tuple[bool, str | None]:
    """(understood, option). ``understood`` is True when the value and some option are both durations or both
    degrees: then the answer here is final, and None means ask (the caller must not fall back to spelling,
    which would turn "5" into "5+ years" when "3-5 years" is also an option)."""
    unit = _shared_unit(options) if re.fullmatch(r"\s*\d+(\.\d+)?\s*", value or "") else None
    if duration(value, unit) is not None and any(duration(o) is not None for o in options):
        return True, match_duration(value, options)
    if degree_level(value) is not None and any(degree_level(o) is not None for o in options):
        return True, match_degree(value, options)
    return False, None


RANK = {level: i for i, (level, _) in enumerate(reversed(LEVELS))}     # high school 0 ... doctorate 5


def highest_degree(degrees: list[str]) -> str:
    """The highest of the candidate's own degree names, as written; "" when none can be placed."""
    placed = [(RANK[lv], d) for d in degrees if (lv := degree_level(d))]
    return max(placed, key=lambda x: x[0])[1].strip() if placed else ""
