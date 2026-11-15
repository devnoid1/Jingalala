"""Budget-aware page fetcher for company careers/team pages, routed through the proxy pool.

Why a budget: Webshare's free plan is ~1 GB/month. Every proxied byte is counted in a monthly
ledger (`data/proxy_usage.json`) and fetching stops at `PROXY_MONTHLY_BYTES`, so a run can never
overspend; the caller sizes a run from `Budget.pages_left()`. Pages are read with a byte cap.
robots.txt is fetched *directly* (small, and not worth proxy bytes) and honoured per host.
Failures are classified (see `proxy_pool.classify`) so 429/403 rotate the IP, 404 gives up, and
network errors retry with exponential backoff + jitter. No CAPTCHA solving, no stealth tricks.
"""

from __future__ import annotations

import asyncio
import json
import random
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib import robotparser
from urllib.parse import urlsplit

import httpx

from .proxy_pool import NoProxyAvailableError, Outcome, ProxyPool, classify
from .sources._http import USER_AGENT, ssl_context

AVG_PAGE_BYTES = 60_000  # planning estimate for compressed careers pages; measure and adjust


class Budget:
    """Monthly byte ledger persisted as JSON {"month": "2026-11", "bytes": n}."""

    def __init__(self, limit: int, path: Path = Path("data/proxy_usage.json")) -> None:
        self.limit, self.path = limit, path
        self._month, self._used = self._load()

    @staticmethod
    def _now_month() -> str:
        return datetime.now(UTC).strftime("%Y-%m")

    def _load(self) -> tuple[str, int]:
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
            if d.get("month") == self._now_month():
                return d["month"], int(d["bytes"])
        except (OSError, ValueError, KeyError):
            pass
        return self._now_month(), 0

    def _roll(self) -> None:
        if self._month != self._now_month():
            self._month, self._used = self._now_month(), 0

    @property
    def used(self) -> int:
        self._roll()
        return self._used

    @property
    def left(self) -> int:
        return max(0, self.limit - self.used)

    def pages_left(self, avg: int = AVG_PAGE_BYTES) -> int:
        return self.left // avg

    def add(self, n: int) -> None:
        self._roll()
        self._used += n
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"month": self._month, "bytes": self._used}), encoding="utf-8")
        tmp.replace(self.path)  # atomic


@dataclass
class Page:
    url: str
    status: int | None
    text: str
    outcome: Outcome
    bytes: int = 0
    reason: str = ""  # robots | budget | no_proxy | "" when a request was made


class Fetcher:
    def __init__(self, pool: ProxyPool, budget: Budget, *, max_bytes: int = 200_000, attempts: int = 3,
                 transport: httpx.AsyncBaseTransport | None = None, backoff: float = 1.0) -> None:
        self.pool, self.budget, self.max_bytes = pool, budget, max_bytes
        self.attempts, self._transport, self._backoff = attempts, transport, backoff
        self._robots: dict[str, robotparser.RobotFileParser | None] = {}

    async def allowed(self, url: str) -> bool:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            rp: robotparser.RobotFileParser | None = robotparser.RobotFileParser()
            try:
                async with httpx.AsyncClient(timeout=10.0, transport=self._transport, verify=ssl_context(),
                                             headers={"User-Agent": USER_AGENT}) as c:
                    res = await c.get(f"{origin}/robots.txt", follow_redirects=True)
                if res.status_code == 200:
                    rp.parse(res.text.splitlines())
                elif res.status_code in (401, 403):
                    rp.disallow_all = True
                else:
                    rp.allow_all = True  # no robots.txt (404 etc.) = no restrictions
            except httpx.HTTPError:
                rp = None  # unreachable: let the page fetch decide
            self._robots[origin] = rp
        rp = self._robots[origin]
        return True if rp is None else rp.can_fetch(USER_AGENT, url)

    async def get(self, url: str) -> Page:
        if not await self.allowed(url):
            return Page(url, None, "", Outcome.OTHER, reason="robots")
        last = Page(url, None, "", Outcome.NETWORK)
        for attempt in range(self.attempts):
            if self.budget.left < self.max_bytes:
                return Page(url, None, "", Outcome.OTHER, reason="budget")
            try:
                proxy = await self.pool.acquire(url)
            except NoProxyAvailableError:
                return Page(url, None, "", Outcome.OTHER, reason="no_proxy")
            status, text, n = None, "", 0
            try:
                async with httpx.AsyncClient(proxies=None if self._transport else proxy.url, timeout=25.0, follow_redirects=True,
                                             transport=self._transport, verify=ssl_context(),
                                             headers={"User-Agent": USER_AGENT}) as c, c.stream("GET", url) as res:
                    status, buf = res.status_code, bytearray()
                    async for chunk in res.aiter_bytes():
                        buf += chunk
                        if len(buf) >= self.max_bytes:
                            break
                    n = res.num_bytes_downloaded
                    text = bytes(buf).decode(res.encoding or "utf-8", errors="replace")
                outcome = classify(status)
            except httpx.HTTPError:
                outcome = classify(None, error=True)
            self.budget.add(n or 1_000)  # failed connects still cost a little
            self.pool.report(proxy, url, outcome)
            last = Page(url, status, text if outcome is Outcome.OK else "", outcome, n)
            if outcome in (Outcome.OK, Outcome.NOT_FOUND, Outcome.OTHER):
                return last
            await asyncio.sleep(self._backoff * 2**attempt * random.uniform(0.5, 1.5))  # noqa: S311
        return last
