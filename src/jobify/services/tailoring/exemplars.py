"""Shapes of strong resume lines, retrieved per line to show the small model what "good" looks like.

A 4B model writes far better lines when it sees two good examples of the shape it should produce (few-shot), but it
also copies whatever facts an example contains. So these patterns hold NO facts: <angle> slots describe what goes
there and [X] slots are numbers only the candidate knows. ats_review refuses any rewrite that still contains an
<angle> slot, and only keeps [X]-style placeholders for the user to fill in.

Retrieval is by tags (the line's issues and the job family), not embeddings: the library is small and the right
pick is a rule, not a similarity. To improve quality, add or sharpen patterns here; tests/test_ats_review.py checks
that none of them carries a concrete fact.
"""

from __future__ import annotations

import re

PATTERNS: list[tuple[frozenset[str], str]] = [
    (frozenset({"no_metric", "general"}), "Cut <cost or time> by [X%] by <what you changed>"),
    (frozenset({"no_metric", "general"}), "Grew <metric> from [A] to [B] in <period> by <action>"),
    (frozenset({"no_metric", "eng"}), "Reduced <latency, errors or build time> by [X%] by <technical change> in <system>"),
    (frozenset({"no_metric", "eng"}), "Shipped <feature> to [N users] with <tools>, <result>"),
    (frozenset({"no_metric", "eng"}), "Scaled <service> to [N requests/day] by <change>, keeping <quality bar>"),
    (frozenset({"no_metric", "data"}), "Automated <report or pipeline> with <tool>, saving [X hours] a week for <team>"),
    (frozenset({"no_metric", "data"}), "Built <model or analysis> that <decision it drove>, improving <metric> by [X%]"),
    (frozenset({"no_metric", "product"}), "Launched <feature> that lifted <metric> by [X%] across [N] customers"),
    (frozenset({"no_metric", "design"}), "Redesigned <flow>, raising <completion or conversion> by [X%]"),
    (frozenset({"no_metric", "sales"}), "Closed [$X] in new <segment> revenue by <approach>"),
    (frozenset({"no_metric", "marketing"}), "Increased <channel> conversions by [X%] through <campaign or change>"),
    (frozenset({"no_metric", "ops"}), "Streamlined <process>, cutting turnaround from [X] to [Y] days"),
    (frozenset({"weak_start", "general"}), "Led <project> from <start state> to <outcome>, <how>"),
    (frozenset({"weak_start", "general"}), "Built <thing> that <what it made possible>"),
    (frozenset({"weak_start", "eng"}), "Designed and built <system> with <tools> to <purpose>"),
    (frozenset({"weak_start", "general"}), "Owned <area> end to end: <scope>, <result>"),
    (frozenset({"keyword", "general"}), "Used <keyword> to <action>, <result>"),
    (frozenset({"keyword", "eng"}), "Built <component> in <keyword> that <result>"),
    (frozenset({"keyword", "data"}), "Modelled <data> in <keyword> so <team> could <decision>"),
    (frozenset({"long", "general"}), "<Verb> <what> by <how>, <result>"),
    (frozenset({"first_person", "general"}), "<Verb> <what> for <who>, <result>"),
    (frozenset({"filler", "general"}), "<Verb> <concrete thing you did>, <result it had>"),
    (frozenset({"short", "general"}), "<Verb> <what> for <who> using <how>, <result>"),
    (frozenset({"mentor", "general"}), "Mentored [N] <colleagues> on <topic>, <result for them or the team>"),
]

_FAMILIES = (
    ("data", r"\b(data|analyst|analytics|scientist|machine learning|ml|ai|bi)\b"),
    ("eng", r"\b(engineer|developer|programmer|devops|sre|architect|backend|frontend|full[- ]?stack|software|qa|sdet)\b"),
    ("product", r"\b(product manager|product owner|pm)\b"),
    ("design", r"\b(designer|ux|ui|design)\b"),
    ("sales", r"\b(sales|account executive|business development|bdr|sdr)\b"),
    ("marketing", r"\b(marketing|growth|seo|content|brand)\b"),
    ("ops", r"\b(operations|ops|supply|logistics|support|success)\b"),
)


def job_family(title: str) -> str:
    t = (title or "").lower()
    return next((fam for fam, rx in _FAMILIES if re.search(rx, t)), "general")


def pick(issues: list[str], family: str, k: int = 2, mentor: bool = False) -> list[str]:
    """The k patterns that best fit this line's issues and the job family."""
    want = set(issues) | ({"mentor"} if mentor else set())

    def rank(item: tuple[frozenset[str], str]) -> float:
        tags = item[0]
        return 2.0 * len(tags & want) + (1.0 if family in tags else 0.4 if "general" in tags else 0.0)

    ranked = sorted(PATTERNS, key=rank, reverse=True)
    return [p for tags, p in ranked if tags & want][:k] or [ranked[0][1]]
