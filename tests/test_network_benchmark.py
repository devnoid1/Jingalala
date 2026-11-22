"""NET-11: time a maximum-size contact import end to end through the real API. Opt-in: RUN_NETWORK_BENCH=1.

Synthetic data only. Prints one line per phase so a staging or local run can be pasted into the status doc. Use
NETWORK_TEST_POSTGRES_URL (see test_network_directory.py) to run it on PostgreSQL instead of the in-memory SQLite.
"""

import os
import time

import pytest

from src.core.models import User
from src.jobify.network import import_sessions
from tests.test_network_directory import PREFIX, app, client, db  # noqa: F401  (shared fixtures)

pytestmark = pytest.mark.skipif(os.getenv("RUN_NETWORK_BENCH") != "1", reason="opt-in benchmark: set RUN_NETWORK_BENCH=1")
ROWS = int(os.getenv("NETWORK_BENCH_ROWS", "30000"))


def synthetic(start: int, count: int):
    return [{"name": f"Person{n:06d} Example", "company": f"Company {n % 3000:04d} Ltd", "title": "Engineer",
             "linkedin": f"https://www.linkedin.com/in/example-{n:06d}"} for n in range(start, start + count)]


@pytest.mark.asyncio
async def test_a_full_size_import_and_the_actions_around_it(app, db, supabase_auth, capsys):  # noqa: F811
    db.add(User(id=830001, email="bench@example.test", auth_user_id="bench"))
    db.commit()
    headers = supabase_auth.headers("bench", "bench@example.test", ttl=3600)   # a slow database must not outlive the token
    marks: list[tuple[str, float]] = []
    engine = "PostgreSQL" if os.getenv("NETWORK_TEST_POSTGRES_URL") else "SQLite (in memory)"
    with capsys.disabled():
        print(f"\nNET-11 benchmark: {ROWS:,} contacts on {engine}", flush=True)

    def mark(label, since):
        marks.append((label, time.perf_counter() - since))
        with capsys.disabled():                                  # printed as it happens, so a failure still shows timings
            print(f"  {marks[-1][1]:8.2f}s  {label}", flush=True)

    async with client(app) as api:
        manifest = {"provider": "csv", "file_sha256": "e" * 64, "delimiter": ",", "row_count": ROWS,
                    "mapping": {"name": 0, "company": 1, "title": 2, "linkedin": 3}}
        t = time.perf_counter()
        sid = (await api.post(f"{PREFIX}/imports", headers=headers, json=manifest)).json()["id"]
        mark("start session", t)
        t = time.perf_counter()
        slowest = 0.0
        for index, offset in enumerate(range(0, ROWS, import_sessions.ROWS_PER_BATCH)):
            one = time.perf_counter()
            body = {"rows": synthetic(offset, min(import_sessions.ROWS_PER_BATCH, ROWS - offset))}
            response = await api.put(f"{PREFIX}/imports/{sid}/batches/{index}", headers=headers, json=body)
            assert response.status_code == 200, response.text[:200]
            slowest = max(slowest, time.perf_counter() - one)
        mark(f"upload {-(-ROWS // import_sessions.ROWS_PER_BATCH)} batches (slowest {slowest:.2f}s)", t)
        t = time.perf_counter()
        preview = (await api.post(f"{PREFIX}/imports/{sid}/preview", headers=headers)).json()
        mark("preview", t)
        t = time.perf_counter()
        committed = await api.post(f"{PREFIX}/imports/{sid}/commit", headers=headers, json={"previewVersion": preview["previewVersion"]})
        assert committed.status_code == 200, committed.text[:200]
        mark("commit", t)
        result = committed.json()
        assert result["created"] == ROWS and result["invalid"] == 0
        if os.getenv("NETWORK_TEST_POSTGRES_URL"):
            # Fresh tables have no planner statistics; production tables do (autovacuum). Measure the realistic case.
            t = time.perf_counter()
            from sqlalchemy import text
            db.execute(text("ANALYZE network_people, network_evidence, network_identities, network_sources"))
            mark("refresh planner statistics (PostgreSQL ANALYZE)", t)

        t = time.perf_counter()
        assert (await api.get(f"{PREFIX}/contacts?pageSize=20", headers=headers)).json()["total"] == ROWS
        mark("list first page", t)
        t = time.perf_counter()
        hit = await api.post(f"{PREFIX}/contacts/search?pageSize=20", headers=headers, json={"search": f"person{ROWS - 1:06d}"})
        assert hit.json()["total"] == 1
        mark("search one name", t)
        t = time.perf_counter()
        by_company = await api.post(f"{PREFIX}/contacts/search?pageSize=20", headers=headers, json={"company": "company 0042 ltd"})
        assert by_company.json()["total"] == sum(1 for n in range(ROWS) if n % 3000 == 42)
        mark("filter by employer", t)
        t = time.perf_counter()
        sources = await api.get(f"{PREFIX}/sources", headers=headers)
        assert sources.json()["items"][0]["contacts"] == ROWS
        mark("source list with contact counts", t)

        again = {**manifest, "file_sha256": "f" * 64, "generation": (await api.get(f"{PREFIX}/imports", headers=headers)).json()["generation"]}
        sid2 = (await api.post(f"{PREFIX}/imports", headers=headers, json=again)).json()["id"]
        for index, offset in enumerate(range(0, ROWS, import_sessions.ROWS_PER_BATCH)):
            await api.put(f"{PREFIX}/imports/{sid2}/batches/{index}", headers=headers,
                          json={"rows": synthetic(offset, min(import_sessions.ROWS_PER_BATCH, ROWS - offset))})
        t = time.perf_counter()
        preview2 = (await api.post(f"{PREFIX}/imports/{sid2}/preview", headers=headers)).json()
        mark("preview of the same file again", t)
        t = time.perf_counter()
        second = (await api.post(f"{PREFIX}/imports/{sid2}/commit", headers=headers, json={"previewVersion": preview2["previewVersion"]})).json()
        mark("commit of the same file again", t)
        assert second["created"] == 0 and second["matched"] == ROWS

        t = time.perf_counter()
        assert (await api.delete(f"{PREFIX}/sources/{second['sourceId']}", headers=headers)).status_code == 204
        mark("delete the second import (every contact stays)", t)
        t = time.perf_counter()
        assert (await api.delete(PREFIX, headers=headers)).status_code == 204
        mark("delete everything", t)
        assert (await api.get(f"{PREFIX}/contacts", headers=headers)).json()["total"] == 0
