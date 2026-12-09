"""SQLite persistence shared by budget admission and usage reporting."""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path

from core.errors import SpendLimitExceeded, UsageStoreError
from core.usage import TokenUsage

_DAILY_TOTALS = """
    SELECT COALESCE(SUM(cost_nanodollars), 0), COALESCE(SUM(tokens), 0),
           COUNT(*), COUNT(*) FILTER (WHERE settled = 1 AND cost_nanodollars IS NULL),
           COUNT(*) FILTER (WHERE settled = 0)
    FROM usage_attempts WHERE day = ?
"""


def settle_attempt(
    path: Path, row_id: int, tokens: TokenUsage, cost_nanodollars: int | None
) -> None:
    """Persist usage and price together so an attempt is counted once."""
    with database(path) as db:
        db.execute(
            """
            UPDATE usage_attempts
            SET usage = ?, tokens = ?, cost_nanodollars = ?, settled = 1
            WHERE id = ?
            """,
            (
                json.dumps(tokens) if tokens else None,
                sum(tokens.values()),
                cost_nanodollars,
                row_id,
            ),
        )


@contextmanager
def database(path: Path) -> Iterator[sqlite3.Connection]:
    """Use short, durable transactions without holding a connection during inference."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS usage_attempts (
                    id INTEGER PRIMARY KEY,
                    day TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    price_version TEXT NOT NULL,
                    usage TEXT,
                    tokens INTEGER NOT NULL DEFAULT 0,
                    cost_nanodollars INTEGER,
                    settled INTEGER NOT NULL DEFAULT 0
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS usage_day ON usage_attempts (day)")
            yield db
    except (OSError, sqlite3.Error) as exc:
        raise UsageStoreError("Usage storage is unavailable.") from exc


def daily_totals(db: sqlite3.Connection, day: str) -> tuple[int, int, int, int, int]:
    """Keep reporting and admission on the same persisted spend calculation."""
    return db.execute(_DAILY_TOTALS, (day,)).fetchone()


def begin_attempt(
    path: Path,
    started: datetime,
    provider: str,
    model: str,
    price_version: str,
    limit: int | None,
) -> int:
    """Atomically check recorded spend and persist admission before upstream work."""
    day = started.date().isoformat()
    with database(path) as db:
        if limit is not None:
            db.execute("BEGIN IMMEDIATE")
            spend, *_ = daily_totals(db, day)
            if spend >= limit:
                raise SpendLimitExceeded("Daily gateway spend limit reached.")
        return db.execute(
            """
            INSERT INTO usage_attempts (day, started_at, provider, model, price_version)
            VALUES (?, ?, ?, ?, ?)
            """,
            (day, started.isoformat(), provider, model, price_version),
        ).lastrowid
