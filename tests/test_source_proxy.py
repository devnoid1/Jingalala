import asyncio

import httpx

from src.job_sources.models import Tier
from src.job_sources.proxy_pool import Proxy, ProxyPool
from src.job_sources.sources import _http


class Budget:
    left = 10**9
    used = 0

    def add(self, n):
        self.used += n


def _route(monkeypatch, pool):
    budget = Budget()

    async def route():
        return (pool, budget) if len(pool) else None

    monkeypatch.setattr(_http, "_proxy_route", route)
    return budget


def _seen(monkeypatch, status=200):
    used = []

    def fake(**kw):
        used.append(kw.get("proxy"))
        return httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(status, json={"ok": 1})))

    monkeypatch.setattr(_http, "client", fake)
    return used


def test_public_source_uses_proxy_and_counts_bytes(monkeypatch):
    pool = ProxyPool([Proxy("10.0.0.1", 80, "u", "p")], host_min_interval=0)
    budget = _route(monkeypatch, pool)
    used = _seen(monkeypatch)
    tok = _http.USE_PROXY.set(True)
    try:
        assert asyncio.run(_http.get_json("https://a.com/x")) == {"ok": 1}
    finally:
        _http.USE_PROXY.reset(tok)
    assert used == ["http://u:p@10.0.0.1:80"] and budget.used > 0


def test_keyed_source_goes_direct(monkeypatch):
    pool = ProxyPool([Proxy("10.0.0.1", 80, "u", "p")], host_min_interval=0)
    _route(monkeypatch, pool)
    used = _seen(monkeypatch)
    assert asyncio.run(_http.get_json("https://a.com/x")) == {"ok": 1}
    assert used == [None]  # USE_PROXY defaults to False


def test_blocked_proxy_falls_back_direct(monkeypatch):
    pool = ProxyPool([Proxy("10.0.0.1", 80, "u", "p")], host_min_interval=0, cooldown=999)
    _route(monkeypatch, pool)
    calls = []
    real = httpx.AsyncClient

    def fake(**kw):
        proxied = kw.get("proxy") is not None
        calls.append(proxied)
        return real(transport=httpx.MockTransport(lambda r: httpx.Response(429 if proxied else 200, json={"ok": 1})))

    monkeypatch.setattr(_http, "client", fake)
    tok = _http.USE_PROXY.set(True)
    try:
        assert asyncio.run(_http.get_json("https://a.com/x")) == {"ok": 1}
    finally:
        _http.USE_PROXY.reset(tok)
    assert calls == [True, False]  # one proxied try (now cooling), then direct


def test_tier_flag_set_only_for_public_feeds():
    from src.job_sources.base import CallableSource

    seen = {}

    async def raw(q):
        seen["v"] = _http.USE_PROXY.get()
        return []

    for tier in (Tier.PUBLIC_FEED, Tier.OFFICIAL_API):
        asyncio.run(CallableSource("t", tier, raw).fetch(None))
        assert seen["v"] is (tier is Tier.PUBLIC_FEED)
    assert _http.USE_PROXY.get() is False


def test_real_client_accepts_the_proxy_kwarg():
    """The mocked tests above never build a real httpx client; the pinned httpx (0.28) dropped `proxies=`."""
    async def build():
        async with _http.client(proxy="http://u:p@10.0.0.1:80"):
            pass

    asyncio.run(build())
