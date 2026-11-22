"""Read a resume's text into a structured profile with NO model: instant, free, and only the resume's own words.

Two steps:

  logical_lines  PDF text extraction breaks a resume into visual lines: a bullet that wraps becomes two lines, the
                 bullet symbol often comes out as a private-use glyph, and a hyphenated word is split. This rebuilds
                 the lines the author wrote (bullets re-joined, symbols normalised), so nothing downstream has to
                 guess. Every later step, including the model step in intake.py, works on these lines.
  parse          sections by their headings, then entries by their dates: roles, projects, education, skills,
                 certifications, languages, contact details, name and headline. Each value is copied from a line,
                 never written.

This is the floor, not the ceiling: intake.py asks a model to fix what layout rules can't (an unusual header
order, a role whose company is on another line), and falls back to this when the model is slow or unavailable.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from .profile import Basics, Certification, Education, Experience, Language, Profile, Project, Skill
from .skills import SKILL_PATTERNS, norm, same_skill, vocab_hits

# ── lines ────────────────────────────────────────────────────────────────────────────────────────────────

# Bullet symbols, including what PDF extraction turns them into: private-use glyphs (Wingdings/Symbol fonts) and
# control characters (pypdf renders some fonts' bullet as \x7f or a C1 control).
_BULLET = re.compile(r"^\s*(?:[•·▪◦●■□‣⁃∙○◆◇►▸✓✔➢➤→\x7f-\x9f\x01-\x08-]+|[-*–—](?=\s)|\(?\d{1,2}[.)](?=\s))\s*")
_MONTH = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
_ONE_DATE = rf"(?:{_MONTH}\.?,?\s+(?:19|20)\d{{2}}|\d{{1,2}}[/.-](?:19|20)\d{{2}}|(?:19|20)\d{{2}})"
_NOW = r"(?:present|current(?:ly)?|now|today|ongoing|till date|to date)"
DATE_RANGE = re.compile(rf"({_ONE_DATE})\s*(?:-|–|—|to|until|till)\s*({_ONE_DATE}|{_NOW})", re.I)
_LONE_YEAR = re.compile(rf"\b{_ONE_DATE}\b", re.I)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(r"(?<![\w/])(?:\+?\d[\d\s().-]{7,}\d)(?![\w/])")
LINKEDIN = re.compile(r"(?:https?://)?(?:[\w-]+\.)?linkedin\.com/(?:in|pub)/[\w%.-]+/?", re.I)
URL = re.compile(r"(?:https?://|www\.)[^\s|,;]+|\b(?:github\.com|gitlab\.com|[\w-]+\.(?:dev|io|me|com|in|net|org))/[^\s|,;]*", re.I)

SECTIONS: dict[str, tuple[str, ...]] = {
    "summary": ("summary", "profile", "professional summary", "career summary", "about", "about me", "objective",
                "career objective", "overview", "professional profile", "personal statement"),
    "experience": ("experience", "work experience", "professional experience", "employment", "employment history",
                   "work history", "career history", "relevant experience", "experience summary", "internships",
                   "internship experience", "professional background"),
    "projects": ("projects", "personal projects", "key projects", "academic projects", "selected projects",
                 "side projects", "project experience", "open source"),
    "education": ("education", "academic background", "academics", "qualifications", "education and training",
                  "educational qualifications", "academic qualifications"),
    "skills": ("skills", "technical skills", "core skills", "key skills", "skills & tools", "skills and tools",
               "technologies", "tech stack", "competencies", "core competencies", "tools", "skill set", "expertise",
               "areas of expertise", "technical expertise", "tools & technologies", "tools and technologies"),
    "certifications": ("certifications", "certificates", "certification", "licenses", "licences",
                       "licenses & certifications", "licenses and certifications", "courses", "certifications & courses",
                       "courses & certifications", "training"),
    "languages": ("languages", "language", "spoken languages"),
    "awards": ("awards", "achievements", "honors", "honours", "awards & achievements", "accomplishments",
               "awards and achievements", "key achievements"),
    "volunteering": ("volunteering", "volunteer experience", "volunteer", "community"),
    "other": ("interests", "hobbies", "publications", "references", "extracurricular activities", "activities",
              "positions of responsibility", "leadership"),
}
_HEADING = {h: k for k, hs in SECTIONS.items() for h in hs}


@dataclass
class Line:
    text: str
    bullet: bool = False
    width: int = 0                   # length of the last visual line it was built from (wrap detection)


def _clean(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).replace(" ", " ").replace("\u200b", "")
    return re.sub(r"[ \t]+", " ", s).strip()


def heading_of(text: str) -> str | None:
    """The section a line names ("WORK EXPERIENCE", "Skills:", "Education & Training"), or None."""
    t = re.sub(r"[:|•·\-–—_=*#]+$", "", text).strip()
    if not t:
        return None
    key = re.sub(r"\s+", " ", t.replace("&amp;", "&")).lower()
    if len(key) <= 40 and key in _HEADING:
        return _HEADING[key]
    if ":" in text:
        label = re.sub(r"\s+", " ", text.split(":", 1)[0].strip()).lower()
        if len(label) <= 40:
            return _HEADING.get(label)
    return None


def has_date(text: str) -> bool:
    return bool(DATE_RANGE.search(text))


def logical_lines(text: str) -> list[Line]:
    """The author's lines: wrapped bullets and paragraphs re-joined, bullet symbols removed (Line.bullet keeps it)."""
    raw = [_clean(x) for x in (text or "").replace("\r", "\n").split("\n")]
    widths = sorted(len(x) for x in raw if len(x) >= 20)
    full = widths[int(len(widths) * 0.9)] if widths else 999            # a "full width" line for this document
    out: list[Line] = []
    blank = True
    for i, s in enumerate(raw):
        if not s:
            blank = True
            continue
        bullet = bool(_BULLET.match(s))
        body = _BULLET.sub("", s).strip() if bullet else s
        if not body:                                     # a bullet symbol alone on its line: the text follows
            out.append(Line("", True, 0))
            blank = False
            continue
        prev = out[-1] if out else None
        nxt = next((x for x in raw[i + 1:] if x), "")
        if prev is not None and not bullet and _continues(prev, body, nxt, full, blank):
            joiner = "" if prev.text.endswith("-") and body[:1].islower() else " "
            text_ = (prev.text[:-1] if joiner == "" else prev.text) + joiner + body if prev.text else body
            out[-1] = Line(text_, prev.bullet, len(s))
        else:
            out.append(Line(body, bullet, len(s)))
        blank = False
    return [ln for ln in out if ln.text]


