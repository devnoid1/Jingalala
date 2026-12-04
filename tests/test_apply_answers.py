"""Auto-apply Phase 1: reusing saved answers for reworded questions without reusing the wrong one.

The labelled pairs in ``fixtures/apply_forms/question_pairs.json`` are the calibration set: pairs
that ask the same thing, and near-identical pairs whose answer would differ (another country,
skill, number, employer, or a negation). The guards must refuse every "different" pair even when
a model scores it as a perfect match.
"""

import hashlib
import json
from pathlib import Path

import pytest

from src.jobify.apply.forms import answers
from src.jobify.apply.forms.answers import AnswerMatcher, conflict, overlap
from src.jobify.apply.forms.fields import FormField
from src.jobify.apply.forms.mapping import Candidate, choose

PAIRS = json.loads((Path(__file__).parent / "fixtures" / "apply_forms" / "question_pairs.json").read_text())
SAME = [p for p in PAIRS if p["same"]]
DIFF = [p for p in PAIRS if not p["same"]]


def test_the_labelled_set_has_both_kinds():
    assert len(SAME) >= 15 and len(DIFF) >= 15


@pytest.mark.parametrize("pair", PAIRS, ids=lambda p: p["form"][:40])
def test_guards_agree_with_every_label(pair):
    assert (conflict(pair["form"], pair["saved"]) is None) == pair["same"]


def always(score):
    return lambda query, docs: [score] * len(docs)


@pytest.mark.parametrize("pair", PAIRS, ids=lambda p: p["form"][:40])
def test_a_perfect_model_score_never_overrides_a_guard(pair):
    m = AnswerMatcher({pair["saved"]: "the saved answer"}, rerank=always(0.99))
    hit = m.find(pair["form"])
    assert (hit is not None) == pair["same"]
    if hit:
        assert hit.method == "rerank" and hit.answer == "the saved answer"
    else:
        assert m.last_rejected is not None and m.last_rejected.reason


def test_word_overlap_alone_never_accepts_a_wrong_answer():
    """Without any model, every accepted match across the whole set is a labelled 'same' pair."""
    saved = {p["saved"]: f"answer to {p['saved']}" for p in PAIRS}
    m = AnswerMatcher(saved)
    allowed = {(p["form"], p["saved"]) for p in SAME}
    accepted = 0
    for p in PAIRS:
        hit = m.find(p["form"])
        if hit is not None:
            assert (p["form"], hit.question) in allowed or hit.question == p["form"], (p["form"], hit.question)
            accepted += 1
    assert accepted >= 6           # it is the fallback: it finds the easy rewordings


def test_a_low_model_score_is_not_reused():
    m = AnswerMatcher({"Will you require visa sponsorship?": "No"}, rerank=always(0.2))
    assert m.find("Do you need sponsorship to work here?") is None


def bag_embed(texts):
    """A deterministic stand-in for an embedding model: hashed bag of content words, normalised."""
    out = []
    for t in texts:
        t = t.split("Query:", 1)[-1]
        v = [0.0] * 64
        for w in answers.content_words(t):
            v[int(hashlib.md5(w.encode()).hexdigest(), 16) % 64] += 1.0
        n = sum(x * x for x in v) ** 0.5 or 1.0
        out.append([x / n for x in v])
    return out


def test_embedding_path_ranks_and_fuses_scores():
    m = AnswerMatcher({"What are your salary expectations?": "As per market", "Notice period": "30 days"},
                      embed=bag_embed, match_min=0.6)
    hit = m.find("What are your compensation expectations?")
    assert hit and hit.method == "embedding" and hit.answer == "As per market"


def test_model_outages_fall_back_to_word_overlap():
    def broken(*_):
        raise RuntimeError("server down")

    m = AnswerMatcher({"Are you authorized to work in India?": "Yes"}, embed=broken, rerank=broken)
    hit = m.find("Are you legally authorised to work in India?")
    assert hit and hit.method == "lexical"


def test_empty_bank_and_blank_question():
    assert AnswerMatcher({}).find("Notice period") is None
    assert AnswerMatcher({"Notice period": "30 days"}).find("  ") is None


def test_overlap_handles_spelling_and_synonyms():
    assert overlap("Are you authorised to work?", "Are you authorized to work?") == 1.0
    assert overlap("Upload CV", "Upload resume") == 1.0


# ── in the filler ────────────────────────────────────────────────────────────────────────────────────

def test_choose_marks_a_reworded_match_as_guessed():
    c = Candidate.from_dict({"name": "Asha Rao", "answers": {"What are your compensation expectations?": "As per market"}})
    f = FormField(ref="f0", label="What are your salary expectations?", kind="text")
    fill = choose(f, c, AnswerMatcher(c.answers))
    assert fill.value == "As per market" and fill.guessed and fill.source == "answers~lexical"
    assert fill.matched == "What are your compensation expectations?"


def test_choose_explains_a_refused_near_match():
    c = Candidate.from_dict({"answers": {"Are you authorized to work in India?": "Yes"}})
    f = FormField(ref="f0", label="Are you authorized to work in the United States?", kind="select",
                  options=["Yes", "No"], required=True)
    fill = choose(f, c, AnswerMatcher(c.answers, rerank=always(0.99)))
    assert fill.value is None and "different places" in fill.reason


def test_exact_wording_is_not_flagged():
    c = Candidate.from_dict({"answers": {"Notice period?": "30 days"}})
    fill = choose(FormField(ref="f0", label="Notice period", kind="text"), c, AnswerMatcher(c.answers))
    assert fill.value == "30 days" and not fill.guessed


def test_profile_rules_still_come_first():
    c = Candidate.from_dict({"email": "candidate@example.com", "answers": {"Email address": "old@example.com"}})
    fill = choose(FormField(ref="f0", label="Your email", kind="email"), c, AnswerMatcher(c.answers))
    assert fill.value == "candidate@example.com" and not fill.guessed


def test_http_reranker_reads_the_rerank_shape(monkeypatch):
    from src.core.config import settings

    seen = {}

    class Resp:
        def raise_for_status(self):
            pass

        def json(self):
            return {"results": [{"index": 1, "relevance_score": 0.9}, {"index": 0, "relevance_score": 0.1}]}

    def fake_post(url, headers, timeout, json):
        seen.update(url=url, body=json)
        return Resp()

    import httpx

    monkeypatch.setattr(settings, "apply_rerank_url", "https://rerank.example.test/v1/rerank")
    monkeypatch.setattr(httpx, "post", fake_post)
    rr = answers.http_reranker()
    assert rr is not None and rr("q", ["a", "b"]) == [0.1, 0.9]
    assert seen["body"]["query"] == "q" and seen["body"]["documents"] == ["a", "b"]


def test_no_reranker_without_a_url(monkeypatch):
    from src.core.config import settings

    monkeypatch.setattr(settings, "apply_rerank_url", "")
    assert answers.http_reranker() is None
