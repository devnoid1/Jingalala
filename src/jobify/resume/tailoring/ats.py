"""ATS check: how well the candidate's OWN resume lines cover one posting, and what to fix first. Deterministic, no model.

This is the free, instant half of the resume review (the paid half, ats_review.py, adds line-by-line rewrites):

  keywords   the posting's skills and practices (skill vocabulary + PRACTICES below), weighted by where the posting
             puts them (title / requirement list = 3, repeated = 2, mentioned once = 1), each marked
               present  a resume line (summary, headline, bullet) says it
               skills   only the Skills list has it, no line shows where it was used
               missing  nowhere in the profile: never written in for the candidate, only listed as "add it if true"
  score      0-100 estimate from five transparent parts (keywords, role title, numbers, action verbs, line length).
             An estimate from this posting's own words; real ATS tools differ, and the UI says so.
  bullets    every role/project line with its issues (weak opening, no number, too long, "I/my", buzzwords) and how
             relevant it is to the posting's requirement lines.
  tips       deterministic pointers that need no model (name the role, show a listed skill, numbers, gaps).

Nothing here changes the resume: it only reads the profile (the user's resume, read in by intake.py).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .grounding import figures
from .pipeline import fallback_requirements
from .profile import Experience, Profile, clean_bullets
from .skills import mentions, same_skill, vocab_hits, vocab_key

# Practices and domains that postings screen for but the skill vocabulary doesn't hold. Lowercase phrases, so the
# grounding name check doesn't catch them: ats_review refuses any rewrite that adds one the profile never mentions.
PRACTICES: dict[str, str] = {
    "Distributed systems": r"distributed (?:systems?|computing)",
    "Scalability": r"scalab(?:le|ility)",
    "Performance optimization": r"performance (?:optimi[sz]ation|tuning)|optimi[sz](?:e|ed|ing) (?:performance|latency|queries)",
    "Observability": r"observability|monitoring|alerting",
    "Automated testing": r"unit[- ]test(?:s|ing)?|integration tests?|test[- ]driven|\btdd\b|automated tests?|test automation",
    "Code review": r"code reviews?",
    "API design": r"api design|design(?:ed|ing)? (?:rest(?:ful)? )?apis",
    "Data pipelines": r"data pipelines?|\betl\b|\belt\b",
    "Data modeling": r"data model(?:l)?ing|schema design",
    "Infrastructure as code": r"infrastructure as code|\biac\b",
    "Security": r"\bsecurity\b|\bsecure(?:d|ly)?\b",
    "Automation": r"\bautomat(?:ion|ed|e|es|ing)\b",
    "A/B testing": r"a/b test(?:s|ing)?|experimentation",
    "Mentoring": r"\bmentor(?:ed|ing|ship|s)?\b|\bcoach(?:ed|ing)\b",
    "Cross-functional collaboration": r"cross[- ]functional",
    "Stakeholder management": r"\bstakeholders?\b",
    "Product roadmap": r"\broadmaps?\b",
    "User research": r"user research|usability test(?:s|ing)?|user interviews?",
    "Analytics": r"\banalytics\b",
    "Dashboards": r"\bdashboards?\b",
    "SaaS": r"\bsaas\b",
    "B2B": r"\bb2b\b",
    "E-commerce": r"\be-?commerce\b",
    "Payments": r"\bpayments?\b|\bfintech\b",
    "Incident response": r"incident (?:response|management)|\bon[- ]call\b",
    "Accessibility": r"\baccessibility\b|\bwcag\b|\ba11y\b",
    "Go-to-market": r"go[- ]to[- ]market|\bgtm\b",
    "Customer success": r"customer success",
    "Lead generation": r"lead generation|pipeline generation",
    "Content strategy": r"content (?:strategy|marketing)",
    "Budget ownership": r"\bbudgets?\b|\bp&l\b",
    "Open source": r"open[- ]source",
    "Generative AI": r"generative ai|\bgen ?ai\b|retrieval[- ]augmented|\brag\b|prompt engineering",
    # --- Non-Tech Practices & Domains ---
    "Statutory & tax compliance": r"statutory compliance|tax compliance|\bgst\b|\btds\b|advance tax|tax audit",
    "Financial auditing & internal controls": r"internal controls?|sox compliance|audit procedures?|audit sampling|variance analysis",
    "Quality assurance & inspection": r"quality assurance|qa/qc|quality control|non[- ]conformance|\bncr\b|\bcapa\b",
    "Materials & soil testing": r"soil (?:testing|compaction|investigation)|geotechnical|sieve analysis|slump test|compressive strength",
    "Non-destructive testing": r"non[- ]destructive testing|\bndt\b|ultrasonic testing|magnetic particle",
    "Lean & continuous improvement": r"lean manufacturing|\b5s\b|\bkaizen\b|\btpm\b|six sigma|root cause analysis|\brca\b|\boee\b",
    "Plant safety & EHS": r"occupational health|workplace safety|\behs\b|\bhse\b|factory act|hazard identification",
    "Supply chain & fleet logistics": r"supply chain|inventory control|route optimization|dispatch management|warehouse operations|\bwms\b",
    "Dark store & quick commerce": r"dark store|micro[- ]fulfilment|last[- ]mile delivery|order picking|dispatch lead time",
    "Regulatory standards & accreditation": r"iso 9001|iso 17025|\bnabl\b|astm standards?|is 456|bis standards?",
    "Vendor & procurement management": r"vendor management|procurement|sourcing|contract negotiation|\brfq\b|purchase order",
}
_PRACTICE_RX = {k: re.compile(v, re.I) for k, v in PRACTICES.items()}

MAX_KEYWORDS = 18

ISSUES = {
    "weak_start": "Opens weakly",
    "no_metric": "No number or scale",
    "long": "Too long to skim",
    "short": "Too thin",
    "first_person": "Uses I / my",
    "filler": "Buzzword",
    "keyword": "Could show a posting keyword",
}
SEVERITY = {"weak_start": 1.0, "no_metric": 0.9, "keyword": 0.9, "long": 0.5, "first_person": 0.6, "filler": 0.4, "short": 0.4}

_WEAK = re.compile(
    r"^(?:responsible for|worked (?:on|with|in)|working (?:on|with)|helped|helping|assisted|assisting|involved in|"
    r"participated in|tasked with|duties (?:included|include)|in charge of|was|were|i|my|handled|supported|"
    r"exposure to|familiar with)\b", re.I)
_FIRST_PERSON = re.compile(r"\b(?:i|me|my|mine)\b", re.I)
_FILLER = re.compile(r"\b(?:team player|hard[- ]working|go[- ]getter|synergy|detail[- ]oriented|self[- ]starter|"
                     r"results[- ]driven|passionate|dynamic|think outside the box|rockstar|ninja)\b", re.I)
_MULTIPLIER = re.compile(r"(?<![\w.])\d+(?:\.\d+)?x\b", re.I)
_MONEY = re.compile(r"[$€£₹]\s?\d")

_VERB_WORDS = """
accelerate achieve acquire align analyse analyze architect audit automate boost build close coach collaborate configure
consolidate containerise containerize convert coordinate create cut debug define deliver deploy design develop diagnose
direct document double drive eliminate enable engineer establish evaluate execute expand forecast generate grow halve
harden hire identify implement improve increase instrument integrate introduce investigate launch lead lift maintain
manage map measure mentor migrate model modernise modernize monitor negotiate onboard operate optimise optimize
organise organize overhaul oversee own partner pioneer plan present prioritise prioritize prototype publish raise
rebuild recruit redesign reduce refactor research resolve retain revamp run save scale secure sell ship simplify
spearhead standardise standardize streamline supervise teach test train transform triple unify upgrade win write
"""
_VERBS = frozenset(_VERB_WORDS.split())
_IRREGULAR = frozenset({"built", "led", "ran", "drove", "grew", "cut", "wrote", "made", "won", "taught", "oversaw",
                        "rebuilt", "rewrote", "sold", "set", "brought", "began", "undertook", "took", "spun"})
_SENIORITY = frozenset({"senior", "sr", "junior", "jr", "lead", "staff", "principal", "head", "intern", "internship",
                        "associate", "ii", "iii", "iv", "i", "the", "and", "of", "for", "with", "remote", "hybrid",
                        "level", "mid", "entry", "contract", "full", "time", "part", "f/m/d", "m/f/d"})
_CONTENT = re.compile(r"[a-z0-9+#]{3,}")
_STOP = frozenset({"and", "the", "for", "with", "you", "your", "our", "will", "are", "from", "that", "this", "have",
                   "has", "who", "into", "using", "use", "able", "ability", "experience", "strong", "good", "work",
                   "working", "years", "year", "plus", "etc", "including", "such", "knowledge", "understanding"})
_CUE = re.compile(r"\b(experience|knowledge|proficien|familiar|ability|you will|you'll|must|should|skilled|hands[- ]on|"
                  r"background in|track record|comfortable)\b", re.I)


def _verb_ok(word: str) -> bool:
    w = word.lower().strip(",.;:()").split("-")[-1]
    if w in _VERBS or w in _IRREGULAR:
        return True
    for cut, add in (("ied", "y"), ("ed", ""), ("ed", "e"), ("d", ""), ("es", ""), ("s", "")):
        if w.endswith(cut) and (w[: -len(cut)] + add) in _VERBS:
            return True
    return len(w) > 5 and w.endswith("ed") and w[-3] == w[-4] and w[:-3] in _VERBS          # shipped -> ship


def has_number(text: str) -> bool:
    """A figure that shows scale or result: digits that aren't a calendar year, money, a multiplier, or 3+ in words."""
    if _MULTIPLIER.search(text) or _MONEY.search(text):
        return True
    for raw, value, _ in figures(text):
        if raw.isalpha():
            if value >= 3:
                return True
        elif not (1900 <= value <= 2100 and value == int(value) and "%" not in raw):
            return True
    return False


