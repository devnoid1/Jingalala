"""Read a LinkedIn "Get a copy of your data" export (ZIP of CSV files) into the structured resume profile.

Why a file and not the LinkedIn API: sign-in with LinkedIn only returns name, email and photo, the Profile API is
partner-only, and scraping profiles is forbidden (CLAUDE.md section 1). The user downloads their own data and
uploads it, so everything here is the user's own text.

Deterministic and free: no model, nothing stored, nothing sent anywhere. Every field is copied from a CSV cell; an
absent cell stays empty (never invented). Like resume_import, the caller shows the result for review and the
user saves it through PUT /api/me/resume-profile.

Defensive: only the known CSV members are read (by base name, never extracted to disk, so path tricks do nothing),
each is capped in uncompressed size, and row counts are capped.
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
from dataclasses import dataclass, field

from .resume_import import ResumeError
from .tailoring.profile import (
    Basics,
    Certification,
    Education,
    Experience,
    Language,
    Profile,
    Project,
    Skill,
)
from .tailoring.skills import same_skill

MAX_ZIP_BYTES = 1_900_000            # request bodies are capped at 2 MB (MAX_REQUEST_BYTES)
MAX_MEMBER_BYTES = 3_000_000         # uncompressed, per CSV (zip-bomb guard)
MAX_ROWS = 200
KNOWN = ("profile", "positions", "education", "skills", "certifications", "languages", "projects", "email addresses")
SMALL_EXPORT_HINT = ("Request only the parts you need: on LinkedIn go to Settings > Data privacy > Get a copy of your data, "
                     "choose \"Want something in particular?\" and tick Profile, Positions, Education, Skills, Certifications, "
                     "Languages and Projects.")


@dataclass
class LinkedInReading:
    profile: Profile
    warnings: list[str] = field(default_factory=list)
    found: list[str] = field(default_factory=list)


def _clean(value: str | None) -> str:
    return re.sub(r"[ \t]+", " ", (value or "").replace("\r", "")).strip()


def _read_member(zf: zipfile.ZipFile, info: zipfile.ZipInfo) -> str:
    if info.file_size > MAX_MEMBER_BYTES:
        raise ResumeError(f"{info.filename.rsplit('/', 1)[-1]} is too large to read.", 413)
    with zf.open(info) as fh:
        raw = fh.read(MAX_MEMBER_BYTES + 1)
    if len(raw) > MAX_MEMBER_BYTES:                      # the header lied about the size
        raise ResumeError("That export is too large to read.", 413)
    return raw.decode("utf-8-sig", errors="replace")


def _rows(text: str, required: str) -> list[dict[str, str]]:
    """CSV rows keyed by header. Some exports start with a "Notes:" preamble, so find the real header row first."""
    lines = text.splitlines()
    start = next((i for i, ln in enumerate(lines) if required.casefold() in ln.casefold()), None)
    if start is None:
        return []
    reader = csv.DictReader(io.StringIO("\n".join(lines[start:])))
    out = []
    for row in reader:
        clean = {_clean(k).casefold(): _clean(v) for k, v in row.items() if k}
        if any(clean.values()):
            out.append(clean)
        if len(out) >= MAX_ROWS:
            break
    return out


def _members(data: bytes) -> dict[str, str]:
    if not data:
        raise ResumeError("The file is empty.")
    if len(data) > MAX_ZIP_BYTES:
        raise ResumeError(f"That file is larger than {MAX_ZIP_BYTES / 1_000_000:.1f} MB. {SMALL_EXPORT_HINT}", 413)
    if data[:4] != b"PK\x03\x04":
        raise ResumeError("Upload the .zip you downloaded from LinkedIn (or the Profile PDF on the other option).", 415)
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise ResumeError("We couldn't open that ZIP.") from exc
    out: dict[str, str] = {}
    with zf:
        for info in zf.infolist():
            base = info.filename.replace("\\", "/").rsplit("/", 1)[-1]
            name = base.rsplit(".", 1)[0].strip().casefold()
            if base.lower().endswith(".csv") and name in KNOWN and name not in out and not info.is_dir():
                out[name] = _read_member(zf, info)
    return out


def _bullets(description: str) -> list[str]:
    """The user's own description, line by line (bullet glyphs dropped). One paragraph stays one entry."""
    lines = [re.sub(r"^[\s\-*•·▪◦]+", "", ln).strip() for ln in description.splitlines()]
    return [ln for ln in lines if len(ln) >= 3]


