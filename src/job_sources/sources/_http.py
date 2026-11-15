"""Shared HTTP + parsing helpers for sources (one user agent, retries, HTML -> text)."""

from __future__ import annotations

import asyncio
import re
import ssl
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from contextvars import ContextVar
from functools import cache
from typing import Any

import httpx
from bs4 import BeautifulSoup
from tenacity import AsyncRetrying, retry_if_exception, stop_after_attempt, wait_exponential

# Identify honestly; no personal contact details (CLAUDE.md section 1).
USER_AGENT = "JobifyBot/1.0 (+https://github.com/devnoid1/Jobify)"
TIMEOUT = 25.0

# Tests swap this for httpx.MockTransport; production leaves it None.
TRANSPORT: httpx.AsyncBaseTransport | None = None


@cache
def ssl_context() -> ssl.SSLContext:
    """One shared TLS context. Building one loads the CA bundle (~0.3 s of blocking CPU);
    per-client contexts were 75% of a full fetch's wall time across ~230 clients."""
    import certifi

    return ssl.create_default_context(cafile=certifi.where())


def client(**kwargs: Any) -> httpx.AsyncClient:
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json, application/rss+xml, application/xml;q=0.9, */*;q=0.8",
               **kwargs.pop("headers", {})}
    return httpx.AsyncClient(timeout=kwargs.pop("timeout", TIMEOUT), follow_redirects=True, headers=headers,
                             transport=TRANSPORT, verify=ssl_context(), **kwargs)


# Set per source by CallableSource.fetch: only keyless public feeds/ATS boards go through the proxy
# pool. Keyed official APIs never do (no need, and it would put their keys on a third-party hop).
USE_PROXY: ContextVar[bool] = ContextVar("job_source_use_proxy", default=False)

_route: tuple[asyncio.AbstractEventLoop, Any, Any] | None = None  # (loop, pool, budget)


async def _proxy_route() -> tuple[Any, Any] | None:
    """(pool, budget) for the running loop, or None when proxying is off or nothing is configured.
    The pool holds an asyncio.Lock, so it is rebuilt per event loop (the catalog runs one loop per query)."""
    global _route  # noqa: PLW0603 - one cached route per event loop
    from src.config import settings

    if not settings.job_sources_use_proxy or TRANSPORT is not None:
        return None
    loop = asyncio.get_running_loop()
    if _route is None or _route[0] is not loop:
        from src.job_sources.fetcher import Budget
        from src.job_sources.proxy_pool import load_webshare, rotating_pool

        kw = {"cooldown": settings.proxy_cooldown_seconds, "dead_after": settings.proxy_dead_after_failures,
              "host_min_interval": settings.job_sources_proxy_host_interval}
        if settings.webshare_rotate_username and settings.webshare_rotate_password:
            pool = rotating_pool(settings.webshare_rotate_host, settings.webshare_rotate_port,
                                 settings.webshare_rotate_username, settings.webshare_rotate_password, **kw)
        else:
            pool = await load_webshare(settings.webshare_api_key, **kw)
        _route = (loop, pool, Budget(settings.proxy_monthly_bytes))
    _, pool, budget = _route
    return (pool, budget) if len(pool) else None


async def _via_proxy(method: str, url: str, headers: dict[str, str], kwargs: dict[str, Any]) -> httpx.Response | None:
    """One call through the pool. None = could not (no proxy, budget spent, blocked, 5xx): caller goes direct."""
    from src.config import settings
    from src.job_sources.proxy_pool import NoProxyAvailableError, Outcome, classify

    route = await _proxy_route()
    if route is None:
        return None
    pool, budget = route
    for _ in range(2):  # a second try gets a different IP after a block
        if budget.left < settings.proxy_max_page_bytes:
            return None
        try:
            proxy = await pool.acquire(url)
        except NoProxyAvailableError:
            return None
        try:
            async with client(headers=headers, proxies=proxy.url) as c:
                res = await c.request(method, url, **kwargs)
        except httpx.TransportError:
            pool.report(proxy, url, Outcome.NETWORK)
            budget.add(1_000)
            continue
        budget.add(res.num_bytes_downloaded or len(res.content))
        outcome = classify(res.status_code)
        pool.report(proxy, url, outcome)
        if outcome is Outcome.RATE_LIMITED:
            continue
        if res.status_code >= 500:
            return None
        res.raise_for_status()
        return res
    return None


@asynccontextmanager
async def proxied_client(host: str, **kwargs: Any) -> AsyncIterator[httpx.AsyncClient]:
    """`client()` for callers that make their own requests (ats_scraper): bound to one pooled proxy
    when this source may use it, direct otherwise. Bytes and 429/403 results are fed back to the pool."""
    from src.config import settings
    from src.job_sources.proxy_pool import NoProxyAvailableError, classify

    route = await _proxy_route() if USE_PROXY.get() else None
    proxy = None
    if route is not None and route[1].left >= settings.proxy_max_page_bytes:
        try:
            proxy = await route[0].acquire(f"https://{host}/")
        except NoProxyAvailableError:
            proxy = None
    if proxy is None:
        async with client(**kwargs) as c:
            yield c
        return
    pool, budget = route  # type: ignore[misc]  # route is not None when a proxy was acquired

    async def account(res: httpx.Response) -> None:
        await res.aread()
        budget.add(res.num_bytes_downloaded or len(res.content))
        pool.report(proxy, str(res.url), classify(res.status_code))

    async with client(proxies=proxy.url, event_hooks={"response": [account]}, **kwargs) as c:
        yield c


def _transient(exc: BaseException) -> bool:
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code == 429 or exc.response.status_code >= 500
    return isinstance(exc, httpx.TransportError)


async def request(method: str, url: str, **kwargs: Any) -> httpx.Response:
    """One HTTP call with up to 3 attempts on 429/5xx/network errors (exponential backoff)."""
    headers = kwargs.pop("headers", {})
    if USE_PROXY.get() and (proxied := await _via_proxy(method, url, headers, kwargs)) is not None:
        return proxied
    async with client(headers=headers) as c:
        async for attempt in AsyncRetrying(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=8),
                                           retry=retry_if_exception(_transient), reraise=True):
            with attempt:
                res = await c.request(method, url, **kwargs)
                res.raise_for_status()
    return res


async def get_json(url: str, **kwargs: Any) -> Any:
    return (await request("GET", url, **kwargs)).json()


async def get_text(url: str, **kwargs: Any) -> str:
    return (await request("GET", url, **kwargs)).text


_BLANKS = re.compile(r"\n\s*\n+")


def html_to_text(html: str | None) -> str:
    """Readable plain text; list items become "- " bullets (Jobify parses those as responsibilities)."""
    if not html:
        return ""
    if "<" not in html:
        return html.strip()
    soup = BeautifulSoup(html, "lxml")
    for li in soup.find_all("li"):
        li.insert_before("\n- ")
    for br in soup.find_all("br"):
        br.insert_after("\n")
    # Break on both sides of block elements: "Remote<p>Python" must split before "Python".
    # (Breaking only after a block relied on old libxml2 wrapping the text before an unclosed
    # <p> in its own implied paragraph; newer libxml2, as in lxml 6 Linux wheels, does not.)
    for block in soup.find_all(["p", "div", "h1", "h2", "h3", "h4", "ul", "ol"]):
        block.insert_before("\n")
        block.insert_after("\n")
    return _BLANKS.sub("\n\n", soup.get_text()).strip()


GENERIC_WORDS = frozenset({
    "developer", "developers", "engineer", "engineers", "engineering", "dev", "programmer", "senior", "junior",
    "lead", "staff", "principal", "sr", "jr", "remote", "job", "jobs", "role", "roles", "position", "hiring",
})


def matches(query: str, *texts: str | None) -> bool:
    """Client-side filter for feeds without server-side search.

    Specific words ("python", "react") must all appear; generic role words ("developer",
    "senior") are optional when a specific word is present, so "python developer" also
    finds "Python Engineer". A query of only generic words needs any one of them.
    """
    words = {w for w in re.findall(r"[a-z0-9+#.]+", query.lower()) if len(w) > 1}
    if not words:
        return True
    hay = " ".join(t for t in texts if t).lower()
    specific = words - GENERIC_WORDS
    if specific:
        return all(w in hay for w in specific)
    return any(w in hay for w in words)