def lint(text: str) -> list[str]:
    """Issue codes for one resume line, most important first."""
    words = text.split()
    out: list[str] = []
    if _WEAK.match(text) or (words and not _verb_ok(words[0])):
        out.append("weak_start")
    if not has_number(text):
        out.append("no_metric")
    if len(words) > 32:
        out.append("long")
    elif len(words) < 6:
        out.append("short")
    if _FIRST_PERSON.search(text) and "first_person" not in out:
        out.append("first_person")
    if _FILLER.search(text):
        out.append("filler")
    return out


def practice_hits(text: str) -> set[str]:
    return {k for k, rx in _PRACTICE_RX.items() if rx.search(text or "")}


def term_in(text: str, term: str) -> bool:
    rx = _PRACTICE_RX.get(term)
    return bool(rx.search(text or "")) if rx else mentions(text, term)


def content_words(text: str) -> set[str]:
    out = set()
    for w in _CONTENT.findall((text or "").lower()):
        if w in _STOP:
            continue
        key = vocab_key(w)
        out.add(key.lower() if key else (w[:-1] if len(w) > 4 and w.endswith("s") else w))
    return out


def lexical_similarity(a: str, b: str) -> float:
    """Share of a's content words that b also has (0..1). The fallback when the embedding server isn't reachable."""
    wa, wb = content_words(a), content_words(b)
    return len(wa & wb) / len(wa) if wa else 0.0


