"""The help knowledge base: every passage the assistant is allowed to answer from.

Three origins, all public text (no user data, no contact details):
  facts.json  generated from the website's own data files (`jobify/scripts/export-help-facts.mjs`): the FAQ the site
              shows, the two plans, the credit costs. The assistant quotes the same numbers the pricing page shows.
  guides.py   hand-written how-to / troubleshooting / tips for each screen.
Nothing else is ever indexed here. Retrieval returns these passages and the model may only rephrase them.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from src.jobify.help.guides import GUIDES
from src.jobify.rag.store import HELP_TYPE, Source

FACTS_PATH = Path(__file__).with_name("facts.json")


@dataclass(frozen=True)
class Passage:
    id: str
    title: str
    text: str
    link: str | None


@lru_cache(maxsize=1)
def facts() -> dict:
    return json.loads(FACTS_PATH.read_text(encoding="utf-8"))


def _money(v: float) -> str:
    return f"${v:g}"


def _plan_passages(f: dict) -> list[Passage]:
    out = []
    for p in f["plans"]:
        i = p["intro"]
        feats = "; ".join(x for x in p["features"] if x != "Same as Basic, plus")
        same = " It includes everything in Basic." if p["features"][0] == "Same as Basic, plus" else ""
        out.append(Passage(
            f"plan:{p['id']}", f"{p['name']} plan",
            f"The {p['name']} plan costs {_money(p['monthly'])} a month or {_money(p['yearly'])} a year ({f['policy']['currency']}, "
            f"taxes added at checkout) and includes {p['credits']:,} credits every month. New monthly subscribers pay "
            f"{_money(i['amount'])} for the first {i['days']} days, then {_money(p['monthly'])} a month unless they cancel "
            f"before the {i['days']} days end.{same} Features: {feats}.", "/pricing"))
    return out


def _limits_passage(f: dict) -> Passage:
    """How many tailored resumes each plan allows: the site's own feature lines ("Up to 50 tailored resumes a month"), pulled
    into one passage so a question about limits finds them (inside the plan passages they were outranked by the how-to guide)."""
    lines = [f"{p['name']}: {x}" for p in f["plans"] for x in p["features"] if "tailored resumes" in x.lower()]
    return Passage("plans:tailored-limits", "How many tailored resumes each plan allows",
                   "How many tailored resumes each plan allows per month. " + "; ".join(lines) + ".", "/pricing")


def _credit_passage(f: dict) -> Passage:
    lines = "; ".join(f"{c['label']}: {c['credits']} credits" for c in f["creditCosts"])
    return Passage("credits:costs", "What each credit action costs",
                   f"Credit costs: {lines}. The cost is shown before you spend it and credits are restored if the task fails.",
                   "/pricing#credits")


def _faq_passages(f: dict) -> list[Passage]:
    return [Passage(f"faq:{hashlib.sha256(x['q'].encode()).hexdigest()[:10]}", x["q"], f"{x['q']}\n{x['a']}", x["link"])
            for x in f["faq"]]


@lru_cache(maxsize=1)
def passages() -> tuple[Passage, ...]:
    f = facts()
    guides = [Passage(f"guide:{g.id}", g.title, f"{g.title}\n{g.text}", g.link) for g in GUIDES]
    return (*_faq_passages(f), *_plan_passages(f), _limits_passage(f), _credit_passage(f), *guides)


def sources() -> list[Source]:
    return [Source(HELP_TYPE, p.id, p.title, [p.text], {"link": p.link or ""}) for p in passages()]


def allowed_links() -> set[str]:
    """Every in-app path an answer may show (plus the support page)."""
    return {p.link for p in passages() if p.link} | {"/support", "/pricing", "/plans"}


def support_email() -> str:
    return facts()["supportEmail"]
