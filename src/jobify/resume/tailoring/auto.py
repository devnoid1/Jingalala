"""One-click tailored resume, built by rules (no model): the user's own resume, rearranged and re-worded for one job.

Why rules (docs/resume-auto-tailor-status.md): the model path failed too often and returned pointers to paste in by
hand. This returns a complete resume in milliseconds, every time, and can't invent a fact: every word comes from the
user's profile, or is the standard name of a skill the profile already lists.

  analyse      the posting's requirement lines and keywords (ats.analyse, shared with the free ATS check)
  rank         BM25 of each bullet against the requirement lines and the job title, plus a boost per posting keyword
  rewrite      safe rules per bullet: weak opening -> the action it describes, no "I"/"my" opening, no buzzword
               adjectives, a skill alias spelled by its standard name ("JS" -> "JavaScript") when the posting asks for
               it and the profile lists it, "using X" added for a posting skill the user linked to that role,
               tidy capitals and punctuation. Grounding re-checks every changed line; a failing line is put back.
  select       most relevant bullets first, at most MAX_ROLE_BULLETS a role and MAX_PROJECT_BULLETS a project; the
               MAX_PROJECTS most relevant projects. Roles stay in the user's (date) order.
  headline     the job's title without seniority words, only when the user's own titles already hold its core words
  summary      headline + paid years (from dates) + the posting keywords the user has + their best summary sentence
  skills       the posting's keywords the user has first, then the rest; nothing added
  report       ATS score before and after (ats.score), every change made, and posting keywords still not shown

Output units have the shape pipeline.write_resume returns, so the document, edits, undo and print reuse them.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from datetime import UTC, date, datetime

from . import ats
from .grounding import Grounding
from .pipeline import Extracted, Requirement
from .profile import Experience, Profile, Project, clean_bullets, paid_years
from .skills import norm, same_skill, vocab_key

MAX_ROLE_BULLETS = 5
MAX_VOLUNTEER_BULLETS = 3
MAX_PROJECT_BULLETS = 3
MAX_PROJECTS = 3
MAX_SUMMARY_SKILLS = 4
MAX_ADDED_SKILLS = 2            # "using X and Y" at most, on one line

# ── BM25 (Robertson/Sparck Jones, k1=1.5, b=0.75): small enough not to need a dependency ─────────────────

def bm25_scores(docs: list[list[str]], query: list[str], k1: float = 1.5, b: float = 0.75) -> list[float]:
    """BM25 score of each tokenised doc for the query terms."""
    n = len(docs)
    if not n or not query:
        return [0.0] * n
    avg = sum(len(d) for d in docs) / n or 1.0
    df = Counter(t for d in docs for t in set(d))
    out = []
    for d in docs:
        tf = Counter(d)
        s = 0.0
        for t in set(query):
            if not tf[t]:
                continue
            idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
            s += idf * tf[t] * (k1 + 1) / (tf[t] + k1 * (1 - b + b * len(d) / avg))
        out.append(s)
    return out


def tokens(text: str) -> list[str]:
    return sorted(ats.content_words(text)) if text else []


# ── rewrite rules for one bullet ─────────────────────────────────────────────────────────────────────────

_WEAK_LEAD = re.compile(
    r"^(?:i\s+)?(?:was\s+)?(?:responsible for|in charge of|tasked with|involved in|worked on|working on|"
    r"participated in|duties included|my role (?:was|involved))\s+", re.I)
_OWNED_LEAD = re.compile(r"^(?:i\s+)?(?:was\s+)?(?:responsible for|in charge of)\s+(?=(?:the|a|an|our)\s)", re.I)
_HELPED_TO = re.compile(r"^(?:i\s+)?helped\s+to\s+", re.I)
_I_LEAD = re.compile(r"^i\s+(?=[a-z])", re.I)
_MY_TEAM = re.compile(r"\bmy (team|company|org(?:ani[sz]ation)?|manager)\b", re.I)
_FILLER_ADJ = re.compile(r"\b(?:highly motivated|self[- ]motivated|results[- ]driven|detail[- ]oriented|hard[- ]working|"
                         r"passionate|dynamic)\s+", re.I)
_IRREGULAR_PAST = {"build": "built", "lead": "led", "run": "ran", "write": "wrote", "drive": "drove", "grow": "grew",
                   "cut": "cut", "make": "made", "win": "won", "teach": "taught", "oversee": "oversaw", "set": "set",
                   "sell": "sold", "rebuild": "rebuilt", "rewrite": "rewrote", "bring": "brought", "take": "took",
                   "begin": "began", "spin": "spun"}
_DOUBLE = frozenset({"ship", "plan", "map", "scan", "log", "tag", "chat", "stop", "drop"})   # shipped, planned...
_BASES = ats._VERBS | frozenset(_IRREGULAR_PAST)


def _base_of_gerund(word: str) -> str | None:
    w = word.lower()
    if not w.endswith("ing") or len(w) < 5:
        return None
    stem = w[:-3]
    for cand in (stem, stem + "e", stem[:-1] if len(stem) > 2 and stem[-1] == stem[-2] else None):
        if cand and cand in _BASES:
            return cand
    return None


def past_tense(base: str) -> str:
    if base in _IRREGULAR_PAST:
        return _IRREGULAR_PAST[base]
    if base.endswith("e"):
        return base + "d"
    if base.endswith("y") and len(base) > 1 and base[-2] not in "aeiou":
        return base[:-1] + "ied"
    if base in _DOUBLE:
        return base + base[-1] + "ed"
    return base + "ed"


def _cap(text: str) -> str:
    return text[:1].upper() + text[1:] if text else text


def tidy(text: str) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    text = re.sub(r"\s+([,;:])", r"\1", text)
    return _cap(text.rstrip(" .;"))


def strengthen(line: str) -> tuple[str, str | None]:
    """(line, kind of change or None). Only rewrites whose meaning is certain: a gerund after a weak lead becomes its
    past tense; "Responsible for the X" becomes "Owned the X"; "Helped to" becomes "Helped"; a leading "I" goes."""
    m = _WEAK_LEAD.match(line)
    if m:
        rest = line[m.end():]
        first, _, tail = rest.partition(" ")
        base = _base_of_gerund(first)
        if base:
            return tidy(f"{past_tense(base)} {tail}"), "verb"
        if _OWNED_LEAD.match(line):
            return tidy("Owned " + rest), "verb"
        return line, None
    if _HELPED_TO.match(line):
        return tidy("Helped " + line[_HELPED_TO.match(line).end():]), "verb"
    if _I_LEAD.match(line):
        return tidy(line[_I_LEAD.match(line).end():]), "first_person"
    return line, None


def drop_filler(line: str) -> str:
    return tidy(_MY_TEAM.sub(lambda m: "the " + m.group(1), _FILLER_ADJ.sub("", line)))


def respell(line: str, terms: list[str], profile_skills: list[str]) -> tuple[str, list[str]]:
    """Spell a posting skill by its standard name where the line uses an alias ("postgres" -> "PostgreSQL"). Only
    for skills the profile lists. Lowercase is fixed too ("python" -> "Python"), except for PROSE_WORDS."""
    from src.jobify.resume.file_import import SKILL_PATTERNS

    changed: list[str] = []
    for term in terms:
        key = vocab_key(term)
        rx = SKILL_PATTERNS.get(key or "")
        if rx is None or not any(same_skill(s, term) for s in profile_skills):
            continue
        m = rx.search(line)
        if not m:
            continue
        found = m.group(0).strip()
        alias = found.casefold() != key.casefold()
        case_fix = found.islower() and not key.islower() and key.casefold() not in PROSE_WORDS
        if alias or case_fix:
            line = line[:m.start()] + key + line[m.end():]
            changed.append(f"{found} → {key}")
    return line, changed


# Skill names that are also everyday words: never "fixed" from lowercase ("react to alerts", "go live").
PROSE_WORDS = frozenset({"go", "react", "rust", "swift", "spring", "express", "flask", "ruby", "dart", "jest", "chef",
                         "puppet", "excel", "word", "access", "less", "sass", "ember", "meteor", "julia", "scala", "elm"})
_USING_TAIL = re.compile(r"\busing\s+([^,;]+(?:,\s*[^,;]+)*)$", re.I)


def add_skills(line: str, skills: list[str]) -> str:
    """'Built the billing API' + [FastAPI] -> 'Built the billing API using FastAPI'; a line already ending in
    'using Python' becomes 'using Python and FastAPI'."""
    m = _USING_TAIL.search(line)
    items = [x.strip() for x in re.split(r",\s*|\s+and\s+", m.group(1))] if m else []
    head = line[:m.start()].rstrip() if m else line
    names = [*[x for x in items if x], *skills]
    joined = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
    return tidy(f"{head} using {joined}")


# ── the whole resume ─────────────────────────────────────────────────────────────────────────────────────

def _label(e: Experience | Project) -> str:
    return ats.entry_label(e)


def plain_title(job_title: str) -> str:
    """"Senior Backend Engineer (Payments) - Remote" -> "Senior Backend Engineer"."""
    clean = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", job_title or "")
    return re.split(r"\s[-–|,/]\s|\s@\s", clean)[0].strip()


def _headline(profile: Profile, job_title: str) -> str:
    current = profile.basics.headline.strip()
    clean = plain_title(job_title)
    core = ats.title_words(clean)
    if not core:
        return current
    pool = " ".join([current, *(e.role for e in profile.experience)]).lower()
    if not all(re.search(rf"(?<![a-z0-9]){re.escape(w)}(?![a-z0-9])", pool) for w in core):
        return current
    words = [w for w in clean.split() if w.lower().strip(".,") not in ats._SENIORITY]
    out = " ".join(words).strip(" -–|,")
    return out if out and len(out) <= 80 else current


_I_VERB = re.compile(r"^I\s+([a-z]+)\b")


def third_person(sentence: str) -> str | None:
    """"I build X" -> "Builds X" for a known action verb. Any other sentence opening with I/my/me is None (skipped)."""
    m = _I_VERB.match(sentence)
    if m:
        verb = m.group(1)
        if verb not in _BASES:
            return None
        if verb.endswith("y") and verb[-2:-1] not in "aeiou":
            verb = verb[:-1] + "ies"
        else:
            verb += "es" if verb.endswith(("s", "sh", "ch", "x", "z", "o")) else "s"
        return tidy(verb + sentence[m.end():])
    return None if re.match(r"(?:i|my|me)\b", sentence, re.I) else sentence


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text or "") if len(s.strip()) > 3]


def _summary(profile: Profile, headline: str, years: int, terms: list[str], query: list[str], top_line: str | None) -> str:
    head = headline or (profile.experience[0].role if profile.experience else "") or "Professional"
    first = head + (f" with {years}+ years of experience" if years >= 1 else "")
    if terms:
        shown = terms[:MAX_SUMMARY_SKILLS]
        first += " in " + (", ".join(shown[:-1]) + " and " + shown[-1] if len(shown) > 1 else shown[0])
    out = [first + "."]
    own = [t for t in (third_person(s) for s in _sentences(drop_filler(profile.basics.summary))) if t]
    if own:
        scores = bm25_scores([tokens(s) for s in own], query)
        best = max(range(len(own)), key=lambda i: (scores[i], -i))
        out.append(tidy(own[best]) + ".")
    elif top_line:
        lower = top_line[0].lower() + top_line[1:] if len(top_line) > 1 and top_line[1].islower() else top_line
        out.append(f"Recent work: {lower}.")
    return " ".join(out)


class _Run:
    """One tailoring run: the posting's analysis, every bullet's relevance, and the changes made so far."""

    def __init__(self, profile: Profile, job_title: str, company: str | None, posting: str, today: date):
        self.profile, self.job_title, self.posting, self.today = profile, job_title, posting, today
        self.analysis = ats.analyse(profile, job_title, posting)
        self.keywords: list[ats.Keyword] = self.analysis["keywords"]
        self.terms = [k.term for k in self.keywords]
        self.query = tokens("\n".join([job_title, job_title, *self.analysis["requirements"]]))   # the title counts twice
        self.skill_names = [s.name for s in profile.skills]
        self.g = Grounding(profile, {"title": job_title, "company": company}, today)
        self.changes: list[dict] = []
        self.entries = [*profile.experience, *profile.projects]
        self.lines = [(e, i, t) for e in self.entries for i, t in enumerate(clean_bullets(e.bullets))]
        self.rel = self._relevance()
        self.to_add = self._skills_to_add()
        self.tailored: dict[str, list[str]] = {}

    def _relevance(self) -> dict[tuple[str, int], float]:
        weighty = [k.term for k in self.keywords if k.weight >= 2]
        raw = bm25_scores([tokens(t) for _, _, t in self.lines], self.query)
        top = max(raw, default=0.0) or 1.0
        return {(e.id, i): raw[n] / top + 0.25 * sum(1 for t in weighty if ats.term_in(line, t))
                for n, (e, i, line) in enumerate(self.lines)}

    def _skills_to_add(self) -> dict[tuple[str, int], list[str]]:
        """Posting skills the user linked to a role but no line names: each goes on that role's most relevant line."""
        out: dict[tuple[str, int], list[str]] = {}
        for k in self.keywords:
            if k.status != "skills" or k.weight < 2 or not k.linked_to:
                continue
            entry = next((e for e in self.entries if e.id == k.linked_to[0]), None)
            count = len(clean_bullets(entry.bullets)) if entry else 0
            if not count:
                continue
            best = max(range(count), key=lambda i, e=entry: (self.rel[(e.id, i)], -i))
            slot = out.setdefault((entry.id, best), [])
            if len(slot) < MAX_ADDED_SKILLS:
                slot.append(next((s for s in self.skill_names if same_skill(s, k.term)), k.term))
        return out

    def note(self, kind: str, where: str, why: str, before: str | None = None, after: str | None = None) -> None:
        self.changes.append({"kind": kind, "where": where, "before": before, "after": after, "why": why})

    def rewrite(self, e: Experience | Project, i: int, line: str) -> str:
        new, kind = strengthen(line)
        new, spelled = respell(drop_filler(new), self.terms, self.skill_names)
        added = self.to_add.get((e.id, i), [])
        new = tidy(add_skills(new, added) if added else new)
        if new == tidy(line) or not self.g.check(new).clean():
            return tidy(line)                                  # unchanged, or the safety net: never an unbacked claim
        why = {"verb": ["Opens with the action"], "first_person": ["Dropped “I”"]}.get(kind or "", [])
        if spelled:
            why.append("Skill spelled like the posting: " + ", ".join(spelled))
        if added:
            why.append("Shows " + " and ".join(added) + ", which you linked to this role")
        self.note("line", _label(e), "; ".join(why) or "Tidied wording", line, new)
        return new

    def entry_unit(self, e: Experience | Project, prefix: str, cap: int) -> dict:
        bullets = clean_bullets(e.bullets)
        keep = sorted(range(len(bullets)), key=lambda i: (-self.rel[(e.id, i)], i))[:cap]
        if len(bullets) > cap:
            self.note("trim", _label(e), f"Kept the {cap} lines most relevant to this job (of {len(bullets)})")
        elif len(keep) > 1 and keep != sorted(keep):
            self.note("order", _label(e), "Put the lines this job cares about first")
        lines = [self.rewrite(e, i, bullets[i]) for i in keep]
        self.tailored[e.id] = lines
        return {"id": f"{prefix}:{e.id}", "label": _label(e), "text": "\n".join(lines), "sources": keep}

    def projects(self) -> list[Project]:
        def best(p: Project) -> float:
            return max((self.rel[(p.id, i)] for i in range(len(clean_bullets(p.bullets)))), default=0.0)

        ranked = sorted(self.profile.projects, key=lambda p: -best(p))
        if len(ranked) > MAX_PROJECTS:
            self.note("trim", "Projects", f"Kept the {MAX_PROJECTS} projects most relevant to this job (of {len(ranked)})")
        return ranked[:MAX_PROJECTS]

    def headline(self) -> str:
        old = self.profile.basics.headline.strip()
        new = _headline(self.profile, self.job_title)
        if new == old or not self.g.check(new).clean():
            return old
        self.note("headline", "Headline", "Names the role the way the posting does", old, new)
        return new

    def summary(self, headline: str) -> str:
        have = [k.term for k in self.keywords if k.status in ("present", "skills")]
        have = [t for t in have if t not in ats.PRACTICES] + [t for t in have if t in ats.PRACTICES]   # tools first
        best = max(self.lines, key=lambda x: self.rel[(x[0].id, x[1])])[2] if self.lines else None
        years = paid_years(self.profile, self.today)
        old = self.profile.basics.summary.strip()
        out = _summary(self.profile, headline, years, have, self.query, best)
        if not self.g.check(out).clean():
            out = _summary(self.profile, self.profile.basics.headline.strip(), years, [], self.query, None)
            if not self.g.check(out).clean():
                out = old
        if out != old:
            self.note("summary", "Summary", "Leads with this job's title and the skills it asks for that you have", old or None, out)
        return out

    def skills(self) -> str:
        first = [s for t in self.terms for s in self.skill_names if same_skill(s, t)]
        ordered = list(dict.fromkeys([*first, *self.skill_names]))
        shown = [next((t for t in self.terms if same_skill(t, s) and norm(t) != norm(s) and vocab_key(s)), s) for s in ordered]
        if first and ordered[: len(first)] != self.skill_names[: len(first)]:
            self.note("skills", "Skills", "Put the skills this job asks for first: " + ", ".join(dict.fromkeys(first)))
        return " · ".join(dict.fromkeys(shown))

    def report(self, headline: str, summary: str, chosen: set[str]) -> dict:
        after = self.profile.model_copy(deep=True)
        after.basics.headline, after.basics.summary = headline, summary
        for e in (*after.experience, *after.projects):
            e.bullets = self.tailored.get(e.id, e.bullets)
        after.projects = [p for p in after.projects if p.id in chosen]
        b = ats.analyse(after, self.job_title, self.posting)
        return {"engine": "auto", "before": self.analysis["score"], "after": b["score"], "changes": self.changes,
                "missing": [k.term for k in b["keywords"] if k.status == "missing" and k.weight >= 2],
                "shown": [k.term for k in b["keywords"] if k.status == "present"]}