def _continues(prev: Line, body: str, nxt: str, full: int, after_blank: bool) -> bool:
    if not prev.text:                                    # the text of a bullet whose symbol stood alone
        return True
    if after_blank or heading_of(body) or heading_of(prev.text) or has_date(body) or EMAIL.search(body):
        return False
    if has_date(nxt) and not body[:1].islower():         # a role/company line just above its dates
        return False
    if prev.text.endswith("-") or body[:1].islower():
        return True
    wrapped = prev.width >= 0.8 * full and not prev.text.endswith((".", "!", "?", ":", ";"))
    return wrapped and (prev.bullet or len(prev.text) > 60)


# ── parsing ──────────────────────────────────────────────────────────────────────────────────────────────

_TITLE_WORDS = re.compile(
    r"\b(engineer|developer|programmer|manager|analyst|designer|intern|lead|scientist|consultant|specialist|architect|"
    r"director|officer|associate|executive|head|founder|co-founder|coordinator|administrator|assistant|researcher|"
    r"strategist|marketer|writer|editor|accountant|teacher|tutor|technician|representative|recruiter|sde|swe|"
    r"president|vp|partner|owner|trainee|apprentice|fellow|advisor|product owner|scrum master)\b", re.I)
_DEGREE = re.compile(r"\b(b\.?\s?tech|m\.?\s?tech|b\.?\s?e\b|m\.?\s?e\b|b\.?\s?sc|m\.?\s?sc|b\.?\s?com|m\.?\s?com|b\.?\s?a\b|"
                     r"m\.?\s?a\b|bba|mba|bca|mca|ph\.?\s?d|bachelor|master|doctor|diploma|associate degree|"
                     r"high school|higher secondary|secondary|class (?:x|xii|10|12)|hsc|ssc|b\.?\s?s\b|m\.?\s?s\b|pgdm)", re.I)
