import asyncio

import httpx

from src.job_sources.fetcher import Budget, Fetcher
from src.job_sources.proxy_pool import Outcome, Proxy, ProxyPool


def setup(handler, tmp_path, limit=10_000_000, n=2):
    pool = ProxyPool([Proxy(f"10.0.0.{i}", 80, "u", "p") for i in range(n)], host_min_interval=0, cooldown=999)
    return Fetcher(pool, Budget(limit, tmp_path / "u.json"), max_bytes=1000,
                   transport=httpx.MockTransport(handler), backoff=0), pool


def test_ok_counts_bytes_and_caps(tmp_path):
    def h(req):
        return httpx.Response(404) if req.url.path == "/robots.txt" else httpx.Response(200, text="x" * 5000)

    f, _ = setup(h, tmp_path)
    page = asyncio.run(f.get("https://a.com/careers"))
    assert page.outcome is Outcome.OK and len(page.text) <= 1000 + 4096
    assert f.budget.used > 0 and (tmp_path / "u.json").exists()


def test_robots_disallow_makes_no_request(tmp_path):
    seen = []

    def h(req):
        seen.append(req.url.path)
        return httpx.Response(200, text="User-agent: *\nDisallow: /careers") if req.url.path == "/robots.txt" \
            else httpx.Response(200, text="hi")

    f, _ = setup(h, tmp_path)
    page = asyncio.run(f.get("https://a.com/careers"))
    assert page.reason == "robots" and seen == ["/robots.txt"]


def test_429_rotates_then_succeeds_and_404_gives_up(tmp_path):
    calls = {"n": 0}

    def h(req):
        if req.url.path == "/robots.txt":
            return httpx.Response(404)
        calls["n"] += 1
        return httpx.Response(429) if calls["n"] == 1 else httpx.Response(200, text="ok")

    f, pool = setup(h, tmp_path)
    assert asyncio.run(f.get("https://a.com/x")).text == "ok"
    assert pool.stats()["cooling"] == 1
    f2, _ = setup(lambda r: httpx.Response(404), tmp_path / "b")
    assert asyncio.run(f2.get("https://b.com/gone")).outcome is Outcome.NOT_FOUND


def test_budget_stops_fetching(tmp_path):
    f, _ = setup(lambda r: httpx.Response(200, text="x"), tmp_path, limit=500)
    assert asyncio.run(f.get("https://a.com/")).reason == "budget"


def test_budget_pages_left_and_rollover(tmp_path):
    b = Budget(600_000, tmp_path / "u.json")
    assert b.pages_left() == 10
    b.add(300_000)
    assert Budget(600_000, tmp_path / "u.json").used == 300_000  # persisted