def requirement_lines(posting: str, limit: int = 12) -> list[str]:
    """The posting's requirement lines: its own requirements list when it has one, else lines that read like one."""
    found = [r.text for r in fallback_requirements(posting, limit)]
    if len(found) >= 3:
        return found
    seen = {f.casefold() for f in found}
    for raw in re.split(r"\n|(?<=[.;])\s+", posting):
        line = re.sub(r"^\s*(?:[-*•·▪◦]|\d+[.)])\s+", "", raw).strip()
        if not 25 <= len(line) <= 220 or line.casefold() in seen:
            continue
        if _CUE.search(line) or vocab_hits(line) or practice_hits(line):
            found.append(line)
            seen.add(line.casefold())
        if len(found) >= limit:
            break
    return found


# ── keywords ─────────────────────────────────────────────────────────────────────────────────────────────

@dataclass
class Keyword:
    term: str
    weight: int
    status: str = "missing"                  # present | skills | missing
    shown_in: list[str] = field(default_factory=list)    # entry ids whose lines say it
    linked_to: list[str] = field(default_factory=list)   # entry ids whose linked skills include it
    evidence: str | None = None

    def out(self, labels: dict[str, str]) -> dict:
        return {"term": self.term, "weight": self.weight, "status": self.status, "evidence": self.evidence,
                "shownIn": [labels[i] for i in self.shown_in if i in labels],
                "linkedTo": [labels[i] for i in self.linked_to if i in labels]}


def _entries(profile: Profile) -> list[Experience]:
    return [*profile.experience, *profile.projects]


def entry_label(entry) -> str:
    if isinstance(entry, Experience):
        return f"{entry.company or entry.role or 'Untitled'} {'volunteering' if entry.volunteering else 'role'}"
    return f"{entry.name or 'Untitled'} project"


