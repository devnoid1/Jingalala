"""Report 10- and 15-day catalog intake from a read-only PostgreSQL connection.

Pass the authorized DATABASE_URL through the environment. Output contains aggregate
counts by title classification. fetched_at is a proxy for intake on legacy rows.
"""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import create_engine, text

from src.jobify.jobs.sectors import occupation_kind

WINDOWS = (10, 15)
KINDS = ("tech", "non_tech", "unclassified")
TIME_ZONE = ZoneInfo("Asia/Kolkata")


def summarize(rows, end: datetime) -> dict:
    windows = {days: {"count": dict.fromkeys(KINDS, 0), "still_active": dict.fromkeys(KINDS, 0)} for days in WINDOWS}
    for title, active, in_10_days, count in rows:
        kind = occupation_kind(title or "")
        for days in WINDOWS if in_10_days else (15,):
            windows[days]["count"][kind] += count
            if active:
                windows[days]["still_active"][kind] += count
    end = end.replace(tzinfo=UTC).astimezone(TIME_ZONE)
    return {
        "timestamp": "fetched_at (intake proxy)",
        "end_ist": end.isoformat(timespec="seconds"),
        "windows": [{"days": days, "start_ist": (end - timedelta(days=days)).isoformat(timespec="seconds"),
                     "total": sum(windows[days]["count"].values()), **windows[days]} for days in WINDOWS],
    }


def run() -> dict:
    database_url = os.environ.get("DATABASE_URL", "")
    if database_url.startswith("postgres://"):
        database_url = database_url.replace("postgres://", "postgresql://", 1)
    if not database_url.startswith(("postgresql://", "postgresql+psycopg2://")):
        raise SystemExit("Set DATABASE_URL to the authorized PostgreSQL connection in the environment.")
    engine = create_engine(database_url, connect_args={"connect_timeout": 10})
    try:
        with engine.connect() as conn, conn.begin() as tx:
            conn.exec_driver_sql("SET TRANSACTION READ ONLY")
            conn.exec_driver_sql("SET LOCAL statement_timeout = '30s'")
            end = conn.exec_driver_sql("SELECT timezone('UTC', transaction_timestamp())").scalar_one()
            rows = conn.execute(text("""
                SELECT title, expired_at IS NULL, fetched_at >= :since_10, count(*)
                FROM jobs
                WHERE fetched_at >= :since_15 AND fetched_at < :end
                GROUP BY 1, 2, 3
            """), {"since_10": end - timedelta(days=10), "since_15": end - timedelta(days=15), "end": end})
            result = summarize(rows, end)
            tx.rollback()
            return result
    finally:
        engine.dispose()


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
