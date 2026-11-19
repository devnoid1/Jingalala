"""Resume review: line-by-line pointers that raise ONE resume's match for ONE job, without writing a new resume.

The user keeps their resume and its format. They get:
  * the ATS estimate now, and what it would be after the pointers (ats.py, deterministic)
  * which of their own lines proves each requirement (retrieval: the requirement lines and the resume lines are
    embedded with the RAG embedding model; plain word overlap when that server can't be reached)
  * for the lines that matter most for this job, a stronger version of THAT line, written by the small model one
    line at a time with two retrieved line patterns as examples (exemplars.py), and then checked in code:
      - grounding.py: no name, tool, number or credential the profile doesn't back
      - no tool this role doesn't show, no practice phrase ("mentored", "stakeholders") the line didn't have,
        unless it is a posting keyword this same role already shows
      - every figure in the original line survives; nothing names the employer being applied to
      - placeholders only as [X%] / [N users]: a number only the candidate knows is never invented
      - the line still says what the original said (word support), opens with an action verb, stays short
    A failed check is shown to the model once; a second failure drops the rewrite and the line gets a rule-based
    pointer instead. Nothing the profile doesn't back reaches the user as a suggestion.
  * rule-based pointers (ats.tips): role title, skills to show, keywords to add only if true, numbers, verbs.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from collections.abc import Callable
from datetime import UTC, datetime

from pydantic import BaseModel

from src.config import settings

from . import ats, exemplars, prompts
from .grounding import Grounding, figures
from .llm import JsonLLM, LLMBadOutputError, LLMUnavailableError
from .profile import Profile, plain
from .skills import norm, vocab_hits, vocab_key

log = logging.getLogger(__name__)

EVIDENCE_TASK = "Given a job requirement, retrieve the resume lines that show the candidate meets it"
PLACEHOLDER = re.compile(r"\[(?:[XNYABK#$€£₹~]|\d)[^\[\]]{0,24}\]")
_BRACKETS = re.compile(r"\[[^\[\]]*\]")
MAX_WORDS = 34
MIN_SUPPORT = 0.5
EVIDENCE_MIN = {"embeddings": 0.55, "lexical": 0.3}
PER_ENTRY = 3

ADVICE = {
    "weak_start": "Start with the action you took (Built, Led, Cut, Shipped) instead of describing the duty.",
    "no_metric": "Add the number you know: how many, how much, how fast, or how often.",
    "long": "Cut it to the result and how you got it, or split it into two lines.",
    "short": "Say what it was for and what changed because of it.",
    "first_person": "Drop “I” and “my”: resume lines start with the verb.",
    "filler": "Swap the buzzword for what you actually did.",
}

Embedder = Callable[[list[str], list[str]], tuple[list[list[float]], list[list[float]]]]


class _Rewrite(BaseModel):
    rewrite: str = ""
    why: str = ""


def default_embedder() -> Embedder | None:
    from src.jobify.rag import embeddings as emb

    if not emb.configured():
        return None
    return lambda queries, docs: (emb.embed_queries(queries, EVIDENCE_TASK), emb.embed_documents(docs))


def similarities(reqs: list[str], lines: list[str], embed: Embedder | None) -> tuple[list[list[float]], str]:
    """sims[r][l]: how well resume line l shows requirement r, and which method produced it."""
    if reqs and lines and embed is not None:
        try:
            q, d = embed(reqs, lines)
            return [[sum(a * b for a, b in zip(qv, dv, strict=False)) for dv in d] for qv in q], "embeddings"
        except Exception as exc:                       # never fail a paid review over retrieval: fall back
            log.info("evidence retrieval fell back to word overlap: %s", exc)
    return [[ats.lexical_similarity(r, ln) for ln in lines] for r in reqs], "lexical"


def allowed_keywords(line: dict, keywords: list[ats.Keyword]) -> list[str]:
    """Posting keywords this line may gain: ones the SAME role or project already shows (a linked skill or another of
    its lines). A skill listed only in Skills, or one the profile lacks, is never written into a line for the user."""
    out = []
    for k in keywords:
        if k.status == "missing" or ats.term_in(line["text"], k.term):
            continue
        if line["entryId"] in k.linked_to or line["entryId"] in k.shown_in:
            out.append(k.term)
    return out[:3]


def choose(lines: list[dict], allowed: list[list[str]], cap: int) -> list[int]:
    """The lines worth rewriting first: relevant to this job and with something to fix. At most PER_ENTRY per role."""
    scored = []
    for i, ln in enumerate(lines):
        issues = ln["issues"] + (["keyword"] if allowed[i] else [])
        if not issues:
            continue
        severity = sum(ats.SEVERITY.get(c, 0.3) for c in issues)
        scored.append((ln["relevance"] * 2 + severity + (0.3 if ln["kind"] == "role" else 0.0), -i, i))
    scored.sort(reverse=True)
    picked: list[int] = []
    per: dict[str, int] = {}
    for _, _, i in scored:
        entry = lines[i]["entryId"]
        if per.get(entry, 0) >= PER_ENTRY:
            continue
        picked.append(i)
        per[entry] = per.get(entry, 0) + 1
        if len(picked) >= cap:
            break
    return picked


def tidy(text: str) -> str:
    text = re.sub(r"^[\s\-*•·▪◦]+", "", (text or "").replace("—", ", ").replace("–", "-"))
    return " ".join(text.split()).strip().rstrip(".")


def _shape_problems(text: str) -> list[str]:
    problems: list[str] = []
    if "<" in text or ">" in text:
        problems.append("it left a <slot> from the patterns in")
    brackets = _BRACKETS.findall(text)
    holders = [b for b in brackets if PLACEHOLDER.fullmatch(b)]
    if len(holders) != len(brackets):
        problems.append("square brackets may only hold a number placeholder such as [X%] or [N users]")
    if len(holders) > 2:
        problems.append("use at most one placeholder")
    if len(text.split()) > MAX_WORDS:
        problems.append(f"it is {len(text.split())} words long; keep it to 28")
    return problems


def check_rewrite(g: Grounding, original: str, text: str, allowed: list[str], company: str | None) -> list[str]:
    """Why this rewrite can't be shown ([] = it can). Placeholders are set aside before the fact checks."""
    if not text:
        return ["the rewrite was empty"]
    if norm(text) == norm(original):
        return ["the rewrite was the same as the original line"]
    problems = _shape_problems(text)
    bare = " ".join(_BRACKETS.sub(" ", text).split())
    if flagged := g.check(bare).flagged():
        problems.append("it adds things the resume doesn't show: " + ", ".join(flagged[:6]))
    allowed_keys = {vocab_key(a) or a for a in allowed}
    if new_tools := sorted(vocab_hits(bare) - vocab_hits(original) - allowed_keys):
        problems.append("it adds tools this line doesn't show: " + ", ".join(new_tools))
    if new_practices := sorted(ats.practice_hits(bare) - ats.practice_hits(original) - set(allowed)):
        problems.append("it adds claims this line doesn't make: " + ", ".join(new_practices))
    kept = {v for _, v, _ in figures(bare)}
    if lost := [raw for raw, v, _ in figures(original) if not raw.isalpha() and v not in kept]:
        problems.append("it dropped figures from the original: " + ", ".join(lost))
    if company and len(norm(company)) > 2 and norm(company) in norm(bare) and norm(company) not in norm(original):
        problems.append("it names the employer being applied to")
    issues = ats.lint(bare)
    if "weak_start" in issues:
        problems.append("it must open with an action verb")
    if "first_person" in issues:
        problems.append("it uses I or my")
    support = g.support(bare, [original, *allowed])
    if support is not None and support < MIN_SUPPORT:
        problems.append("it says something different from the original line")
    return problems