def posting_keywords(posting: str, job_title: str, reqs: list[str]) -> list[tuple[str, int]]:
    """(term, weight) for the posting's keywords, heaviest first, then in posting order."""
    terms = sorted(vocab_hits(posting) | practice_hits(posting), key=lambda t: _first_at(posting, t))
    req_text = "\n".join(reqs)
    out = []
    for t in terms:
        if term_in(job_title, t) or term_in(req_text, t):
            w = 3
        elif _count(posting, t) >= 2:
            w = 2
        else:
            w = 1
        out.append((t, w))
    out.sort(key=lambda tw: -tw[1])                                        # stable: posting order within a weight
    return out[:MAX_KEYWORDS]


def _pattern(term: str) -> re.Pattern | None:
    if term in _PRACTICE_RX:
        return _PRACTICE_RX[term]
    from src.jobify.resume.file_import import SKILL_PATTERNS

    return SKILL_PATTERNS.get(vocab_key(term) or "")


def _first_at(text: str, term: str) -> int:
    rx = _pattern(term)
    m = rx.search(text) if rx else None
    return m.start() if m else len(text)


def _count(text: str, term: str) -> int:
    rx = _pattern(term)
    return len(rx.findall(text)) if rx else 0


def keyword_status(profile: Profile, terms: list[tuple[str, int]]) -> list[Keyword]:
    head = "\n".join([profile.basics.headline, profile.basics.summary])
    skill_names = [s.name for s in profile.skills]
    out = []
    for term, weight in terms:
        k = Keyword(term, weight)
        for e in _entries(profile):
            hit = next((b for b in clean_bullets(e.bullets) if term_in(b, term)), None)
            if hit:
                k.shown_in.append(e.id)
                k.evidence = k.evidence or hit
            linked = {s.name for s in profile.skills if s.id in e.skill_ids}
            if any(same_skill(n, term) for n in linked):
                k.linked_to.append(e.id)
        if k.shown_in or term_in(head, term):
            k.status = "present"
        elif any(same_skill(n, term) or term_in(n, term) for n in skill_names):
            k.status = "skills"
        out.append(k)
    return out


# ── the score ────────────────────────────────────────────────────────────────────────────────────────────

PARTS = (("keywords", "Keywords", 55), ("title", "Role title", 10), ("impact", "Numbers and results", 15),
         ("verbs", "Action verbs", 12), ("length", "Easy to skim", 8))


def title_words(job_title: str) -> list[str]:
    words = [w for w in re.findall(r"[a-z0-9+#./]+", (job_title or "").lower()) if w not in _SENIORITY and len(w) >= 2]
    return list(dict.fromkeys(words))[:6]


def score(profile: Profile, keywords: list[Keyword], job_title: str, lines: list[str]) -> dict:
    parts: dict[str, float | None] = {}
    total_w = sum(k.weight for k in keywords)
    if total_w:
        got = sum(k.weight * (1.0 if k.status == "present" else 0.6 if k.status == "skills" else 0.0) for k in keywords)
        parts["keywords"] = 100 * got / total_w
    else:
        parts["keywords"] = None
    tw = title_words(job_title)
    if tw:
        pool = " ".join([profile.basics.headline, profile.basics.summary, *(e.role for e in profile.experience)]).lower()
        parts["title"] = 100 * sum(1 for w in tw if re.search(rf"(?<![a-z0-9]){re.escape(w)}", pool)) / len(tw)
    else:
        parts["title"] = None
    if lines:
        n = len(lines)
        parts["impact"] = min(100.0, 100 * sum(has_number(x) for x in lines) / n / 0.6)       # 60% of lines with a number = full marks
        parts["verbs"] = min(100.0, 100 * sum("weak_start" not in lint(x) for x in lines) / n / 0.8)
        parts["length"] = 100 * sum(6 <= len(x.split()) <= 32 for x in lines) / n
    else:
        parts["impact"] = parts["verbs"] = parts["length"] = None
    used = [(pid, label, w) for pid, label, w in PARTS if parts[pid] is not None]
    weight = sum(w for _, _, w in used) or 1
    total = round(sum(parts[pid] * w for pid, _, w in used) / weight)
    label = "Strong" if total >= 80 else "Good" if total >= 65 else "Fair" if total >= 45 else "Low"
    return {"total": total, "label": label,
            "parts": [{"id": pid, "label": lab, "weight": w, "value": round(parts[pid])} for pid, lab, w in used]}


# ── the whole analysis ───────────────────────────────────────────────────────────────────────────────────

def lines_of(profile: Profile) -> list[dict]:
    out = []
    for e in _entries(profile):
        kind = "role" if isinstance(e, Experience) else "project"
        for i, text in enumerate(clean_bullets(e.bullets)):
            out.append({"entryId": e.id, "kind": kind, "label": entry_label(e), "index": i, "text": text,
                        "current": bool(getattr(e, "current", False)), "issues": lint(text)})
    return out


