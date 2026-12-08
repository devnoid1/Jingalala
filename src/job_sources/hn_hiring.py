"""Every job post from Hacker News's monthly "Ask HN: Who is hiring?" threads, kept in sync (the data hnhiring.com indexes).

Why (2026-11-25): the owner asked for all of hnhiring.com's jobs. That site has no API; it indexes the HN threads, so we
read the same threads from HN's own public API (Algolia HN Search, keyless and documented for programmatic use) rather
than copying a third-party site. The per-search source `hn_whoishiring` kept only the comments matching one of the
refresh's ~45 search words, so most of a thread (about 240 posts a month) never arrived, and closed posts stayed open.

  threads       the latest `months` "Who is hiring?" stories by the official `whoishiring` account
  posts         each thread's top-level comments in one call (/items/{id}); deleted or flagged ones have no text
  parse         the header line HN asks posters to use, "Company | Role | Location | REMOTE/ONSITE | Full-time | $ | URL",
                read field by field (fields come in any order); a post that says the roles are filled is skipped
  sweep         stores posts not seen before and expires stored `hn_whoishiring` posts no longer in those threads
                (older than `months`, deleted, or marked filled). If the threads answer with fewer than EXPIRE_FLOOR
                posts it changes nothing that day (an API glitch must not close every HN job).

Each post's id is its HN comment id, so a post is stored once whatever the parser later reads from it. The stored url is
the HN comment (attribution, and where the poster says how to apply). The posting's own link, when it gives one, is kept
as company_website, which the logo and founder enrichment batches read. Scrape and store only: no contacts, no email.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable, Coroutine, Mapping
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from src.core.models import Job
from src.job_sources.models import JobRecord
from src.job_sources.service import store_jobs

SOURCE = "hn_whoishiring"
SEARCH_API = "https://hn.algolia.com/api/v1/search_by_date"
ITEM_API = "https://hn.algolia.com/api/v1/items/{id}"
DEFAULT_MONTHS = 3
EXPIRE_FLOOR = 100            # fewer posts than this across the threads = a glitch, so nothing is expired

_FILLED = re.compile(r"no longer (?:taking|accepting|hiring|looking)|(?:roles?|positions?) (?:have been|has been|are|is) filled|"
                     r"\bposition filled\b|\bclosed\b.{0,20}\bapplications\b", re.I)
_URL = re.compile(r"^(?:https?://|www\.)\S+$|^[a-z0-9-]+(?:\.[a-z0-9-]+)+(?:/\S*)?$", re.I)
_SALARY = re.compile(r"[$€£₹¥]\s?\d|\d\s?k\b|\bequity\b|\bper (?:hour|month|year|annum)\b|/\s?(?:hr|hour|month|mo|year|yr)\b|"
                     r"\b(?:usd|eur|gbp|inr|chf)\b", re.I)
_TYPE = re.compile(r"\b(full[- ]?time|part[- ]?time|contract(?:or)?|intern(?:ship)?s?|freelance|temporary|permanent|ft|pt)\b", re.I)
_MODE = re.compile(r"\b(remote|onsite|on-site|on site|hybrid|in[- ]office|in[- ]person|wfh)\b", re.I)
_ROLE = re.compile(
    r"\b(engineers?|developers?|designers?|managers?|scientists?|leads?|architects?|analysts?|directors?|head of|founding|"
    r"sre|devops|researchers?|research|product|marketing|sales|recruiters?|operations|ops|support|writers?|accountants?|counsel|"
    r"interns?|phd|positions|roles|cto|vp|consultants?|specialists?|administrators?|technicians?|associates?|"
    r"representatives?|executives?|staff|principal|full[- ]?stack|frontend|front[- ]end|backend|back[- ]end|ml|ai|"
    r"data|security|mobile|ios|android|qa|sdet|hardware|firmware|embedded|software|programmer|growth|success|"
    r"partnerships|go[- ]?to[- ]?market|bizops|finance|legal|people|hr|talent|controller|economist|editor|"
    r"teacher|tutor|physician|nurse|mechanical|electrical|robotics|platform|infrastructure)\b", re.I)
_PAREN = re.compile(r"\s*\([^)]*\)")
_SPACES = re.compile(r"\s+")


def _clean(text: str) -> str:
    return _SPACES.sub(" ", text or "").strip(" -–—:;,.")


def _work_mode(text: str) -> str | None:
    found = {m.group(1).lower().replace(" ", "-") for m in _MODE.finditer(text)}
    if "hybrid" in found:
        return "hybrid"
    remote = bool(found & {"remote", "wfh"})
    onsite = bool(found & {"onsite", "on-site", "in-office", "in-person"})
    if remote and onsite:
        return "hybrid"
    return "remote" if remote else "onsite" if onsite else None


def _site(field: str) -> str | None:
    url = field.strip().rstrip(".,)")
    if not _URL.match(url) or "@" in url:
        return None
    return url if url.lower().startswith("http") else "https://" + url


def parse_header(header: str) -> dict[str, Any] | None:
    """Company, title, location, work mode, type, salary text and website from "Company | Role | Location | ..."."""
    fields = [_clean(f) for f in header.split("|")]
    fields = [f for f in fields if f]
    if len(fields) < 2:
        return None
    first = re.sub(r"[:\s]*(?:https?://|www\.)\S+", "", fields[0])      # "Don't Use This Code: https://dutc.io"
    company = _clean(_PAREN.sub("", first)) or _clean(first)
    if not 1 <= len(company) <= 80 or company.lower().startswith(("update", "edit", "we ", "i ", "backed by")):
        return None
    out: dict[str, Any] = {"company": company, "title": "", "location": "", "website": None, "salary": "", "type": ""}
    places: list[str] = []
    for f in fields[1:]:
        site = _site(f)
        if site:
            out["website"] = out["website"] or site
        elif _SALARY.search(f) and not _ROLE.search(f):
            out["salary"] = out["salary"] or f
        elif _TYPE.fullmatch(f.strip()) or (_TYPE.search(f) and len(f) <= 30 and not _ROLE.search(f)):
            out["type"] = out["type"] or f
        elif not out["title"] and _ROLE.search(f) and not (_MODE.match(f) and len(f) < 25):
            out["title"] = tidy_role(f)[:200] or f[:200]
        elif len(f) <= 120:
            places.append(f)
    out["mode"] = _work_mode(header)
    plain = [p for p in places if not _MODE.fullmatch(p.strip())]
    out["location"] = (plain[0] if plain else places[0] if places else "")[:200]
    if not out["title"]:
        out["title"] = "Open roles"
    return out


MAX_ROLES = 8
_ROLE_LINE = re.compile(r"^(?:[-*•·▪◦]\s*|\d{1,2}[.)]\s*)?(?P<role>[^:|–—\n]{3,90}?)\s*(?P<delim>:|\||–|—|\s-\s|$)")
_NOT_ROLE = re.compile(r"^(?:we|you|i|our|the|to apply|apply|join|if|about|salary|location|email|contact|visit|check|see|"
                       r"please|send|benefits|perks|tech stack|stack|why|what|who|how|interested|hey|hi)\b", re.I)
_SENTENCE = re.compile(r"\b(?:is|are|was|we're|we’re|you'll|you’ll|will|have|has|looking|hiring|building|help)\b", re.I)
_GENERIC_TITLE = re.compile(r"\b(?:multiple|various|several|many|open roles|openings|positions|roles)\b|^engineers?$", re.I)


_LIST_HEADING = re.compile(r"^(?:all |open |current |other )?(?:open )?(?:roles|positions|openings|jobs)\b|\ball (?:open )?roles\b", re.I)
_MONEY_TAIL = re.compile(r"\s*[,(\[]?\s*(?:[$€£₹¥]|usd|eur|gbp)\s?[\d.,]+\s*[km]?\b.*$", re.I)


def tidy_role(role: str) -> str:
    """'Director of Partnerships, $160' -> 'Director of Partnerships'; '++ iOS Engineer [Tech Stack' -> 'iOS Engineer'."""
    role = re.sub(r"^[^\w(]+", "", role)
    role = _MONEY_TAIL.sub("", role)
    for open_, close in (("(", ")"), ("[", "]")):
        if role.count(open_) > role.count(close):
            role = role[: role.rfind(open_)]
    return _clean(role)


def body_roles(lines: list[str]) -> list[str]:
    """Role names a post lists below its header ("- Head of ML: link", "* Networking Engineer | $190k", "Founding engineer")."""
    out: list[str] = []
    for raw in lines:
        line = raw.strip()
        if not line or len(line) > 200:
            continue
        m = _ROLE_LINE.match(line)
        if not m:
            continue
        role = tidy_role(m.group("role"))
        if not role or _LIST_HEADING.match(role):
            continue
        bullet = line[:1] in "-*•·▪◦" or line[:2].rstrip(".)").isdigit()
        listed = bullet or m.group("delim") != "" or (len(line) <= 60 and not line.endswith("."))
        if (listed and _ROLE.search(role) and len(role.split()) <= 9 and not _NOT_ROLE.match(role)
                and not _SENTENCE.search(role) and not _site(role) and "@" not in role
                and role.casefold() not in {r.casefold() for r in out}):
            out.append(role[:200])
        if len(out) >= MAX_ROLES:
            break
    return out


def parse_post(comment: Mapping[str, Any], text: str, thread_title: str = "") -> list[dict[str, Any]]:
    """Provider rows (JobRecord.from_dict shape) for one top-level comment: one per role it lists. Empty when the post
    says its roles are filled, or isn't a job post."""
    if not text or _FILLED.search(text[:400]):
        return []
    lines = text.split("\n")
    if "|" not in lines[0]:
        return []
    head = parse_header(lines[0])
    raw_id = comment.get("id", comment.get("objectID"))
    cid = "" if raw_id is None else str(raw_id)
    if head is None or not cid:
        return []
    roles = [head["title"]]
    if head["title"] == "Open roles" or _GENERIC_TITLE.search(head["title"]):
        roles = body_roles(lines[1:]) or roles
    mode = head["mode"]
    base = {
        "provider_id": cid, "company": head["company"], "location": head["location"] or ("Remote" if mode == "remote" else ""),
        "description": text, "url": f"https://news.ycombinator.com/item?id={cid}", "company_website": head["website"],
        "posted_date": comment.get("created_at"), "work_mode": mode, "has_remote": True if mode in ("remote", "hybrid") else None,
        "tags": [t for t in (thread_title.replace("Ask HN: ", "").strip(),) if t],
    }
    if len(roles) == 1:
        return [{**base, "job_id": f"{SOURCE}:{cid}", "title": roles[0]}]
    return [{**base, "job_id": f"{SOURCE}:{cid}:{i}", "title": role} for i, role in enumerate(roles)]


