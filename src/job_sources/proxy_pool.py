"""Proxy pool for fetching public company pages (careers, team/about).

Rationale: one IP hammering many sites gets 429/403 and bans. The pool gives each target host a
*sticky* proxy (same host -> same IP while it works), rests a proxy after a block (cooldown),
quarantines ones that keep failing (dead), and spaces hits to one host (politeness).
Proxies come from the Webshare API (`WEBSHARE_API_KEY`); with no key the pool is empty and
callers fetch directly. It is a routing layer only: it does not solve CAPTCHAs, and robots.txt is
the caller's job (see fetcher). Pure asyncio, no network at import, injectable clock for tests.
"""

from __future__ import annotations

import asyncio
import random
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from urllib.parse import quote, urlsplit

import httpx

WEBSHARE_LIST_URL = "https://proxy.webshare.io/api/v2/proxy/list/"


class Outcome(StrEnum):
    """How a request went. Taxonomy decides retry vs rotate vs give up."""

    OK = "ok"
    RATE_LIMITED = "rate_limited"  # 429/403/503-with-retry: rest this proxy, try another
    NOT_FOUND = "not_found"  # 404/410: the page is gone; proxy is fine, do not retry
    NETWORK = "network"  # timeout/connect/proxy auth: the proxy may be bad
    OTHER = "other"  # other 4xx/5xx: not the proxy's fault


def classify(status: int | None, *, error: bool = False) -> Outcome:
    if error or status is None:
        return Outcome.NETWORK
    if status < 400:
        return Outcome.OK
    if status in (403, 429):
        return Outcome.RATE_LIMITED
    if status in (404, 410):
        return Outcome.NOT_FOUND
    return Outcome.OTHER


class State(StrEnum):
    ACTIVE = "active"
    COOLING = "cooling"
    DEAD = "dead"


@dataclass
class Proxy:
    host: str
    port: int
    username: str
    password: str = field(repr=False)
    country: str = ""
    state: State = State.ACTIVE
    cool_until: float = 0.0
    failures: int = 0
    ok: int = 0
    blocked: int = 0

    @property
    def url(self) -> str:
        return f"http://{quote(self.username, safe='')}:{quote(self.password, safe='')}@{self.host}:{self.port}"

    @property
    def key(self) -> str:
        return f"{self.host}:{self.port}"


class NoProxyAvailableError(Exception):
    """Every proxy is cooling or dead. Caller should wait or fall back to a direct fetch."""


class ProxyPool:
    def __init__(
        self,
        proxies: list[Proxy],
        *,
        cooldown: float = 300.0,
        dead_after: int = 5,
        host_min_interval: float = 2.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._proxies = {p.key: p for p in proxies}
        self._cooldown = cooldown
        self._dead_after = dead_after
        self._interval = host_min_interval
        self._clock = clock
        self._sticky: dict[str, str] = {}  # target host -> proxy key
        self._next_hit: dict[str, float] = {}  # target host -> earliest next request time
        self._lock = asyncio.Lock()

    def __len__(self) -> int:
        return len(self._proxies)

    def _refresh(self) -> None:
        now = self._clock()
        for p in self._proxies.values():
            if p.state is State.COOLING and now >= p.cool_until:
                p.state = State.ACTIVE

    def _usable(self) -> list[Proxy]:
        self._refresh()
        return [p for p in self._proxies.values() if p.state is State.ACTIVE]

    async def acquire(self, url: str) -> Proxy:
        """Sticky proxy for the URL's host; waits out the per-host politeness gap."""
        host = urlsplit(url).hostname or url
        async with self._lock:
            usable = self._usable()
            if not usable:
                raise NoProxyAvailableError(host)
            chosen = self._proxies.get(self._sticky.get(host, ""))
            if chosen is None or chosen.state is not State.ACTIVE:
                # Least-used active proxy, random tie-break, so hosts spread across the pool.
                chosen = min(usable, key=lambda p: (p.ok + p.blocked, random.random()))  # noqa: S311
                self._sticky[host] = chosen.key
            now = self._clock()
            wait = max(0.0, self._next_hit.get(host, 0.0) - now)
            # Jitter so repeated hits are not metronomic.
            self._next_hit[host] = now + wait + self._interval * random.uniform(1.0, 1.5)  # noqa: S311
        if wait:
            await asyncio.sleep(wait)
        return chosen

    def report(self, proxy: Proxy, url: str, outcome: Outcome) -> None:
        """Feed the result back: rest, quarantine or reward the proxy."""
        host = urlsplit(url).hostname or url
        if outcome is Outcome.OK:
            proxy.ok += 1
            proxy.failures = 0
        elif outcome is Outcome.RATE_LIMITED:
            proxy.blocked += 1
            proxy.state, proxy.cool_until = State.COOLING, self._clock() + self._cooldown
            self._sticky.pop(host, None)  # next try for this host gets a different IP
        elif outcome is Outcome.NETWORK:
            proxy.failures += 1
            self._sticky.pop(host, None)
            if proxy.failures >= self._dead_after:
                proxy.state = State.DEAD
        # NOT_FOUND / OTHER say nothing about the proxy.

    def stats(self) -> dict[str, int]:
        self._refresh()
        out = {s.value: 0 for s in State}
        for p in self._proxies.values():
            out[p.state.value] += 1
        out["total"] = len(self._proxies)
        return out


async def load_webshare(api_key: str | None, *, client: httpx.AsyncClient | None = None, **pool_kwargs) -> ProxyPool:
    """Build a pool from the Webshare API. Empty/absent key or API failure -> empty pool (direct)."""
    if not api_key:
        return ProxyPool([], **pool_kwargs)
    own = client is None
    c = client or httpx.AsyncClient(timeout=20.0)
    proxies: list[Proxy] = []
    try:
        url: str | None = WEBSHARE_LIST_URL
        params: dict[str, str | int] | None = {"mode": "direct", "page_size": 100}
        while url:
            res = await c.get(url, params=params, headers={"Authorization": f"Token {api_key}"})
            res.raise_for_status()
            data = res.json()
            proxies.extend(
                Proxy(row["proxy_address"], int(row["port"]), row["username"], row["password"],
                      row.get("country_code", ""))
                for row in data.get("results", []) if row.get("valid", True)
            )
            url, params = data.get("next"), None  # `next` is an absolute URL carrying its own query
    except (httpx.HTTPError, KeyError, ValueError):
        return ProxyPool([], **pool_kwargs)
    finally:
        if own:
            await c.aclose()
    return ProxyPool(proxies, **pool_kwargs)


def rotating_pool(host: str, port: int, username: str | None, password: str | None, **pool_kwargs) -> ProxyPool:
    """One-entry pool for Webshare's rotating endpoint: the provider swaps the exit IP per request,
    so stickiness is moot, but cooldown/dead/host-spacing still protect the account and targets."""
    if not (username and password):
        return ProxyPool([], **pool_kwargs)
    return ProxyPool([Proxy(host, port, username, password, "rotating")], **pool_kwargs)
