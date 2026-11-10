"""Skill vocabulary helpers: one place that knows "Postgres" is "PostgreSQL" and "k8s" is "Kubernetes".

Used by matching (does the profile show this skill?) and by grounding (does this text claim a skill the profile
doesn't have?). The vocabulary itself lives in resume_import.SKILL_VOCABULARY; names outside it still work for
exact (case-insensitive) comparison and word-boundary search.
"""

from __future__ import annotations

import re
from functools import lru_cache

from src.jobify.services.resume_import import SKILL_PATTERNS, SKILL_VOCABULARY

# Everyday English words that happen to be skill names. Never read as a claim from running prose.
AMBIGUOUS = frozenset({"Excel"})


def norm(text: str | None) -> str:
    """Lowercase, single-spaced form used for comparing names."""
    return " ".join((text or "").casefold().split())


@lru_cache(maxsize=2048)
def vocab_key(name: str) -> str | None:
    """The vocabulary entry a skill name belongs to ("postgres" -> "PostgreSQL"), or None when it isn't known."""
    n = norm(name)
    if not n:
        return None
    for key, alts in SKILL_VOCABULARY.items():
        if n == key.casefold():
            return key
        for alt in alts:
            if re.fullmatch(alt, n, re.I):
                return key
    return None


def same_skill(a: str, b: str) -> bool:
    if norm(a) == norm(b):
        return True
    ka, kb = vocab_key(a), vocab_key(b)
    return ka is not None and ka == kb


def vocab_hits(text: str) -> set[str]:
    """Vocabulary skills a text mentions (word-boundary, alias-aware, case-insensitive)."""
    return {k for k, rx in SKILL_PATTERNS.items() if k not in AMBIGUOUS and rx.search(text or "")}


def mentions(text: str, skill: str) -> bool:
    """Does `text` mention this skill? Uses the vocabulary's aliases when the skill is in it."""
    key = vocab_key(skill)
    if key is not None:
        return bool(SKILL_PATTERNS[key].search(text or ""))
    n = norm(skill)
    return bool(n) and re.search(rf"(?<![\w+#.]){re.escape(n)}(?![\w+#])", norm(text)) is not None