_SCHOOL = re.compile(r"\b(university|institute|college|school|academy|iit|nit|iiit|bits|iim|polytechnic|vidyalaya)\b", re.I)
_PLACE = re.compile(r"\b(remote|hybrid|bengaluru|bangalore|mumbai|delhi|new delhi|gurugram|gurgaon|noida|pune|hyderabad|"
                    r"chennai|kolkata|ahmedabad|jaipur|india|london|berlin|singapore|dubai|toronto|new york|san francisco|"
                    r"seattle|austin|boston|usa|united states|uk|united kingdom|canada|germany|australia|sydney|"
                    r"melbourne|amsterdam|paris|tokyo|chandigarh|kochi|indore|coimbatore|trivandrum|thiruvananthapuram)\b", re.I)
_SPLIT = re.compile(r"\s*(?:\||·|•|,|\s@\s|\sat\s|\s[-–—]\s)\s*")
_LANG_LEVEL = re.compile(r"\b(native|fluent|proficient|professional|conversational|basic|intermediate|advanced|"
                         r"elementary|beginner|bilingual|mother tongue|full professional|limited working|working)\b.*", re.I)
_NOW_RX = re.compile(_NOW, re.I)


@dataclass
class _Entry:
    head: list[str] = field(default_factory=list)
    start: str = ""
    end: str = ""
    current: bool = False
    bullets: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _sections(lines: list[Line]) -> dict[str, list[Line]]:
    out: dict[str, list[Line]] = {"header": []}
    cur = "header"
    for ln in lines:
        sec = None if ln.bullet else heading_of(ln.text)
        if sec:
            cur = sec
            out.setdefault(cur, [])
            label, separator, body = ln.text.partition(":")
            if separator and heading_of(label) == sec and body.strip():
                out[cur].append(Line(body.strip(), ln.bullet, len(body.strip())))
            continue
        out.setdefault(cur, []).append(ln)
    return out


def _entries(lines: list[Line]) -> list[_Entry]:
    """Group a section into entries: header lines, a date range, then bullets (or plain note lines)."""
    entries: list[_Entry] = []
    cur: _Entry | None = None
    for ln in lines:
        m = DATE_RANGE.search(ln.text)
        if ln.bullet and not m:
            if cur is None:
                cur = _Entry()
                entries.append(cur)
            cur.bullets.append(ln.text)
            continue
        if m:
            rest = (ln.text[:m.start()] + " " + ln.text[m.end():]).strip(" ,|·•-–—()")
            if cur is None or cur.start or cur.bullets or cur.notes:   # else: header lines waiting for their dates
                cur = _Entry()
                entries.append(cur)
            cur.start, cur.end = m.group(1).strip(), m.group(2).strip()
            cur.current = bool(_NOW_RX.fullmatch(cur.end))
            if cur.current:
                cur.end = ""
            if rest:
                cur.head.append(rest)
            continue
        if cur is None or cur.bullets or (cur.start and cur.notes):
            cur = _Entry()
            entries.append(cur)
        if cur.start and not ln.bullet and len(ln.text) > 60:
            cur.notes.append(ln.text)                       # a paragraph under a dated entry (no bullet symbols)
        else:
            cur.head.append(ln.text)
    return [e for e in entries if e.head or e.bullets]


def _role_company(head: list[str]) -> tuple[str, str, str]:
    """(role, company, location) from an entry's header lines, by what each part looks like."""
    parts = [p.strip(" ()") for h in head for p in _SPLIT.split(h) if p.strip(" ()")]
    location = next((p for p in parts if _PLACE.search(p) and len(p) <= 40 and not _TITLE_WORDS.search(p)), "")
    rest = [p for p in parts if p != location]
    role = next((p for p in rest if _TITLE_WORDS.search(p)), "")
    company = next((p for p in rest if p != role), "")
    if not role and rest:                                  # no title word anywhere: first part is the role by convention
        role, company = rest[0], next(iter(rest[1:]), "")
    return role[:120], company[:120], location[:80]


