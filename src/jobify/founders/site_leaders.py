"""Find who leads a company from the company's OWN public website. Conservative by design.

Used only by the offline batch enricher (`enrich.py`, CLI `founders-enrich`); no customer route imports it, so the
API image never loads bs4/httpx for it. It does NOT scrape LinkedIn, X or search-result pages, never guesses or
permutes an email, and never probes a mail server.

Returns only people whose name AND leadership title literally appear on the page, never a guess:
    founder / co-founder / CEO / CTO / VP or Head or Director of Engineering / Engineering Manager.
An email is returned only if a mailto: link sits in the same card as that person.

Fetching is the risky part of this feature (a server fetching URLs it derives from a company name), so:
* SSRF: the host must resolve ONLY to public addresses (no private, loopback, link-local, reserved), checked
  before every request and on every redirect; http/https on ports 80/443 only.
* Polite: honours robots.txt, identifies itself, short timeouts, a handful of requests per lookup, and each
  page is read up to a size cap.
* The domain is VERIFIED, not assumed: a guessed domain is used only if its homepage names the company, so
  "Mosaic" never turns into someone else's mosaic.com.
"""

from __future__ import annotations

import asyncio
import ipaddress
import json
import logging
import re
import socket
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

log = logging.getLogger(__name__)

USER_AGENT = "JobifyBot/1.0 (+https://jingalala.work; reads a company's public leadership page)"
MAX_BYTES = 1_500_000
TIMEOUT = 6.0
MAX_REDIRECTS = 3
PAGES = (
    "/leadership",
    "/about",
    "/company",
    "/about-us",
    "/team",
    "/about/leadership",
    "/about/team",
    "/leadership-team",
    "/our-team",
    "/company/leadership",
    "/executive-team",
    "/people",
)
TLDS = ("com", "io", "ai", "co", "app", "dev")

# (rank, regex). Lower rank = more relevant to a candidate asking about an engineering role.
_TITLES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("CTO", re.compile(r"\b(?:co-?founder\s*(?:&|and|/)\s*)?(?:CTO|chief technology officer|chief technical officer)\b", re.I)),
    ("VP of Engineering", re.compile(r"\b(?:VP|vice president)(?:\s+of)?\s+engineering\b", re.I)),
    ("Head of Engineering", re.compile(r"\bhead of engineering\b", re.I)),
    ("Director of Engineering", re.compile(r"\bdirector(?:\s+of)?\s+engineering\b", re.I)),
    ("Engineering Manager", re.compile(r"\bengineering manager\b", re.I)),
    ("Co-founder & CEO", re.compile(r"\bco-?founder\s*(?:&|and|/)\s*CEO\b", re.I)),
    ("Founder & CEO", re.compile(r"\bfounder\s*(?:&|and|/)\s*CEO\b", re.I)),
    ("Co-founder", re.compile(r"\bco-?founder\b", re.I)),
    ("Founder", re.compile(r"\bfounder\b", re.I)),
    ("CEO", re.compile(r"\b(?:CEO|chief executive officer)\b", re.I)),
)
_NAME = re.compile(r"[A-Z][A-Za-z'’.\-]{1,24}(?: [A-Z][A-Za-z'’.\-]{1,24}){1,3}")
_NOT_NAME = {
    "our", "team", "meet", "the", "about", "leadership", "company", "chief", "officer", "engineering", "manager", "director",
    "head", "founder", "founders", "executive", "management", "board", "advisors", "investors", "careers", "contact", "us",
    "we", "join", "read", "more", "learn", "view", "profile", "linkedin", "twitter", "vice", "president", "technology",
    "technical", "product", "design", "people", "co", "cofounder", "ceo", "cto", "coo", "cfo", "cpo", "vp", "former", "interim", "culture", "values", "mission", "story", "press", "blog", "jobs", "open",
}
_LINKEDIN = re.compile(r"^https?://([a-z]{2,3}\.)?linkedin\.com/in/[\w\-%.]+/?$", re.I)


@dataclass
class Leader:
    name: str
    title: str
    rank: int
    source_url: str
    linkedin: str | None = None
    email: str | None = None
    via: str = "page"                      # "json-ld" | "page"


@dataclass
class SiteResult:
    domain: str | None = None
    leaders: list[Leader] = field(default_factory=list)
    note: str | None = None


# ── safe fetching ────────────────────────────────────────────────────────────

def _public_ip(ip: str) -> bool:
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return not (a.is_private or a.is_loopback or a.is_link_local or a.is_reserved or a.is_multicast or a.is_unspecified)


async def host_is_public(host: str) -> bool:
    """True only if every address the host resolves to is a public one."""
    if not host or "." not in host:
        return False
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except OSError:
        return False
    ips = {i[4][0] for i in infos}
    return bool(ips) and all(_public_ip(ip) for ip in ips)


def _allowed_url(url: str) -> bool:
    p = urlparse(url)
    return p.scheme in ("http", "https") and p.port in (None, 80, 443) and bool(p.hostname) and not p.username


