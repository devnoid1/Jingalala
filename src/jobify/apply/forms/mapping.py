"""Pick a value for each form field from the candidate's own data. Deterministic, no model.

Order: an approved answer whose normalised question equals the label, then the label rules
below, then a saved answer to a differently worded question (``answers.AnswerMatcher``, marked
``guessed`` for the candidate to confirm), then (for voluntary self-identification questions
only) the "decline to answer" option.
Anything else is ``ask`` when required and ``skipped`` when optional. A choice field is filled
only when the value matches exactly one of its options (by spelling, or by meaning for durations and
degrees: ``options.match_meaning``); otherwise it is ``ask`` too. Cover letters and
free-text essays are never written here.
"""

import re
from dataclasses import dataclass, field
from datetime import date

from src.core.application_questions import normalize_question

from .answers import AnswerMatcher, _places
from .fields import Fill, FormField
from .options import match_meaning
from .screening import PAY, incompatible_pay, screening


@dataclass
class Candidate:
    """What the dry run may use. Every value comes from the candidate; empty means unknown."""

    first_name: str = ""
    last_name: str = ""
    email: str = ""
    phone: str = ""
    location: str = ""
    country: str = ""
    linkedin: str = ""
    github: str = ""
    website: str = ""
    current_company: str = ""
    current_title: str = ""
    work_auth: str = ""
    sponsorship: bool | None = None
    relocate: bool | None = None
    notice_days: int | None = None
    salary: str = ""
    start_date: date | None = None
    degree: str = ""                  # the highest degree on their resume, as they wrote it ("B.Tech")
    resume_path: str = ""
    answers: dict[str, str] = field(default_factory=dict)
    details: dict = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict) -> "Candidate":
        known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        if isinstance(known.get("start_date"), str) and known["start_date"]:
            known["start_date"] = date.fromisoformat(known["start_date"])
        if "name" in data and not (known.get("first_name") or known.get("last_name")):
            first, _, last = str(data["name"]).strip().partition(" ")
            known["first_name"], known["last_name"] = first, last.strip()
        return cls(**known)

    @property
    def full_name(self) -> str:
        return " ".join(p for p in (self.first_name, self.last_name) if p)


def _yes_no(value: bool | None) -> str | None:
    return None if value is None else ("Yes" if value else "No")


# (pattern on the normalised label, how to read the value). The first match wins, so the
# specific patterns come before the general ones ("first name" before "name").
RULES: list[tuple[str, str]] = [
    (r"\b(first|given|preferred first) names?\b|^first$", "first_name"),
    (r"\b(last|family|sur) ?name\b|^last$", "last_name"),
    (r"^(full |legal |your )?name$|^name first and last|^full legal name", "full_name"),
    (r"\be ?mail\b", "email"),
    (r"\b(phone|mobile|contact number|whatsapp)\b", "phone"),
    (r"\blinkedin\b", "linkedin"),
    (r"\bgithub\b", "github"),
    (r"\b(website|portfolio|personal site|personal url|other website)\b", "website"),
    (r"\b(current|most recent) (company|employer|organisation|organization)\b|^company$|^current company", "current_company"),
    (r"\b(current|most recent) (title|role|job title|position)\b", "current_title"),
    (r"\bsponsor", "sponsorship"),
    (r"\brelocat", "relocate"),
    (r"\bnotice period\b", "notice"),
    (r"\b(salary|compensation|ctc|pay) (expectation|expectations|requirement|requirements|expected)\b"
     r"|\bexpected (salary|ctc|compensation)\b|\bdesired (salary|compensation)\b", "salary"),
    (r"\bhighest (level of )?(education|degree|qualification)\b|\b(education|qualification) level\b"
     r"|\blevel of (education|qualification)\b|^(degree|education|highest degree)$", "degree"),
    (r"\b(earliest )?start date\b|\bwhen can you start\b|\bavailable to start\b", "start_date"),
    (r"\b(authori[sz]ed|eligible|legally (allowed|able)) to work\b|\bwork authori[sz]ation\b|\bright to work\b", "work_auth"),
    (r"^(country( of residence)?|what country (are you|do you live)|current country)\b", "country"),
    (r"^(current )?(location|city)\b|\bwhere are you (currently )?(based|located)\b|\bcurrent location\b", "location"),
    (r"^(resume|cv|resumecv|resume cv)$|\bupload (your )?(resume|cv)\b|^attach (resume|cv)", "resume"),
]

EEO = re.compile(r"\b(gender|race|ethnicity|hispanic|latino|veteran|disability|sexual orientation|pronoun|transgender)\b")
DECLINE = re.compile(r"decline|prefer not|don.?t wish|do not wish|not to (say|answer|disclose)|rather not", re.I)
COVER = re.compile(r"\bcover letter\b")


def _rule_value(key: str, c: Candidate) -> str | None:
    if key == "full_name":
        return c.full_name or None
    if key in ("sponsorship", "relocate"):
        return _yes_no(getattr(c, key))
    if key == "notice":
        return None if c.notice_days is None else f"{c.notice_days} days"
    if key == "start_date":
        return c.start_date.isoformat() if c.start_date else None
    if key == "resume":
        return c.resume_path or None
    value = getattr(c, key, "")
    return value or None


