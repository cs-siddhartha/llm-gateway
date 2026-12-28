"""SQLite persistence shared by budget admission and usage reporting."""

import json
import sqlite3
from collections.abc import Callable, Iterator, Sequence
from contextlib import closing, contextmanager
from contextvars import ContextVar
from datetime import datetime
from pathlib import Path

from core.errors import SpendLimitExceeded, UsageStoreError
from core.usage import TokenUsage

d1_query: ContextVar[Callable[..., Sequence[Sequence]] | None] = ContextVar(
    "d1_query", default=None
)

_DAILY_TOTALS = """
    SELECT CAST(COALESCE(SUM(cost_nanodollars), 0) AS TEXT), COALESCE(SUM(tokens), 0),
           COUNT(*), COUNT(*) FILTER (WHERE settled = 1 AND cost_nanodollars IS NULL),
           COUNT(*) FILTER (WHERE settled = 0)
    FROM usage_attempts WHERE day = ?
"""


def settle_attempt(
    path: Path, row_id: int, tokens: TokenUsage, cost_nanodollars: int | None
) -> None:
    """Persist usage and price together so an attempt is counted once."""
    _execute(
        path,
        """
        UPDATE usage_attempts
        SET usage = ?, tokens = ?, cost_nanodollars = ?, settled = 1
        WHERE id = ?
        """,
        json.dumps(tokens) if tokens else None,
        sum(tokens.values()),
        cost_nanodollars,
        row_id,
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


def daily_totals(path: Path, day: str) -> tuple[int, int, int, int, int]:
    """Read recorded usage, preserving integer spend across the D1 binding."""
    spend, tokens, attempts, unpriced, pending = _execute(path, _DAILY_TOTALS, day)[0]
    return int(spend), tokens, attempts, unpriced, pending


def begin_attempt(
    path: Path,
    started: datetime,
    provider: str,
    model: str,
    price_version: str,
    limit: int | None,
) -> int:
    """Atomically check recorded spend and persist admission before upstream work."""
    rows = _execute(
        path,
        """
        INSERT INTO usage_attempts (day, started_at, provider, model, price_version)
        SELECT ?1, ?2, ?3, ?4, ?5
        WHERE ?6 IS NULL OR (
            SELECT COALESCE(SUM(cost_nanodollars), 0) FROM usage_attempts WHERE day = ?1
        ) < CAST(?6 AS INTEGER)
        RETURNING CAST(id AS TEXT)
        """,
        started.date().isoformat(),
        started.isoformat(),
        provider,
        model,
        price_version,
        limit,
    )
    if not rows:
        raise SpendLimitExceeded("Daily gateway spend limit reached.")
    return int(rows[0][0])


def _execute(
    path: Path, statement: str, *params: str | int | None
) -> Sequence[Sequence]:
    """Run ledger SQL on the request's D1 binding or the local SQLite file."""
    query = d1_query.get()
    if query is not None:
        return query(statement, *params)
    with database(path) as db:
        return db.execute(statement, params).fetchall()
