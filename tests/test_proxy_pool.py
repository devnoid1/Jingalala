import asyncio

import httpx
import pytest

from src.job_sources.proxy_pool import (
    NoProxyAvailableError,
    Outcome,
    Proxy,
    ProxyPool,
    State,
    classify,
    load_webshare,
)


def make(n=3, **kw):
    t = {"now": 0.0}
    pool = ProxyPool([Proxy(f"10.0.0.{i}", 80, "u", "p@ss") for i in range(n)],
                     host_min_interval=0, clock=lambda: t["now"], **kw)
    return pool, t


def run(coro):
    return asyncio.run(coro)


def test_classify():
    assert classify(200) is Outcome.OK
    assert classify(429) is Outcome.RATE_LIMITED and classify(403) is Outcome.RATE_LIMITED
    assert classify(404) is Outcome.NOT_FOUND
    assert classify(500) is Outcome.OTHER
    assert classify(None) is Outcome.NETWORK


def test_sticky_per_host_and_spread():
    pool, _ = make()

    async def go():
        a = await pool.acquire("https://a.com/x")
        assert (await pool.acquire("https://a.com/y")) is a
        pool.report(a, "https://a.com/x", Outcome.OK)
        return a

    run(go())


def test_block_cools_then_recovers_and_rotates():
    pool, t = make(2, cooldown=100)

    async def go():
        a = await pool.acquire("https://a.com")
        pool.report(a, "https://a.com", Outcome.RATE_LIMITED)
        b = await pool.acquire("https://a.com")
        assert b is not a and a.state is State.COOLING
        t["now"] = 101
        assert pool.stats()["active"] == 2

    run(go())


def test_dead_after_failures_and_exhaustion():
    pool, _ = make(1, dead_after=2)

    async def go():
        p = await pool.acquire("https://a.com")
        pool.report(p, "https://a.com", Outcome.NETWORK)
        pool.report(p, "https://a.com", Outcome.NETWORK)
        assert p.state is State.DEAD
        with pytest.raises(NoProxyAvailableError):
            await pool.acquire("https://a.com")

    run(go())


def test_not_found_does_not_penalise_proxy():
    pool, _ = make(1)

    async def go():
        p = await pool.acquire("https://a.com")
        pool.report(p, "https://a.com/gone", Outcome.NOT_FOUND)
        assert p.state is State.ACTIVE and p.failures == 0

    run(go())


def test_proxy_url_quotes_credentials_and_hides_password_in_repr():
    p = Proxy("h", 1, "us er", "p@ss")
    assert "p%40ss" in p.url and "us%20er" in p.url
    assert "p@ss" not in repr(p)


def test_load_webshare_paginates_and_degrades():
    def handler(req: httpx.Request) -> httpx.Response:
        assert req.headers["authorization"] == "Token k"
        if "page=2" in str(req.url):
            return httpx.Response(200, json={"results": [{"proxy_address": "2.2.2.2", "port": 80,
                                                          "username": "u", "password": "p"}], "next": None})
        return httpx.Response(200, json={"results": [{"proxy_address": "1.1.1.1", "port": 80, "username": "u",
                                                      "password": "p", "country_code": "US"},
                                                     {"proxy_address": "9.9.9.9", "port": 80, "username": "u",
                                                      "password": "p", "valid": False}],
                                         "next": "https://proxy.webshare.io/api/v2/proxy/list/?page=2"})

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            pool = await load_webshare("k", client=c)
        assert len(pool) == 2
        assert len(await load_webshare(None)) == 0
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(401))) as c:
            assert len(await load_webshare("bad", client=c)) == 0

    run(go())


def test_rotating_pool():
    from src.job_sources.proxy_pool import rotating_pool

    assert len(rotating_pool("p.webshare.io", 80, None, None)) == 0
    assert len(rotating_pool("p.webshare.io", 80, "u-rotate", "pw")) == 1
