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


# A customer quote on a company's own site ("Dax Dasilva, Founder and CEO, Lightspeed  Read the story", found on
# stripe.com/team) names someone who leads ANOTHER company. Such a card is skipped.
_ELSEWHERE = re.compile(r"(?:,|\bat\b|\bof\b|@|\s[–—-]\s)\s*([A-Z][\w&.'’ -]{1,40})\s*$")
# Board bios on a leadership page ("Ron Sugar / Former CEO and Chairman / Northrop Grumman"): not this company's leader.
_NOT_CURRENT = re.compile(r"\b(?:former|formerly|retired|ex-|emerit\w*|previously|past|board members?|independent director|"
                          r"non-executive|advis[eo]rs?|investors?|board of directors)\b", re.I)
_STORY = re.compile(r"read (?:the|their|full|more|our) (?:customer )?stor|customer stor|case stud|testimonial|success stor", re.I)
_LONG_QUOTE = re.compile(r"[“\"«][^”\"»]{60,}[”\"»]")
_UNIT_WORDS = frozenset({"engineering", "platform", "product", "products", "infrastructure", "data", "growth", "operations",
                         "technology", "tech", "research", "design", "security", "ai", "ml", "americas", "emea", "apac",
                         "europe", "india", "us", "uk", "global", "north america", "core", "backend", "frontend", "mobile",
                         "cloud", "devops", "sre", "people", "finance", "sales", "marketing", "board", "chairman"})


def _names_other_company(title: str, company: str | None) -> bool:
    """'Engineering Manager, Substack' on Stripe's site: the title belongs to someone at another company."""
    m = _ELSEWHERE.search(title or "")
    if not m or not company:
        return False
    org = m.group(1).strip()
    if org.lower() in _UNIT_WORDS or any(w in _UNIT_WORDS for w in org.lower().split()) or _classify(org):
        return False
    a, b = _squash(org), _squash(company)
    return bool(a) and a not in b and b not in a


def _is_story(card) -> bool:
    """The card sits in a customer story or quote. A whole page is never "the card" (any page may link a story)."""
    if card is None or getattr(card, "name", "") in ("body", "html", "[document]", "main"):
        return False
    text = " ".join((card.get_text(" ", strip=True) if card is not None else "").split())[:800]
    return bool(_STORY.search(text) or _LONG_QUOTE.search(text))


def _card_name(el, title: str, company: str | None) -> str | None:
    """The name heading in the card around a title element, or None. A card whose other text (links aside) is another
    company's name ("Andrea Jung / President and CEO / Grameen America") gives None."""
    card = el.parent
    for _ in range(3):
        if not card:
            return None
        heading = card.find(["h1", "h2", "h3", "h4", "h5", "strong", "b"])
        nm = valid_name(heading.get_text(" ", strip=True)) if heading else None
        if nm:
            plain = [t for t in card.find_all(string=True) if not t.find_parent(["a", "button", "script", "style"])]
            rest = " ".join(" ".join(plain).split()).replace(nm, " ", 1).replace(title, " ", 1).strip()
            if company and rest and len(rest.split()) <= 6 and _names_other_company(", " + rest, company):
                return None
            return nm
        card = card.parent
    return None


# A comma or a spaced dash separates the name and title without splitting hyphenated words.
_NAME_AND_TITLE = re.compile(r"^(.{3,60}?)(?:\s*,\s+|\s+[–—\-|:]\s+)(.{2,60})$")


def _page_leader(raw_name: str, title: str, card, page_url: str, company: str | None) -> Leader | None:
    name, cls = valid_name(raw_name), _classify(title)
    if not name or not cls or _NOT_CURRENT.search(title):
        return None
    if _names_other_company(title, company) or (company and _is_story(card)):
        return None
    if name.isupper():
        name = valid_name(name.title()) or name
    return Leader(name, cls[0], cls[1], page_url, _linkedin_in(card), _mailto_in(card), "page")


def _extract_from_alt(soup: BeautifulSoup, page_url: str, company: str | None) -> dict[str, Leader]:
    found: dict[str, Leader] = {}
    for el in soup.find_all(["img", "div", "a"], alt=True) + soup.find_all(attrs={"aria-label": True}):
        text = el.get("alt") or el.get("aria-label") or ""
        text = " ".join(text.strip().split())
        if not text or len(text) > 90:
            continue
        m = _NAME_AND_TITLE.match(text)
        if m:
            lead = _page_leader(m.group(1), m.group(2), el.parent or el, page_url, company)
            if lead:
                found.setdefault(lead.name.lower(), lead)
    return found


def _extract_from_cards(soup: BeautifulSoup, page_url: str, company: str | None) -> dict[str, Leader]:
    found: dict[str, Leader] = {}
    block = ["div", "section", "article", "ul", "ol", "li", "p", "h1", "h2", "h3", "h4", "h5", "h6"]
    for el in soup.find_all(["p", "span", "div", "h3", "h4", "h5", "li", "small"]):
        own = " ".join(el.get_text(" ", strip=True).split())
        if not own or len(own) > 90 or el.find(block):
            continue
        lines = [ln.strip() for ln in el.get_text("\n", strip=True).split("\n") if ln.strip()]
        if company and len(lines) >= 2 and _classify(lines[0]) and _names_other_company(", " + " ".join(lines[1:]), company):
            continue                                        # "President and CEO<br>Grameen America" on apple.com/leadership
        m = _NAME_AND_TITLE.match(own)
        parts = [(m.group(1), m.group(2))] if m else []
        # title in its own element: name comes from the card's heading
        if not parts and len(own) <= 45 and _classify(own):
            nm = _card_name(el, own, company)
            if nm:
                parts.append((nm, own))
        for raw_name, raw_title in parts:
            lead = _page_leader(raw_name, raw_title, el.parent or el, page_url, company)
            if lead:
                found.setdefault(lead.name.lower(), lead)
    return found


def extract_leaders(html: str, page_url: str, company: str | None = None) -> list[Leader]:
    """Find leaders named on the page, filtering customer stories and other employers when the company is known."""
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

    for k, v in _extract_from_alt(soup, page_url, company).items():
        found.setdefault(k, v)

    for k, v in _extract_from_cards(soup, page_url, company).items():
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
            for lead in extract_leaders(got[1], got[0], company):
                leaders.setdefault(lead.name.lower(), lead)
        out = sorted(leaders.values(), key=lambda p: (p.rank, p.name))
        return SiteResult(domain, out, None if out else "No leadership titles are published on the company's site.")