def _name(header: list[Line]) -> tuple[str, str]:
    """(name, headline) from the top of the resume."""
    name, headline = "", ""
    for i, ln in enumerate(header[:6]):
        t = ln.text
        if EMAIL.search(t) or PHONE.search(t) or URL.search(t) or LINKEDIN.search(t) or has_date(t):
            continue
        tokens = t.split()
        if tokens and sum(len(x) == 1 for x in tokens) >= max(3, len(tokens) - 1):      # "P R I Y A   R A M A N"
            t = re.sub(r"\s{2,}", "|", ln.text).replace(" ", "").replace("|", " ")
            tokens = t.split()
        if not name and 1 < len(tokens) <= 5 and all(re.fullmatch(r"[^\W\d_][\w.'’-]*", x) for x in tokens) \
                and not _TITLE_WORDS.search(t) and not heading_of(t):
            name = " ".join(x if not x.isupper() or len(x) <= 3 else x.title() for x in tokens)
            nxt = header[i + 1].text if i + 1 < len(header) else ""
            if nxt and len(nxt) <= 90 and not (EMAIL.search(nxt) or PHONE.search(nxt) or URL.search(nxt)):
                headline = nxt
            break
    return name, headline


def _contacts(text: str) -> dict[str, str]:
    top = "\n".join(text.splitlines()[:30])
    email = EMAIL.search(text)
    li = LINKEDIN.search(text)
    phone = next((m.group(0).strip() for m in PHONE.finditer(top) if 10 <= len(re.sub(r"\D", "", m.group(0))) <= 15
                  and not DATE_RANGE.search(m.group(0))), "")
    site = next((m.group(0).rstrip(".") for m in URL.finditer(top) if "linkedin.com" not in m.group(0).lower()
                 and "@" not in m.group(0)), "")
    city = ""
    for ln in text.splitlines()[:8]:
        if EMAIL.search(ln) or PHONE.search(ln):
            city = next((p.strip() for p in re.split(r"\s*[|•·]\s*", ln) if _PLACE.search(p) and len(p.strip()) <= 40
                         and not EMAIL.search(p) and not PHONE.search(p)), "")
            if city:
                break
    return {"email": email.group(0) if email else "", "linkedin": li.group(0).rstrip("/") if li else "",
            "phone": phone, "website": site, "city": city}


def _skill_items(lines: list[Line]) -> list[str]:
    out: list[str] = []
    for ln in lines:
        t = re.sub(r"^[^:]{2,30}:\s*", "", ln.text)            # "Languages: Python, Go" -> "Python, Go"
        for skill in vocab_hits(t):
            if "/" in skill:
                t = SKILL_PATTERNS[skill].sub(lambda m: m.group(0).replace("/", "\0"), t)
        for part in re.split(r"\s*(?:,|\||;|•|·|/(?!\w*/)|\s{2,})\s*", t):
            p = part.replace("\0", "/").strip(" .()")
            if 1 < len(p) <= 40 and len(p.split()) <= 4 and not any(norm(p) == norm(x) for x in out):
                out.append(p)
    return out


def _skills(secs: dict[str, list[Line]], text: str) -> list[Skill]:
    skills: list[Skill] = []
    for n in [*_skill_items(secs.get("skills", [])), *sorted(vocab_hits(text))]:
        if n and not any(same_skill(s.name, n) for s in skills):
            skills.append(Skill(id=f"s{len(skills) + 1}", name=n))
    return skills[:80]


def _linker(skills: list[Skill]):
    def ids_for(texts: list[str]) -> list[str]:
        blob = " ".join(texts)
        return [s.id for s in skills if s.name and re.search(rf"(?<![\w+#]){re.escape(s.name)}(?![\w+#])", blob, re.I)]
    return ids_for


def _experience(secs: dict[str, list[Line]], ids_for) -> list[Experience]:
    out: list[Experience] = []
    for key, vol in (("experience", False), ("volunteering", True)):
        for e in _entries(secs.get(key, [])):
            role, company, location = _role_company(e.head)
            if role or company:
                bullets = (e.bullets + e.notes)[:15]
                out.append(Experience(id=f"e{len(out) + 1}", role=role, company=company, location=location, start=e.start,
                                      end=e.end, current=e.current, volunteering=vol, bullets=bullets,
                                      skill_ids=ids_for([*e.head, *bullets])))
    return out[:40]


