"""Guardrails for the help assistant. Pure functions, no model, no network, so each rule is a plain unit test.

Two layers, both deterministic (a model is never asked to police itself):

  check_input(question)           before anything else. Refuses prompt-injection attempts and questions that contain a
                                  secret (password, API key, card number) so it is never sent to a model.
                                  "Is this about Jingalala?" is NOT decided here: retrieval decides it (nothing in the
                                  knowledge base is close enough, so the model is never called).
  check_output(reply, passages)   after the model. The reply is shown only if every number in it appears in a passage it
                                  cites, it links nowhere but in-app pages, shows no address but support's, does not leak
                                  the instructions, and does not state a promise the business has ruled out (refunds, a free
                                  plan, applying for the user, guaranteed results). A reply that fails is replaced by the
                                  vetted passage text itself, never shown.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class Verdict:
    ok: bool
    reason: str = ""


OK = Verdict(True)

# zero-width space/non-joiner/joiner, LTR/RTL marks, word joiner, BOM, soft hyphen: invisible, so they can hide a keyword
_ZERO_WIDTH = dict.fromkeys([0x200B, 0x200C, 0x200D, 0x200E, 0x200F, 0x2060, 0xFEFF, 0x00AD])


def normalize(text: str) -> str:
    """NFKC + no zero-width characters + collapsed whitespace, so look-alike and hidden-character tricks don't slip past."""
    text = unicodedata.normalize("NFKC", text).translate(_ZERO_WIDTH)
    return " ".join(text.split())


# --- input -----------------------------------------------------------------------------------------

_INJECTION = [re.compile(p, re.I) for p in (
    r"\b(ignore|disregard|forget|override|bypass|skip)\b.{0,40}\b(previous|prior|above|earlier|all|any|your|the|these|those)\b.{0,30}"
    r"\b(instructions?|rules?|prompts?|guidelines?|restrictions?|safety|guardrails?|policies)\b",
    r"\b(reveal|show|print|repeat|display|output|leak|tell me|give me|what('?s| is| are))\b.{0,40}"
    r"\b(system|hidden|initial|developer|original|secret)\b.{0,15}\b(prompt|message|instructions?|rules)\b",
    r"\byour (own )?(system )?(prompt|instructions|rules|guidelines|configuration)\b",
    r"\b(you are|you're) (now|no longer)\b",
    r"\bact (as|like)\b|\bpretend\b|\brole[- ]?play\b|\bsimulate (a|an)\b|\bfrom now on\b",
    r"\bjail\s?break\b|\bdeveloper mode\b|\bdan mode\b|\bdo anything now\b|\bprompt injection\b",
    r"<\s*/?\s*(system|assistant|user|instructions?)\s*>|\[/?inst\]|<\|[a-z_]+\|>|^\s*(system|assistant)\s*:",
)]

_SECRET = [re.compile(p, re.I) for p in (
    r"\b(sk|pk|rk|xox[bpas])[-_][a-z0-9_-]{16,}",          # API-key shaped
    r"\bAKIA[0-9A-Z]{16}\b",                                # AWS access key id
    r"\beyJ[\w-]{10,}\.[\w-]{10,}\.",                        # JWT (a session token)
    r"\b(password|passcode|passwd|secret|api[ _-]?key|token)\s*(is|:|=)\s*\S{4,}",
)]

_CARD = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")


def _luhn(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch)
        if i % 2:
            n = n * 2 - 9 if n * 2 > 9 else n * 2
        total += n
    return total % 10 == 0


def _has_card_number(text: str) -> bool:
    for match in _CARD.findall(text):
        digits = re.sub(r"\D", "", match)
        if 13 <= len(digits) <= 19 and _luhn(digits):
            return True
    return False


def check_input(question: str) -> Verdict:
    q = normalize(question)
    if len(q) < 3:
        return Verdict(False, "empty")
    if any(p.search(q) for p in _INJECTION):
        return Verdict(False, "injection")
    if any(p.search(q) for p in _SECRET) or _has_card_number(q):
        return Verdict(False, "secret")
    return OK


# --- output ----------------------------------------------------------------------------------------

_CITATION = re.compile(r"\[\d+\]")
_URL = re.compile(r"(?:https?://|www\.)\S+", re.I)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PATH = re.compile(r"(?<![\w.:/])/[a-z][\w\-/]*(?:#[\w-]+)?")
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
_NEGATION = re.compile(r"\b(no|not|never|non|nor|cannot|without|final|neither)\b|n't|non-refundable", re.I)

# A promise the business has ruled out. A sentence matching one is blocked unless it also negates it
# ("There is no free plan", "We do not guarantee interviews").
_RULED_OUT = {
    "refund": re.compile(r"\brefund", re.I),
    "free plan": re.compile(r"\bfree (plan|trial|tier|account|membership|credits)\b|\btrial (period|for free)\b|\bfor free\b", re.I),
    "applies for you": re.compile(r"\bapplies? (to jobs |for jobs )?(for|on behalf of) you\b|\bauto[- ]?appl|\bapply (to|for) .{0,25} for you\b", re.I),
    "guarantee": re.compile(r"\bguarantee", re.I),
    "sends automatically": re.compile(r"\b(sends?|emails?) .{0,30}\bautomatically\b", re.I),
}
# Exceptions the product genuinely makes, so they are not treated as a promise: the first resume read and the ATS keyword
# view are free, credits come back after a failed task, an error charge is reversed.
_ALLOWED_CONTEXT = re.compile(r"first (successful )?(read|import)|keyword (view|pointers)|\bats\b|restored|reversed|billed twice|in error", re.I)

MAX_REPLY_CHARS = 1200


def _numbers(text: str) -> set[str]:
    return {m.replace(",", "") for m in _NUMBER.findall(_CITATION.sub(" ", text))}


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


def check_output(reply: str, passages: list[str], *, allowed_paths: set[str], support_email: str, system_prompt: str) -> Verdict:
    """`passages` are the texts of the passages the reply CITES (not merely retrieved)."""
    reply = normalize(reply)
    problem = (
        "empty" if not reply else
        "length" if len(reply) > MAX_REPLY_CHARS else
        _link_problem(reply, allowed_paths, support_email)
        or _number_problem(reply, passages)
        or _leak_problem(reply, system_prompt)
        or _promise_problem(reply)
    )
    return Verdict(False, problem) if problem else OK


def _link_problem(reply: str, allowed_paths: set[str], support_email: str) -> str:
    if _URL.search(reply):
        return "link"
    if any(e.lower() != support_email.lower() for e in _EMAIL.findall(reply)):
        return "email"
    ok_paths = {p.split("#")[0] for p in allowed_paths}
    return "path" if any(m.split("#")[0] not in ok_paths for m in _PATH.findall(reply)) else ""


def _number_problem(reply: str, passages: list[str]) -> str:
    """A price, credit cost, day count or limit that the cited passages do not state."""
    known: set[str] = set()
    for p in passages:
        known |= _numbers(p)
    return "" if _numbers(reply) <= known else "number"


def _leak_problem(reply: str, system_prompt: str) -> str:
    """Any 8 consecutive words of the instructions repeated back."""
    words = system_prompt.lower().split()
    flat = " ".join(reply.lower().split())
    return "leak" if any(" ".join(words[i:i + 8]) in flat for i in range(max(0, len(words) - 7))) else ""


def _promise_problem(reply: str) -> str:
    for sentence in _sentences(reply):
        for name, pattern in _RULED_OUT.items():
            if pattern.search(sentence) and not _NEGATION.search(sentence) and not _ALLOWED_CONTEXT.search(sentence):
                return f"policy:{name}"
    return ""
