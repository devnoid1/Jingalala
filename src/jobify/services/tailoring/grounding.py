"""Grounding: does a piece of generated resume text claim anything the candidate's profile doesn't back?

A model is allowed to reorder, trim and rephrase; it is not allowed to add facts. This module checks that, in code,
after every generation:

  names        capitalised names and acronyms (employers, products, people, places) not in the profile
  skills       tools and technologies from the skill vocabulary the profile never mentions, even in lowercase
  numbers      figures, percentages and years not in the profile (an "N+ years" claim is fine when N fits the
               candidate's total paid experience)
  credentials  "certified", "licensed", degrees and the like the profile doesn't hold
  weak         lines that share too little substance with the profile line they were written from

What counts as backing matters. Only the PROFILE (and the candidate's own highlights) backs a claim. The job
posting does not: copying "Kubernetes" or "10+ years" out of a posting must not make it true. The job's title, company
and location may be named, since a summary can say who the resume is for.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime

from .profile import Profile, claims_text, paid_years
from .skills import vocab_hits, vocab_key

_NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "hundred": 100,
}
_CALENDAR = frozenset(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december", "jan", "feb", "mar", "apr", "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"])
_NOT_NAMES = frozenset({"i", "i'm", "i’m", "i've", "i’ve", "i'd", "i’d", "i'll", "i’ll", "ok"})
_CREDENTIAL = re.compile(r"\b(certified|certification|certificate|licensed|licence|license|accredited|chartered)\b", re.I)
_CERT_WORDS = frozenset({"certified", "certification", "certificate"})
_DEGREE = re.compile(r"\b(ph\.?d|doctorate|doctoral|master'?s|bachelor'?s|mba|diploma)\b", re.I)

# "4,000+", "120k", "30%", "2.5", "12": a figure that isn't glued to letters (so "S3", "EC2" and "Python3" are skipped).
_NUMBER = re.compile(r"(?<![^\W_])(\d{1,3}(?:[,   ]\d{3})+|\d+(?:[.,]\d+)?)\s*(k|m|%|percent)?(?![^\W_])", re.I)
_YEARS = re.compile(r"(\d+)\+?[\s-]*(?:years?|yrs?)\b", re.I)
_WORD = re.compile(r"[^\W_](?:[^\W_]|[&'’.+#-])*")
_CAPITAL = re.compile(r"[^\W_](?:[^\W_]|[&'’+#-])*")
_SENTENCE_START = re.compile(r"(?:[.!?:;][\"”’)]?\s+|\n)\s*(?:[-*•·]\s+)?(?=\S)")

_STOP = frozenset(
    ["a", "an", "the", "and", "or", "of", "to", "in", "on", "for", "with", "by", "at", "as", "from", "into", "over", "using", "use", "used", "per", "via", "across", "within", "while", "that", "this", "these", "those", "is", "are", "was", "were", "be", "been", "being", "it", "its", "their", "his", "her", "our", "your", "we", "you", "they", "i", "also", "more", "most", "all", "each", "other", "such", "than", "then", "so", "can", "will", "would", "should", "could", "may", "might", "has", "have", "had", "do", "does", "did", "not", "no"])


def _trim(word: str, marks: str) -> str:
    end = len(word)
    while end > 0 and word[end - 1] in marks:
        end -= 1
    return word[:end]


def _stem(word: str) -> str:
    """A crude stem so "building" and "built"-style variants of one word compare equal: skills use their vocabulary name."""
    key = vocab_key(word)
    if key:
        return key.lower()
    for suffix in ("ing", "ed", "es", "s", "ly"):
        if len(word) > 5 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def figures(text: str) -> list[tuple[str, float, int]]:
    """(as written, value, offset) for every figure in a text, digits and small number words alike."""
    out: list[tuple[str, float, int]] = []
    for m in _NUMBER.finditer(text):
        digits, suffix = m.group(1), (m.group(2) or "").lower()
        if re.fullmatch(r"\d{1,3}(?:[,   ]\d{3})+", digits):
            value = float(re.sub(r"\D", "", digits))
        else:
            value = float(digits.replace(",", "."))
        out.append((m.group(0).strip(), value * {"k": 1_000, "m": 1_000_000}.get(suffix, 1), m.start()))
    for m in re.finditer(r"\b([a-z]+)\b", text, re.I):
        v = _NUMBER_WORDS.get(m.group(1).lower())
        if v is not None:
            out.append((m.group(1), float(v), m.start()))
    return out


def _starts(text: str) -> set[int]:
    return {0, *(m.end() for m in _SENTENCE_START.finditer(text.rstrip()))}


@dataclass
class Findings:
    names: list[str] = field(default_factory=list)
    skills: list[str] = field(default_factory=list)
    numbers: list[str] = field(default_factory=list)
    credentials: list[str] = field(default_factory=list)
    weak: list[str] = field(default_factory=list)

    def flagged(self) -> list[str]:
        """Everything that is a claim the profile doesn't back, once each, in a stable order."""
        seen: list[str] = []
        for item in (*self.names, *self.skills, *self.numbers, *self.credentials):
            if item not in seen:
                seen.append(item)
        return seen

    def clean(self) -> bool:
        return not self.flagged()