async def safe_get(client: httpx.AsyncClient, url: str) -> tuple[str, str] | None:
    """(final_url, html) for a public http(s) page, or None. Re-validates every redirect hop."""
    for _ in range(MAX_REDIRECTS + 1):
        if not _allowed_url(url) or not await host_is_public(urlparse(url).hostname or ""):
            return None
        try:
            async with client.stream("GET", url, follow_redirects=False) as resp:
                if resp.status_code in (301, 302, 303, 307, 308):
                    loc = resp.headers.get("location")
                    if not loc:
                        return None
                    url = urljoin(url, loc)
                    continue
                ctype = resp.headers.get("content-type", "")
                if resp.status_code != 200 or "html" not in ctype.lower():
                    return None
                chunks, size = [], 0
                async for chunk in resp.aiter_bytes():
                    size += len(chunk)
                    chunks.append(chunk)
                    if size >= MAX_BYTES:
                        break
                return url, b"".join(chunks)[:MAX_BYTES].decode(resp.encoding or "utf-8", errors="replace")
        except (httpx.HTTPError, OSError):
            return None
    return None


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=TIMEOUT, headers={"User-Agent": USER_AGENT, "Accept": "text/html"})


async def robots_allows(client: httpx.AsyncClient, base: str, path: str) -> bool:
    """True if robots.txt permits our agent to fetch `path`. A missing/unreadable robots.txt means allowed."""
    got = await safe_get_text(client, base + "/robots.txt")
    if got is None:
        return True
    rp = RobotFileParser()
    rp.parse(got.splitlines())
    return rp.can_fetch(USER_AGENT, base + path) and rp.can_fetch("*", base + path)


async def safe_get_text(client: httpx.AsyncClient, url: str) -> str | None:
    if not _allowed_url(url) or not await host_is_public(urlparse(url).hostname or ""):
        return None
    try:
        resp = await client.get(url, follow_redirects=False)
        return resp.text[:100_000] if resp.status_code == 200 else None
    except (httpx.HTTPError, OSError):
        return None


# ── domain resolution (verified) ─────────────────────────────────────────────

def _squash(text: str) -> str:
    text = re.sub(r"\b(inc|llc|ltd|limited|llp|pvt|private|corp|corporation|gmbh|the)\b", " ", (text or "").lower())
    return re.sub(r"[^a-z0-9]", "", text)


def candidate_domains(company: str) -> list[str]:
    slug = _squash(company)
    if not 4 <= len(slug) <= 30:                                                # very short names are too ambiguous to guess
        return []
    return [f"{slug}.{t}" for t in TLDS] + [f"{slug}hq.com"]                    # e.g. datadoghq.com; each is verified before use


def homepage_names_company(html: str, company: str) -> bool:
    """True if the page title / og:site_name / og:title mention the company."""
    want = _squash(company)
    soup = BeautifulSoup(html, "html.parser")
    bits = [soup.title.get_text(" ") if soup.title else ""]
    for key in ("og:site_name", "og:title", "application-name"):
        m = soup.find("meta", attrs={"property": key}) or soup.find("meta", attrs={"name": key})
        if m and m.get("content"):
            bits.append(m["content"])
    return bool(want) and any(want in _squash(b) for b in bits)


async def resolve_site(client: httpx.AsyncClient, company: str, known_domain: str | None = None) -> str | None:
    """A verified website domain for the company, or None."""
    if known_domain:
        host = urlparse(known_domain if "//" in known_domain else f"https://{known_domain}").hostname
        return host.lower().removeprefix("www.") if host and await host_is_public(host) else None
    for domain in candidate_domains(company):
        if not await robots_allows(client, f"https://{domain}", "/"):
            continue
        got = await safe_get(client, f"https://{domain}/")
        if not got:
            continue
        final_host = (urlparse(got[0]).hostname or "").lower().removeprefix("www.")
        if (final_host == domain or (await host_is_public(final_host) and _squash(company) in _squash(final_host))) and homepage_names_company(got[1], company):
            return final_host
    return None


# ── extraction ───────────────────────────────────────────────────────────────

def _classify(title: str) -> tuple[str, int] | None:
    for rank, (label, rx) in enumerate(_TITLES):
        if rx.search(title or ""):
            return label, rank
    return None


def valid_name(text: str) -> str | None:
    text = " ".join((text or "").replace("’", "'").split())
    if not _NAME.fullmatch(text):
        return None
    if any(part in _NOT_NAME for tok in text.split() for part in tok.lower().strip(".").split("-")):
        return None
    return text


def _linkedin_in(node) -> str | None:
    for a in node.find_all("a", href=True):
        if _LINKEDIN.match(a["href"].strip()):
            return a["href"].strip().split("?")[0]
    return None