def _name_parts(parts: list[str]) -> str:
    return " ".join(p for p in parts if p)


def read_export(data: bytes) -> LinkedInReading:
    files = _members(data)
    found = sorted(n for n in files)
    if not found:
        raise ResumeError("That ZIP has no LinkedIn profile files (Profile.csv, Positions.csv ...). " + SMALL_EXPORT_HINT)

    warnings: list[str] = []
    basics = Basics()
    if "profile" in files:
        rows = _rows(files["profile"], "first name")
        if rows:
            p = rows[0]
            websites = re.findall(r"https?://[^\s,\]\[]+", p.get("websites", ""))
            basics = Basics(name=_name_parts([p.get("first name", ""), p.get("last name", "")]), headline=p.get("headline", ""),
                            summary=p.get("summary", ""), city=p.get("geo location", ""), website=websites[0] if websites else "")
    if "email addresses" in files:
        mails = _rows(files["email addresses"], "email address")
        primary = next((m for m in mails if m.get("primary", "").casefold() == "yes"), mails[0] if mails else None)
        if primary:
            basics.email = primary.get("email address", "")

    skills: list[Skill] = []

    def add_skill(name: str) -> str:
        for s in skills:
            if same_skill(s.name, name):
                return s.id
        skills.append(Skill(id=f"s{len(skills) + 1}", name=name))
        return skills[-1].id

    for r in _rows(files.get("skills", ""), "name"):
        if r.get("name"):
            add_skill(r["name"])

    experience = []
    for r in _rows(files.get("positions", ""), "company name"):
        role, company = r.get("title", ""), r.get("company name", "")
        if not (role or company):
            continue
        start, end = r.get("started on", ""), r.get("finished on", "")
        experience.append(Experience(id=f"e{len(experience) + 1}", role=role, company=company, location=r.get("location", ""),
                                     start=start, end=end, current=bool(start) and not end, bullets=_bullets(r.get("description", ""))))
    if "positions" not in files:
        warnings.append("Positions.csv wasn't in the export, so no work experience was read.")

    education = [Education(id=f"d{i}", degree=r.get("degree name", ""), school=r.get("school name", ""), start=r.get("start date", ""),
                           end=r.get("end date", ""), notes=r.get("notes", ""))
                 for i, r in enumerate((r for r in _rows(files.get("education", ""), "school name") if r.get("school name") or r.get("degree name")), start=1)]
    certs = [Certification(id=f"c{i}", name=r["name"], issuer=r.get("authority", ""), year=(r.get("finished on") or r.get("started on", "")))
             for i, r in enumerate((r for r in _rows(files.get("certifications", ""), "name") if r.get("name")), start=1)]
    languages = [Language(name=r["name"], level=r.get("proficiency", ""))
                 for r in _rows(files.get("languages", ""), "name") if r.get("name")]
    projects = [Project(id=f"p{i}", name=r["title"], link=r.get("url", ""), start=r.get("started on", ""), end=r.get("finished on", ""),
                        bullets=_bullets(r.get("description", "")))
                for i, r in enumerate((r for r in _rows(files.get("projects", ""), "title") if r.get("title")), start=1)]

    if not basics.name:
        warnings.append("No name was found in Profile.csv. Add it before saving.")
    if experience and not any(e.bullets for e in experience):
        warnings.append("Your LinkedIn roles have no descriptions, so a tailored resume has little to work from. Add a few bullets under each role.")
    warnings.append("LinkedIn doesn't export your phone number, country or LinkedIn URL. Add them if you want them on your resume.")
    return LinkedInReading(Profile(basics=basics, skills=skills, languages=languages, experience=experience, projects=projects,
                                   education=education, certifications=certs), warnings, found)