class Grounding:
    """Checks text against one candidate's profile (and, for names only, the job's title/company/location)."""

    def __init__(self, profile: Profile, job: dict | None = None, today: date | None = None):
        self.profile = profile
        self.claims = claims_text(profile)
        self._claims_lc = self.claims.lower()
        self._words = {_trim(w, ".'’") for w in _WORD.findall(self._claims_lc)}
        context = " ".join(str((job or {}).get(k) or "") for k in ("title", "company", "role", "location")).lower()
        self._context_lc = context
        self._context_words = {_trim(w, ".'’") for w in _WORD.findall(context)}
        self._claim_skills = vocab_hits(self.claims) | {k for k in (vocab_key(s.name) for s in profile.skills) if k}
        self.years = paid_years(profile, today or datetime.now(UTC).date())
        self._figures = {v for _, v, _ in figures(self.claims)}
        self._figures.add(float(self.years))
        self._claim_lines = [ln.lower() for ln in self.claims.splitlines() if ln.strip()]

    # ── individual checks ─────────────────────────────────────────────────────────────────────────────────

    def _backed_word(self, lower: str) -> bool:
        if lower in self._words or lower in self._context_words:
            return True
        if len(lower) >= 4:                                   # "kubernetes" inside "kubernetes-based"
            if lower in self._claims_lc or lower in self._context_lc:
                return True
            # a plain derived form of a word the profile uses: "dockerised", "caching", "pythonic"
            return any(len(w) >= 4 and lower.startswith(w) and len(lower) - len(w) <= 4 for w in self._words)
        return any(w.startswith(lower) or w.endswith(lower) for w in self._words if len(w) > len(lower))   # "api" in "fastapi"

    def names(self, text: str) -> list[str]:
        starts = _starts(text)
        out: list[str] = []
        for m in _CAPITAL.finditer(text):
            for n, part in enumerate(m.group(0).split("-")):               # "AI-driven" is checked as "AI" and "driven"
                if not part or not part[0].isupper():
                    continue
                word = _trim(re.sub(r"['’]s$", "", part), "'’")
                lower = word.lower()
                acronym = sum(1 for ch in word if ch.isupper()) >= 2       # PhD, MBA, UX: even at a sentence start
                if (n == 0 and m.start() in starts and not acronym) or lower in _NOT_NAMES or lower in _CALENDAR:
                    continue
                key = vocab_key(word)
                if self._backed_word(lower) or (key is not None and key in self._claim_skills):
                    continue
                if word not in out:
                    out.append(word)
        return out

    def skills(self, text: str) -> list[str]:
        return sorted(vocab_hits(text) - self._claim_skills)

    def numbers(self, text: str) -> list[str]:
        fine = [m.span() for m in _YEARS.finditer(text) if 0 < int(m.group(1)) <= self.years]
        out: list[str] = []
        for raw, value, at in figures(text):
            if any(a <= at < b for a, b in fine):
                continue
            if value in self._figures and self._in_context(text, raw, value, at):
                continue
            if re.fullmatch(r"[a-z]+", raw, re.I) and value <= 2:         # "one of the...", not a claim
                continue
            if raw not in out:
                out.append(raw)
        return out

    def _in_context(self, text: str, raw: str, value: float, at: int) -> bool:
        """The figure's value is in the profile; is it the SAME figure? "30%" is not "30 production bugs", and
        "9 engineers" is not "9 services": a percentage must sit beside a percentage, and the words next to the
        figure must appear in a profile line that holds that value."""
        if 1900 <= value <= 2100 and value == int(value):          # a year: its value is enough
            return True
        pct = "%" in raw or raw.lower().endswith("percent")
        before = [w for w in _WORD.findall(text[max(0, at - 40):at].lower()) if w not in _STOP][-2:]
        after = [w for w in _WORD.findall(text[at + len(raw):at + len(raw) + 40].lower()) if w not in _STOP][:2]
        near = {_stem(_trim(w, ".'’-")) for w in (*before, *after)}
        for line in self._claim_lines:
            held = [(r2, v2) for r2, v2, _ in figures(line) if v2 == value]
            if not held:
                continue
            if any(("%" in r2 or r2.lower().endswith("percent")) == pct for r2, _ in held) is False:
                continue
            words = {_stem(_trim(w, ".'’-")) for w in _WORD.findall(line)}
            if not near or near & words:
                return True
        return False

    def credentials(self, text: str) -> list[str]:
        """Credential words the profile doesn't back. Holding any certification backs "certified"; the certification's
        own name is still checked as a name. Degrees and licences must be in the profile themselves."""
        has_cert = any(c.name.strip() for c in self.profile.certifications)
        out: list[str] = []
        for rx in (_CREDENTIAL, _DEGREE):
            for m in rx.finditer(text):
                word = m.group(1)
                if has_cert and word.lower() in _CERT_WORDS:
                    continue
                if word.lower()[:6] not in self._claims_lc and word not in out:
                    out.append(word)
        return out

    def check(self, text: str) -> Findings:
        return Findings(self.names(text), self.skills(text), self.numbers(text), self.credentials(text))

    # ── how much of a line is the profile's own substance ─────────────────────────────────────────────────

    def _content(self, text: str) -> list[str]:
        words = (_trim(w, ".'’-") for w in _WORD.findall(text.lower()))
        return [_stem(w) for w in words if len(w) >= 3 and w not in _STOP and w not in self._context_words]

    def support(self, line: str, sources: list[str]) -> float | None:
        """Share of the line's content words found in its sources; None when the line is too short to judge."""
        words = self._content(line)
        if len(words) < 5:
            return None
        pool = {w for s in sources for w in self._content(s)}
        return sum(w in pool for w in words) / len(words)

    def weak_lines(self, lines: list[str], sources: list[list[str]], threshold: float = 0.4) -> list[str]:
        out = []
        for line, src in zip(lines, sources, strict=False):
            score = self.support(line, src)
            if score is not None and score < threshold and line not in src:
                out.append(line)
        return out