_ALTERNATIVE = re.compile(r"\bor\b|\beither\b|\s/\s", re.I)


def drop_alternatives(keywords: list[Keyword], reqs: list[str]) -> list[Keyword]:
    """"FastAPI or Django": a candidate with FastAPI meets that line, so Django isn't a missing keyword."""
    status = {k.term: k.status for k in keywords}
    drop: set[str] = set()
    for r in reqs:
        if not _ALTERNATIVE.search(r):
            continue
        terms = [k.term for k in keywords if term_in(r, k.term)]
        if len(terms) >= 2 and any(status[t] != "missing" for t in terms):
            drop |= {t for t in terms if status[t] == "missing"}
    return [k for k in keywords if k.term not in drop]


def analyse(profile: Profile, job_title: str, posting: str) -> dict:
    reqs = requirement_lines(posting)
    keywords = drop_alternatives(keyword_status(profile, posting_keywords(posting, job_title, reqs)), reqs)
    lines = lines_of(profile)
    weighty = [k.term for k in keywords if k.weight >= 2]
    for ln in lines:
        rel = max((lexical_similarity(r, ln["text"]) for r in reqs), default=0.0)
        rel += 0.15 * sum(1 for t in weighty if term_in(ln["text"], t))
        ln["relevance"] = round(min(rel, 1.0), 3)
    labels = {e.id: entry_label(e) for e in _entries(profile)}
    return {
        "requirements": reqs,
        "keywords": keywords,
        "keywordsOut": [k.out(labels) for k in keywords],
        "lines": lines,
        "labels": labels,
        "score": score(profile, keywords, job_title, [ln["text"] for ln in lines]),
    }


def tips(profile: Profile, job_title: str, analysis: dict) -> list[dict]:
    """Pointers that need no model. Each one is about the resume the user already has."""
    out: list[dict] = []
    keywords: list[Keyword] = analysis["keywords"]
    labels = analysis["labels"]
    tw = title_words(job_title)
    head = " ".join([profile.basics.headline, profile.basics.summary]).lower()
    if tw and not any(w in head for w in tw):
        out.append({"id": "headline", "kind": "headline", "title": "Say the role in your headline",
                    "text": f"Your headline and summary don't mention “{job_title.strip()}”. If that's the work you do, "
                            "use the posting's own words for it: it's the first thing a screener reads."})
    for k in [k for k in keywords if k.status == "skills" and k.weight >= 2][:4]:
        where = ", ".join(labels[i] for i in k.linked_to if i in labels)
        out.append({"id": "show-" + re.sub(r"[^a-z0-9]+", "-", k.term.lower()).strip("-"), "kind": "keyword_show", "keywords": [k.term], "title": f"Show {k.term} in a line",
                    "text": f"{k.term} is in your Skills list, but no line says where you used it."
                            + (f" Your {where} is linked to it: add it to the line where you used it." if where else
                               " Add it to the line for the role where you used it.")})
    missing = [k.term for k in keywords if k.status == "missing" and k.weight >= 2][:6]
    if missing:
        out.append({"id": "missing", "kind": "keyword_missing", "keywords": missing, "title": "Keywords you don't show",
                    "text": "The posting asks for " + ", ".join(missing) + ". Add one only if you've really used it, in the "
                            "line where you did. If not, leave it out: interviewers ask about every keyword."})
    lines = analysis["lines"]
    numbered = sum(has_number(ln["text"]) for ln in lines)
    if lines and numbered / len(lines) < 0.5:
        out.append({"id": "impact", "kind": "impact", "title": "Put numbers on your results",
                    "text": f"{numbered} of your {len(lines)} lines have a number. For the rest, add the scale or result "
                            "you know: users, time saved, money, speed, team size."})
    weak = sum("weak_start" in ln["issues"] for ln in lines)
    if weak >= 2:
        out.append({"id": "verbs", "kind": "verbs", "title": "Open with what you did",
                    "text": f"{weak} lines open with phrases like “Responsible for” or “Worked on”. Start each with the "
                            "action: Built, Led, Cut, Shipped."})
    return out


def preview(profile: Profile, job_title: str, posting: str) -> dict:
    """The free, instant check for the job modal."""
    a = analyse(profile, job_title, posting)
    return {"score": a["score"], "keywords": a["keywordsOut"], "tips": tips(profile, job_title, a)[:3],
            "linesChecked": len(a["lines"])}