def match_option(value: str, options: list[str]) -> str | None:
    """The one option that means ``value``, or None when it is missing or ambiguous."""
    v = normalize_question(value)
    if not v or not options:
        return None
    norm = [(o, normalize_question(o)) for o in options]
    exact = [o for o, n in norm if n == v]
    if len(exact) == 1:
        return exact[0]
    if v in ("yes", "no"):
        hits = [o for o, n in norm if n.split(" ", 1)[0] == v]
        return hits[0] if len(hits) == 1 else None
    understood, meant = match_meaning(value, options)      # "30 days" = "1 month", "B.Tech" = "Bachelor's Degree"
    if understood:
        return meant
    hits = [o for o, n in norm if n and (_within(v, n) or _within(n, v))]
    return hits[0] if len(hits) == 1 else None


def _within(part: str, whole: str) -> bool:
    """``part`` appears in ``whole`` as whole words ("1 month" is not inside "11 months")."""
    return re.search(rf"(?<!\w){re.escape(part)}(?!\w)", whole) is not None


def _rule_fill(label: str, c: Candidate) -> Fill | None:
    for pattern, key in RULES:
        if re.search(pattern, label):
            value = _rule_value(key, c)
            if value is None:
                return Fill(None, f"profile:{key}", "not in the candidate's profile")
            return Fill(value, f"profile:{key}")
    return None


def _similar_fill(question: str, matcher: AnswerMatcher | None) -> Fill | None:
    """A saved answer to a reworded question (guessed), or why the closest one was refused."""
    if matcher is None:
        return None
    hit = matcher.find(question)
    if hit is not None:
        if incompatible_pay(hit.question) or (PAY.search(question) and incompatible_pay("salary " + hit.answer)):
            return Fill(None, "", "saved pay uses different units")
        return Fill(hit.answer, f"answers~{hit.method}", f"same question as '{hit.question}' ({hit.score})",
                    guessed=True, matched=hit.question)
    if matcher.last_rejected is not None:
        r = matcher.last_rejected
        return Fill(None, "answers", f"close to '{r.question}', but {r.reason}")
    return None


def _protected_field(label, f, c):
    if incompatible_pay(f.label):
        return Fill(None, "", "pay units differ from the annual INR profile")
    if COVER.search(label):
        return Fill(None, "", "cover letters are written by the candidate")
    detail = screening(label, f, c)
    if (not detail and PAY.search(f.label) and re.search(r"₹|\b(?:inr|rupees?)\b", f.label, re.I)
            and c.salary and incompatible_pay("salary " + c.salary)):
        return Fill(None, "", "check the currency and period of your salary expectation")
    return detail


def _pick(label: str, f: FormField, c: Candidate, matcher: AnswerMatcher | None, index) -> Fill:
    """The value before the field's type is considered (``value`` None = nothing usable)."""
    answer = index.get(_answer_key(f.label, label))
    if answer:
        return Fill(answer, "answers")
    if detail := _protected_field(label, f, c):
        return detail
    rule = _rule_fill(label, c)
    if rule is not None and rule.value is not None:
        # Named locations require an exact saved answer. Residence alone cannot establish eligibility.
        if rule.source in ("profile:sponsorship", "profile:work_auth") and _places(f.label):
            return Fill(None, "", "confirm eligibility for the named location")
        return rule
    steps = (lambda: _similar_fill(f.label, matcher), lambda: rule, lambda: _eeo_fill(label, f))
    fill = next((x for x in (step() for step in steps) if x is not None), None)   # lazy: no model call after a hit
    return fill or Fill(None, "", "no rule or saved answer for this question")


def _eeo_fill(label: str, f: FormField) -> Fill | None:
    if not (EEO.search(label) and f.options):
        return None
    declines = [o for o in f.options if DECLINE.search(o)]
    if len(declines) == 1:
        return Fill(declines[0], "eeo", "voluntary question: declined by default")
    return Fill(None, "eeo", "voluntary question without a decline option")


def _fit(f: FormField, pick: Fill) -> Fill:
    """Make the picked value fit the control: an existing option, the resume file, never a consent box."""
    value, source = pick.value or "", pick.source
    if f.kind == "file":
        if source == "profile:resume":
            return pick
        return Fill(None, source, "only the resume file is attached in a dry run")
    is_choice = f.kind in ("select", "radio", "combobox", "listbox") or (f.kind == "checkbox" and len(f.options) > 1)
    if is_choice and not (f.kind == "combobox" and not f.options):   # combobox options appear on typing
        opt = match_option(value, f.options)
        if opt is None:
            return Fill(None, source, f"'{value}' is not one of the options")
        pick.value = opt
        return pick
    if f.kind == "checkbox":
        return Fill(None, source, "single checkboxes (consents) are ticked by the candidate")
    return pick


def _answer_key(question, label):
    # Punctuation removal merges e.g. ₹ and $. Keep unit-bearing questions distinct,
    # including slashes such as /hr, without changing stored answer-bank keys.
    if PAY.search(question):
        return "pay:" + " ".join(question.casefold().strip(" ?*").split())
    return label


def answer_index(c: Candidate) -> dict[str, str]:
    """Each form gets one snapshot, including any edits made since the last run."""
    return {_answer_key(q, normalize_question(q)): a for q, a in c.answers.items()}


def choose(f: FormField, c: Candidate, matcher: AnswerMatcher | None = None, *, index=None) -> Fill:
    label = normalize_question(f.label)
    if not label:
        return Fill(None, "", "the field has no label")
    pick = _pick(label, f, c, matcher, answer_index(c) if index is None else index)
    return pick if pick.value is None else _fit(f, pick)