async def improve_line(llm: JsonLLM, g: Grounding, line: dict, *, allowed: list[str], job: str, company: str | None,
                       family: str, target: str | None) -> dict | None:
    """One line, one small prompt, checked; one retry with the reasons. None = no safe rewrite."""
    issues = line["issues"] + (["keyword"] if allowed else [])
    payload = {
        "line": line["text"], "role": line["label"], "current_role": line["current"], "job": job,
        "speaks_to_requirement": target, "keywords_you_may_add": allowed,
        "fix": [ats.ISSUES[c] for c in issues if c in ats.ISSUES],
        "patterns": exemplars.pick(issues, family, mentor=bool(re.search(r"\bmentor|\bcoach", line["text"], re.I))),
    }
    system = prompts.join(prompts.IMPROVE_LINE, prompts.NO_DASHES)
    problems: list[str] = []
    for attempt in range(2):
        user = json.dumps(payload, ensure_ascii=False, indent=1)
        if problems:
            user += "\n\nYour previous answer was rejected because " + "; ".join(problems) + ". Answer again and follow every rule."
        answer = await llm.complete(system, user, _Rewrite)
        text = tidy(answer.rewrite)
        problems = check_rewrite(g, line["text"], text, allowed, company)
        if not problems:
            return {"suggestion": text, "why": tidy(answer.why)[:160], "attempts": attempt + 1}
    log.info("no safe rewrite for a line after 2 tries: %s", problems)
    return None