# ── fetching ─────────────────────────────────────────────────────────────────────────────────────────────

async def threads(months: int = DEFAULT_MONTHS) -> list[dict[str, Any]]:
    """The latest `months` "Who is hiring?" stories, newest first."""
    from src.job_sources.sources._http import get_json

    data = await get_json(SEARCH_API, params={"tags": "story,author_whoishiring", "hitsPerPage": max(6, months * 3)})
    hits = [h for h in data.get("hits", []) if "who is hiring" in (h.get("title") or "").lower()]
    return [{"id": h["objectID"], "title": h.get("title") or ""} for h in hits[:months]]


async def thread_posts(thread: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Provider rows for every live job post in one thread."""
    from src.job_sources.sources._http import get_json, html_to_text

    item = await get_json(ITEM_API.format(id=thread["id"]))
    rows = []
    for c in item.get("children") or []:
        rows += parse_post(c, html_to_text(c.get("text")), thread.get("title", ""))
    return rows


async def fetch_all(months: int = DEFAULT_MONTHS) -> tuple[bool, list[dict[str, Any]], int]:
    """(every thread answered, rows from all of them, number of threads)."""
    try:
        found = await threads(months)
    except Exception:  # the API is down: nothing changes today
        return False, [], 0
    results = await asyncio.gather(*(thread_posts(t) for t in found), return_exceptions=True)
    rows = [r for res in results if isinstance(res, list) for r in res]
    ok = bool(found) and not any(isinstance(res, BaseException) for res in results)
    return ok, rows, len(found)


def records(rows: list[Mapping[str, Any]]) -> list[JobRecord]:
    """Rows newest thread first. A company that reposts a role every month keeps only its newest post (the older one is
    then expired by the sweep), so the Jobs page never lists the same role two or three times."""
    out: dict[str, JobRecord] = {}
    roles: set[tuple[str, str]] = set()
    for row in rows:
        rec = JobRecord.from_dict(row, SOURCE)
        if rec is None or rec.job_id in out:
            continue
        key = (_clean(rec.company).casefold(), _clean(rec.title).casefold())
        if key in roles:
            continue
        roles.add(key)
        out[rec.job_id] = rec
    return list(out.values())


def sweep(db: Session, months: int = DEFAULT_MONTHS, *, apply: bool = True, now: datetime | None = None,
          runner: Callable[[Coroutine[Any, Any, Any]], Any] = asyncio.run) -> dict[str, int]:
    """Fetch the threads; with apply, store new posts and sync open/closed. A dry run writes nothing."""
    now = now or datetime.now(UTC).replace(tzinfo=None)
    ok, rows, n_threads = runner(fetch_all(months))
    recs = records(rows)
    seen = {r.job_id for r in recs}
    counts = {"threads": n_threads, "posts": len(recs), "new": 0, "expired": 0, "reopened": 0, "guarded": 0}
    if not ok or len(recs) < EXPIRE_FLOOR:
        counts["guarded"] = 1
    existing = {jid for (jid,) in db.query(Job.job_id).filter(Job.job_id.in_(seen))} if seen else set()
    gone = db.query(Job).filter(Job.source == SOURCE, Job.expired_at.is_(None))
    if seen:
        gone = gone.filter(Job.job_id.notin_(seen))
    back = db.query(Job).filter(Job.job_id.in_(seen), Job.expired_at.isnot(None)) if seen else None
    if not apply:
        counts["new"] = len(seen - existing)
        if not counts["guarded"]:
            counts["expired"] = gone.count()
            counts["reopened"] = back.count() if back is not None else 0
        return counts
    if recs:
        counts["new"] = store_jobs(db, recs)
    if not counts["guarded"]:
        counts["expired"] = gone.update({Job.expired_at: now}, synchronize_session=False)
        counts["reopened"] = back.update({Job.expired_at: None}, synchronize_session=False) if back is not None else 0
        db.commit()
    return counts
