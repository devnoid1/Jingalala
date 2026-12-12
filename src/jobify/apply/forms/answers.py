"""Reuse a candidate's saved answer when a form asks the same question in other words.

Employers word the same question many ways ("Do you need visa sponsorship?", "Will you now or in
the future require sponsorship to work here?"). Asking the candidate again each time is the main
reason auto-apply feels slow; reusing the wrong answer is the main way it does harm. So matching
is three steps, and the last one is code, not a model:

1. **Retrieve.** Embed the form question and every saved question (Qwen3-Embedding through the
   same OpenAI-compatible endpoint the RAG assistant uses) and keep the closest few. Without an
   embedding server, word overlap ranks them.
2. **Rerank.** A cross-encoder (Qwen3-Reranker-0.6B behind a ``/rerank`` endpoint, optional:
   ``APPLY_RERANK_URL``) scores each (form question, saved question) pair. Without one, the score
   is ``0.7 * cosine + 0.3 * word overlap`` (or word overlap alone with no embeddings).
3. **Guard.** Even a top score is refused when the two questions differ in anything that changes
   the answer: a place ("authorised to work in India" vs "in the US"), a skill ("years of Python"
   vs "years of Java"), a number ("3+ years" vs "5+ years"), or a negation. A refused match is
   asked, never guessed.

An accepted match is returned with ``guessed=True`` so the review screen highlights it and the
candidate confirms it before anything is sent. Thresholds (``APPLY_RERANK_MIN``,
``APPLY_MATCH_MIN``) need calibrating on the real models; ``tests/fixtures/apply_forms/
question_pairs.json`` is the labelled set to calibrate on.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from src.core.application_questions import normalize_question
from src.jobify.resume.tailoring.skills import vocab_hits

Embedder = Callable[[list[str]], list[list[float]]]
Reranker = Callable[[str, list[str]], list[float]]

QUERY_TASK = "Given a job application form question, retrieve the saved question that asks the same thing"
TOP_K = 4
LEXICAL_MIN = 0.6                     # word overlap needed when there is neither embedder nor reranker

STOP = frozenset(["a", "an", "the", "and", "or", "of", "to", "in", "on", "for", "with", "at", "by", "from", "as", "is", "are", "be", "been", "being", "do", "does", "did", "you", "your", "yours", "we", "our", "us", "i", "me", "my", "will", "would", "can", "could", "should", "shall", "may", "might", "have", "has", "had", "this", "that", "these", "those", "it", "its", "any", "all", "please", "what", "which", "who", "whom", "whose", "how", "when", "where", "why", "if", "whether", "currently", "now", "future", "ever", "also", "here", "there", "position", "role", "company"]) - {"us"}

SYNONYMS = {
    "authorised": "authorized", "authorisation": "authorization", "organisation": "organization",
    "cv": "resume", "sponsor": "sponsorship", "sponsored": "sponsorship", "visa": "sponsorship",
    "mobile": "phone", "telephone": "phone", "relocation": "relocate", "relocating": "relocate",
    "require": "need", "requires": "need", "required": "need", "needed": "need",
    "salary": "compensation", "pay": "compensation", "ctc": "compensation",
    "eligible": "authorized", "legally": "", "permitted": "authorized", "allowed": "authorized",
    "join": "start", "joining": "start", "begin": "start", "employment": "work", "job": "work",
}

PLACES = frozenset(["india", "us", "usa", "uk", "canada", "germany", "france", "singapore", "australia", "ireland", "netherlands", "spain", "japan", "china", "uae", "dubai", "europe", "eu", "emea", "apac", "america", "states", "kingdom", "bangalore", "bengaluru", "pune", "mumbai", "delhi", "gurgaon", "gurugram", "noida", "hyderabad", "chennai", "kolkata", "ahmedabad", "london", "berlin", "paris", "toronto", "sydney", "york", "california", "texas"])
NEGATION = frozenset({"not", "no", "never", "without", "dont", "doesnt", "cannot", "cant", "non", "unable"})


def _tokens(text: str) -> list[str]:
    return normalize_question(text).split()


def content_words(text: str) -> set[str]:
    out = set()
    for raw in _tokens(text):
        if raw in STOP or raw in NEGATION:
            continue
        word = SYNONYMS.get(raw, raw)
        if word:
            out.add(_stem(word))
    return out


def _stem(word: str) -> str:
    for suffix in ("ing", "ed", "s"):
        if len(word) > 4 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def overlap(a: str, b: str) -> float:
    wa, wb = content_words(a), content_words(b)
    return len(wa & wb) / len(wa | wb) if wa and wb else 0.0


def _places(text: str) -> set[str]:
    words = _tokens(text)
    found = {w for w in words if w in PLACES and w != "us"}
    if re.search(r"\bU\.?S\.?A?\b", text or ""):         # "US"/"U.S." the country, never "us" the pronoun
        found.add("us")
    joined = " ".join(words)
    for phrase, key in (("united states", "us"), ("united kingdom", "uk"), ("new york", "york"),
                        ("u s", "us"), ("u k", "uk")):
        if re.search(rf"\b{phrase}\b", joined):
            found.add(key)
    return {"us" if w in ("usa", "america", "states") else w for w in found}


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+", text or ""))


def _negated(text: str) -> bool:
    return sum(w in NEGATION for w in _tokens(text.replace("'", ""))) % 2 == 1


def _names(text: str) -> set[str]:
    """Capitalised words after the first word (employer and product names), lowercased."""
    words = re.findall(r"[A-Za-z][\w.+#-]*", text or "")
    return {w.casefold() for w in words[1:]
            if w[0].isupper() and w != "I" and not (w.isupper() and len(w) <= 4)}   # CTC, URL, AWS: other checks


def _unmatched_names(a: str, b: str) -> bool:
    """A name in one question that the other question does not contain at all."""
    ta, tb = set(_tokens(a)), set(_tokens(b))
    return any(normalize_question(n) not in tb for n in _names(a)) or \
        any(normalize_question(n) not in ta for n in _names(b))


def conflict(form_q: str, saved_q: str) -> str | None:
    """Why the saved answer cannot be reused for this form question, or None."""
    if _places(form_q) != _places(saved_q):
        return "the questions name different places"
    if {s.casefold() for s in vocab_hits(form_q)} != {s.casefold() for s in vocab_hits(saved_q)}:
        return "the questions name different skills"
    if _numbers(form_q) != _numbers(saved_q):
        return "the questions use different numbers"
    if _negated(form_q) != _negated(saved_q):
        return "one question is negated"
    if _unmatched_names(form_q, saved_q):
        return "the questions name different employers or products"
    return None


@dataclass
class Match:
    question: str            # the saved question that was reused
    answer: str
    score: float
    method: str              # "rerank" | "embedding" | "lexical"


@dataclass
class Rejected:
    question: str
    score: float
    reason: str


class AnswerMatcher:
    """Built once per form: saved questions are embedded once, form questions one at a time."""

    def __init__(self, answers: dict[str, str], *, embed: Embedder | None = None,
                 rerank: Reranker | None = None, match_min: float = 0.82, rerank_min: float = 0.5):
        self.items = [(q, a) for q, a in answers.items() if q.strip() and a.strip()]
        self.embed, self.rerank = embed, rerank
        self.match_min, self.rerank_min = match_min, rerank_min
        self.vectors: list[list[float]] | None = None
        if embed and self.items:
            try:
                self.vectors = embed([q for q, _ in self.items])
            except Exception:
                self.vectors = None
        self.last_rejected: Rejected | None = None

    def _shortlist(self, question: str) -> list[tuple[int, float, float]]:
        """(index, cosine or 0, overlap) for the TOP_K closest saved questions."""
        cos = [0.0] * len(self.items)
        if self.vectors is not None and self.embed is not None:
            try:
                qv = self.embed([f"Instruct: {QUERY_TASK}\nQuery: {question}"])[0]
                cos = [sum(x * y for x, y in zip(qv, v, strict=False)) for v in self.vectors]
            except Exception:
                self.vectors = None
        lex = [overlap(question, q) for q, _ in self.items]
        order = sorted(range(len(self.items)), key=lambda i: (cos[i], lex[i]), reverse=True)
        return [(i, cos[i], lex[i]) for i in order[:TOP_K]]

    def _rerank(self, question: str, short: Sequence[tuple[int, float, float]]) -> list[float] | None:
        if self.rerank is None:
            return None
        try:
            scores = self.rerank(question, [self.items[i][0] for i, _, _ in short])
        except Exception:                      # reranker down: the fused score decides
            return None
        return list(scores) if len(scores) == len(short) else None

    def _scores(self, question: str, short: Sequence[tuple[int, float, float]]) -> tuple[list[float], str, float]:
        reranked = self._rerank(question, short)
        if reranked is not None:
            return reranked, "rerank", self.rerank_min
        if self.vectors is not None:
            return [0.7 * c + 0.3 * lx for _, c, lx in short], "embedding", self.match_min
        return [lx for _, _, lx in short], "lexical", LEXICAL_MIN

    def find(self, question: str) -> Match | None:
        """The saved answer to reuse for ``question``, or None (``last_rejected`` says why, if close)."""
        self.last_rejected = None
        if not self.items or not normalize_question(question):
            return None
        short = self._shortlist(question)
        scores, method, floor = self._scores(question, short)
        ranked = sorted(zip(short, scores, strict=True), key=lambda p: p[1], reverse=True)
        for (i, _, _), score in ranked:
            if score < floor:
                break
            saved_q, answer = self.items[i]
            reason = conflict(question, saved_q)
            if reason is None:
                return Match(saved_q, answer, round(score, 3), method)
            if self.last_rejected is None:
                self.last_rejected = Rejected(saved_q, round(score, 3), reason)
        return None


def http_embedder() -> Embedder | None:
    """The RAG embedding endpoint, when one is configured."""
    from src.jobify.rag import embeddings  # lazy: httpx and settings only when used

    return embeddings.embed_documents if embeddings.configured() else None


def http_reranker() -> Reranker | None:
    """A cross-encoder behind ``APPLY_RERANK_URL`` (vLLM / TEI / Jina ``/rerank`` shape), when configured."""
    from src.core.config import settings

    url = (settings.apply_rerank_url or "").strip()
    if not url:
        return None

    def rerank(query: str, documents: list[str]) -> list[float]:
        import httpx

        headers = {"content-type": "application/json"}
        if settings.apply_rerank_api_key:
            headers["authorization"] = f"Bearer {settings.apply_rerank_api_key}"
        r = httpx.post(url, headers=headers, timeout=20,
                       json={"model": settings.apply_rerank_model, "query": query, "documents": documents})
        r.raise_for_status()
        out = [0.0] * len(documents)
        for item in r.json().get("results", []):
            out[int(item["index"])] = float(item.get("relevance_score", item.get("score", 0.0)))
        return out

    return rerank


def default_matcher(answers: dict[str, str]) -> AnswerMatcher:
    from src.core.config import settings

    return AnswerMatcher(answers, embed=http_embedder(), rerank=http_reranker(),
                         match_min=settings.apply_match_min, rerank_min=settings.apply_rerank_min)