def _apply(profile: Profile, rewrites: list[dict]) -> Profile:
    """The profile as it would read with the suggestions in (placeholders counted as filled), for the projected score."""
    copy = profile.model_copy(deep=True)
    entries = {e.id: e for e in (*copy.experience, *copy.projects)}
    for r in rewrites:
        entry = entries.get(r["entryId"])
        if entry is None:
            continue
        raw = [i for i, b in enumerate(entry.bullets) if plain(b)]
        if r["index"] < len(raw):
            entry.bullets[raw[r["index"]]] = PLACEHOLDER.sub("9", r["suggestion"])
    return copy


def _line_tip(line: dict, allowed: list[str]) -> dict:
    issues = line["issues"]
    text = " ".join(ADVICE[c] for c in issues[:2] if c in ADVICE)
    if allowed:
        text = (text + " " if text else "") + f"If it's true for this work, name {', '.join(allowed)} here."
    return {"id": f"line-{line['entryId']}-{line['index']}", "kind": "line", "title": line["label"], "entryId": line["entryId"],
            "index": line["index"], "original": line["text"], "text": text,
            "issues": [ats.ISSUES[c] for c in issues if c in ats.ISSUES], "status": "open"}


async def _rewrite_lines(llm: JsonLLM, g: Grounding, lines: list[dict], picked: list[int], allowed: list[list[str]], *,
                         job: str, company: str | None, family: str, deadline: float,
                         clock: Callable[[], float]) -> list[tuple[str, dict | None, BaseException | None]]:
    """(outcome, rewrite or None, error) per picked line, in order. Lines are independent, so a few are rewritten at
    once, and nothing runs past the deadline: a line that hasn't started or finished by then gets its rule-based pointer
    instead, so a slow model shortens the review, never stalls it."""
    gate = asyncio.Semaphore(max(1, settings.ats_review_concurrency))

    async def one(i: int) -> tuple[str, dict | None, BaseException | None]:
        ln = lines[i]
        async with gate:
            now = clock()
            if now > deadline:
                return "late", None, None
            try:
                got = await asyncio.wait_for(
                    improve_line(llm, g, ln, allowed=allowed[i], job=job, company=company, family=family, target=ln["target"]),
                    timeout=max(0.1, deadline - now))
                return "answered", got, None
            except TimeoutError:
                log.info("line rewrite ran past the review deadline; giving the rule-based pointer")
                return "late", None, None
            except LLMBadOutputError as exc:
                log.info("model gave unusable output for one line: %s", exc)
                return "answered", None, None
            except LLMUnavailableError as exc:
                return "unavailable", None, exc

    return list(await asyncio.gather(*(one(i) for i in picked)))