def _projects(secs: dict[str, list[Line]], ids_for) -> list[Project]:
    out: list[Project] = []
    for e in _entries(secs.get("projects", [])):
        head = " ".join(e.head)
        link = URL.search(head) or URL.search(" ".join(e.bullets))
        name = _SPLIT.split(URL.sub("", head).strip(" ()|"))[0].strip(" ()") if head else ""
        if not name and e.bullets and ":" in e.bullets[0][:60]:
            name = e.bullets[0].split(":")[0]
        if name:
            out.append(Project(id=f"p{len(out) + 1}", name=name[:120], link=link.group(0).rstrip(").,") if link else "",
                               start=e.start, end=e.end, bullets=(e.bullets + e.notes)[:15], skill_ids=ids_for([head, *e.bullets])))
    return out[:40]


def _education(secs: dict[str, list[Line]]) -> list[Education]:
    out: list[Education] = []
    for e in _entries(secs.get("education", [])):
        parts = [p.strip() for h in e.head for p in re.split(r"\s*(?:\||,|\s[-–—]\s)\s*", h) if p.strip()]
        degree = next((p for p in parts if _DEGREE.search(p)), "")
        school = next((p for p in parts if _SCHOOL.search(p) and p != degree), "") or \
            next((p for p in parts if p != degree and not _PLACE.fullmatch(p.lower())), "")
        notes = [*e.bullets, *e.notes, *(p for p in parts if p not in (degree, school) and re.search(r"\d", p))]
        if degree or school:
            out.append(Education(id=f"d{len(out) + 1}", degree=degree[:150], school=school[:150], start=e.start, end=e.end,
                                 notes="; ".join(notes)[:300]))
    return out[:20]


def _certifications(secs: dict[str, list[Line]]) -> list[Certification]:
    out: list[Certification] = []
    for ln in secs.get("certifications", []):
        year = (_LONE_YEAR.findall(ln.text) or [""])[-1]
        # split on commas, pipes and brackets only: "Solutions Architect - Associate" is one name
        parts = [p.strip() for p in re.split(r"\s*(?:,|\||\()\s*", ln.text.replace(")", "")) if p.strip() and p.strip() != year]
        if parts:
            out.append(Certification(id=f"c{len(out) + 1}", name=parts[0][:150], issuer=(parts[1] if len(parts) > 1 else "")[:100],
                                     year=re.sub(r"\D", "", year)[-4:] if year else ""))
    return out[:40]


def _languages(secs: dict[str, list[Line]]) -> list[Language]:
    out: list[Language] = []
    for item in _skill_items(secs.get("languages", [])):
        m = _LANG_LEVEL.search(item)
        name = (item[:m.start()] if m else item).strip(" -:()")
        if name and len(name.split()) <= 3:
            out.append(Language(name=name, level=m.group(0).strip(" ()") if m else ""))
    return out


def parse(text: str) -> Profile:
    secs = _sections(logical_lines(text))
    header = secs.get("header", [])
    experience_sections = secs
    if "experience" not in secs:
        first_date = next((i for i, ln in enumerate(header) if has_date(ln.text)), None)
        if first_date is not None:
            start = first_date
            if first_date and _TITLE_WORDS.search(header[first_date - 1].text):
                start -= 1
            experience_sections = {**secs, "experience": header[start:]}
    name, headline = _name(header)
    contacts = _contacts(text)
    summary = [ln.text for ln in secs.get("summary", [])] or \
        [ln.text for ln in header if len(ln.text) > 120 and not EMAIL.search(ln.text)][:1]   # a paragraph under the contacts
    skills = _skills(secs, text)
    ids_for = _linker(skills)
    basics = Basics(name=name, headline=headline, email=contacts["email"], phone=contacts["phone"], city=contacts["city"],
                    linkedin=contacts["linkedin"], website=contacts["website"], summary=" ".join(summary)[:1500])
    return Profile(basics=basics, skills=skills, languages=_languages(secs), experience=_experience(experience_sections, ids_for),
                   projects=_projects(secs, ids_for), education=_education(secs), certifications=_certifications(secs))