def _closing_units(profile: Profile) -> list[dict]:
    units = [{"id": f"education:{d.id}", "label": d.degree or d.school, "text": d.notes.strip()} for d in profile.education]
    units += [{"id": f"certification:{c.id}", "label": f"Certification “{c.name.strip()}”", "text": c.name.strip()}
              for c in profile.certifications if c.name.strip()]
    if profile.languages:
        units.append({"id": "languages", "label": "Languages",
                      "text": " · ".join(f"{x.name} ({x.level})" if x.level else x.name for x in profile.languages)})
    return units


def tailor(profile: Profile, job_title: str, company: str | None, posting: str,
           today: date | None = None) -> tuple[list[dict], dict, Extracted]:
    """(units, report, extracted) for one job. Pure: reads the profile, writes nothing."""
    run = _Run(profile, job_title, company, posting, today or datetime.now(UTC).date())
    headline = run.headline()
    roles = [run.entry_unit(e, "experience", MAX_VOLUNTEER_BULLETS if e.volunteering else MAX_ROLE_BULLETS)
             for e in profile.experience]
    chosen = run.projects()
    projects = [run.entry_unit(p, "project", MAX_PROJECT_BULLETS) for p in chosen]
    summary = run.summary(headline)
    units = [{"id": "headline", "label": "Headline", "text": headline}, {"id": "summary", "label": "Summary", "text": summary},
             *roles, *projects, {"id": "skills", "label": "Skills", "text": run.skills()}, *_closing_units(profile)]
    report = run.report(headline, summary, {p.id for p in chosen})
    extracted = Extracted(title=job_title or None, company=company or None, role=job_title or None,
                          requirements=[Requirement(text=r) for r in run.analysis["requirements"]])
    return units, report, extracted