async def review(llm: JsonLLM, profile: Profile, job_title: str, company: str | None, posting: str, *,
                 embed: Embedder | str | None = "default", model_label: str = "", max_lines: int | None = None,
                 budget_s: float | None = None, clock: Callable[[], float] = time.monotonic) -> dict:
    """The full review. Raises LLMUnavailableError only when the model never answered at all (the caller refunds)."""
    max_lines = settings.ats_review_max_lines if max_lines is None else max_lines
    budget_s = settings.ats_review_budget_s if budget_s is None else budget_s
    a = ats.analyse(profile, job_title, posting)
    lines, reqs, keywords = a["lines"], a["requirements"], a["keywords"]

    sims, method = similarities(reqs, [ln["text"] for ln in lines], default_embedder() if embed == "default" else embed)
    floor = EVIDENCE_MIN[method]
    for j, ln in enumerate(lines):
        best = max(((sims[r][j], r) for r in range(len(reqs))), default=(0.0, None))
        ln["target"] = reqs[best[1]] if best[1] is not None and best[0] >= floor * 0.8 else None
        if method == "embeddings":                           # cosine 0.3..0.8 -> 0..1, then the stronger signal wins
            ln["relevance"] = round(max(ln["relevance"], min(1.0, max(0.0, (best[0] - 0.3) / 0.5))), 3)
    evidence = []
    for r, req in enumerate(reqs):
        best_j = max(range(len(lines)), key=lambda j: sims[r][j], default=None)
        hit = best_j is not None and sims[r][best_j] >= floor
        evidence.append({"requirement": req, "quote": lines[best_j]["text"] if hit else None,
                         "where": lines[best_j]["label"] if hit else None, "match": round(sims[r][best_j], 2) if hit else None})

    allowed = [allowed_keywords(ln, keywords) for ln in lines]
    picked = choose(lines, allowed, max_lines)
    g = Grounding(profile, {"title": job_title, "company": company}, None)
    family = exemplars.job_family(job_title)
    job = f"{job_title} at {company}" if company else job_title
    deadline = clock() + budget_s

    outcomes = await _rewrite_lines(llm, g, lines, picked, allowed, job=job, company=company, family=family,
                                    deadline=deadline, clock=clock)
    rewrites: list[dict] = []
    line_tips: list[dict] = []
    answered = any(kind == "answered" for kind, _, _ in outcomes)
    unavailable = next((exc for kind, _, exc in outcomes if kind == "unavailable"), None)
    for i, (_, got, _) in zip(picked, outcomes, strict=True):
        ln = lines[i]
        if got is None:
            line_tips.append(_line_tip(ln, allowed[i]))
            continue
        rewrites.append({
            "id": f"line-{ln['entryId']}-{ln['index']}", "kind": "rewrite", "title": ln["label"], "entryId": ln["entryId"],
            "index": ln["index"], "original": ln["text"], "suggestion": got["suggestion"], "why": got["why"],
            "issues": [ats.ISSUES[c] for c in ln["issues"] if c in ats.ISSUES],
            "keywords": [k for k in allowed[i] if ats.term_in(got["suggestion"], k)],
            "placeholders": PLACEHOLDER.findall(got["suggestion"]), "speaksTo": ln["target"], "status": "open"})
    if picked and not answered and unavailable is not None:
        raise unavailable

    projected = None
    if rewrites:
        p2 = _apply(profile, rewrites)
        projected = ats.score(p2, ats.keyword_status(p2, [(k.term, k.weight) for k in keywords]), job_title,
                              [ln["text"] for ln in ats.lines_of(p2)])
    general = ats.tips(profile, job_title, a)
    return {
        "version": 1,
        "job": {"title": job_title, "company": company},
        "score": a["score"],
        "projected": projected,
        "keywords": a["keywordsOut"],
        "requirements": evidence,
        "pointers": [*rewrites, *line_tips, *general],
        "stats": {"linesChecked": len(lines), "rewritten": len(rewrites), "retrieval": method, "model": model_label},
        "generatedAt": datetime.now(UTC).replace(microsecond=0).isoformat(),
    }