def _mailto_in(node) -> str | None:
    for a in node.find_all("a", href=True):
        h = a["href"].strip()
        if h.lower().startswith("mailto:"):
            addr = h[7:].split("?")[0].strip()
            if re.fullmatch(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", addr) and not re.match(r"(?:info|hello|contact|support|careers|jobs|hr|press|sales|team|admin)@", addr, re.I):
                return addr
    return None


def _jsonld_people(soup: BeautifulSoup) -> Iterable[dict[str, Any]]:
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or "")
        except (TypeError, ValueError):
            continue
        stack: list[tuple[Any, str]] = [(data, "")] if not isinstance(data, list) else [(item, "") for item in data]
        while stack:
            node, parent_key = stack.pop()
            if isinstance(node, list):
                stack.extend((x, parent_key) for x in node)
            elif isinstance(node, dict):
                kind = node.get("@type")
                if kind == "Person" or (isinstance(kind, list) and "Person" in kind):
                    node["_context_role"] = parent_key
                    yield node
                stack.extend((v, k) for k, v in node.items() if isinstance(v, (dict, list)))


def _extract_from_alt(soup: BeautifulSoup, page_url: str) -> dict[str, Leader]:
    found: dict[str, Leader] = {}
    for el in soup.find_all(["img", "div", "a"], alt=True) + soup.find_all(attrs={"aria-label": True}):
        text = el.get("alt") or el.get("aria-label") or ""
        text = " ".join(text.strip().split())
        if not text or len(text) > 90:
            continue
        m = re.match(r"^(.{3,60}?)(?:\s*,\s+|\s+[–—\-|:]\s+)(.{2,60})$", text)
        if m:
            name, cls = valid_name(m.group(1)), _classify(m.group(2))
            if name and cls and name.lower() not in found:
                card = el.parent or el
                found[name.lower()] = Leader(name, cls[0], cls[1], page_url, _linkedin_in(card), _mailto_in(card), "page")
    return found


def _extract_from_cards(soup: BeautifulSoup, page_url: str) -> dict[str, Leader]:
    found: dict[str, Leader] = {}
    block = ["div", "section", "article", "ul", "ol", "li", "p", "h1", "h2", "h3", "h4", "h5", "h6"]
    for el in soup.find_all(["p", "span", "div", "h3", "h4", "h5", "li", "small"]):
        own = " ".join(el.get_text(" ", strip=True).split())
        if not own or len(own) > 90 or el.find(block):
            continue
        m = re.match(r"^(.{3,60}?)(?:\s*,\s+|\s+[–—\-|:]\s+)(.{2,60})$", own)
        parts = [(m.group(1), m.group(2))] if m else []
        cls_alone = _classify(own)
        if cls_alone and not parts and len(own) <= 45:
            card = el.parent
            for _ in range(3):
                if not card:
                    break
                heading = card.find(["h1", "h2", "h3", "h4", "h5", "strong", "b"]) if card is not el else None
                nm = valid_name(heading.get_text(" ", strip=True)) if heading else None
                if nm:
                    parts.append((nm, own))
                    break
                card = card.parent
        for raw_name, raw_title in parts:
            name, cls = valid_name(raw_name), _classify(raw_title)
            if name and cls and name.lower() not in found:
                card = el.parent or el
                found[name.lower()] = Leader(name, cls[0], cls[1], page_url, _linkedin_in(card), _mailto_in(card), "page")
    return found


def extract_leaders(html: str, page_url: str) -> list[Leader]:
    """People with a leadership title on one page. Only what the page literally says."""
    soup = BeautifulSoup(html, "html.parser")
    found: dict[str, Leader] = {}

    for p in _jsonld_people(soup):
        raw_title = str(p.get("jobTitle", ""))
        if not raw_title and "founder" in str(p.get("_context_role", "")).lower():
            raw_title = "Founder"
        name, title = valid_name(str(p.get("name", ""))), raw_title
        cls = _classify(title)
        if name and cls:
            same = p.get("sameAs")
            same = [same] if isinstance(same, str) else (same or [])
            li = next((u for u in same if isinstance(u, str) and _LINKEDIN.match(u)), None)
            found.setdefault(name.lower(), Leader(name, cls[0], cls[1], page_url, li, None, "json-ld"))

    for k, v in _extract_from_alt(soup, page_url).items():
        found.setdefault(k, v)

    for k, v in _extract_from_cards(soup, page_url).items():
        found.setdefault(k, v)

    return sorted(found.values(), key=lambda p: (p.rank, p.name))


async def find_leaders(company: str, known_domain: str | None = None) -> SiteResult:
    """Verified domain -> public leadership pages -> leaders (best effort; empty is a normal outcome)."""
    async with _client() as client:
        domain = await resolve_site(client, company, known_domain)
        if not domain:
            return SiteResult(note="Couldn't verify the company's website.")
        base = f"https://{domain}"
        leaders: dict[str, Leader] = {}
        fetched = 0
        for path in PAGES:
            if fetched >= len(PAGES) or len(leaders) >= 3:
                break
            if not await robots_allows(client, base, path):
                continue
            got = await safe_get(client, base + path)
            fetched += 1
            if not got:
                continue
            final_host = (urlparse(got[0]).hostname or "").lower().removeprefix("www.")
            if final_host != domain:                     # a redirect off the verified site: ignore
                continue
            for lead in extract_leaders(got[1], got[0]):
                leaders.setdefault(lead.name.lower(), lead)
        out = sorted(leaders.values(), key=lambda p: (p.rank, p.name))
        return SiteResult(domain, out, None if out else "No leadership titles are published on the company's site.")
