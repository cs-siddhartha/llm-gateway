import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal, DecimalException, InvalidOperation
from pathlib import Path

from core.errors import PricingUnavailable, SpendLimitExceeded, UsageStoreError
from core.pricing import NANODOLLARS_PER_USD, PRICE_VERSION, has_price, price_usage
from core.usage import TokenUsage, UsageDetails

_DEFAULT_PATH = Path(__file__).resolve().parents[1] / ".gateway-usage.sqlite3"
_DAILY_TOTALS = """
    SELECT COALESCE(SUM(cost_nanodollars), 0), COALESCE(SUM(tokens), 0),
           COUNT(*), COUNT(*) FILTER (WHERE settled = 1 AND cost_nanodollars IS NULL),
           COUNT(*) FILTER (WHERE settled = 0)
    FROM usage_attempts WHERE day = ?
"""


@dataclass
class AttemptUsage:
    """Collect provider counts during an attempt and expose its settled cost."""

    tokens: TokenUsage = field(default_factory=dict)
    cost_nanodollars: int | None = None

    def details(self) -> UsageDetails:
        """Return the public fields shared by complete and streamed replies."""
        return {
            "usage": self.tokens or None,
            "cost_usd": _usd(self.cost_nanodollars),
            "cache_hit": False,
        }


@contextmanager
def track_attempt(provider: str, model: str) -> Iterator[AttemptUsage]:
    """Admit and record one upstream attempt, even if it ends without usage."""
    started = datetime.now(UTC)
    path = Path(os.getenv("GATEWAY_USAGE_DB") or _DEFAULT_PATH)
    row_id = _begin_attempt(path, started, provider, model, _daily_limit())
    attempt = AttemptUsage()
    try:
        yield attempt
    finally:
        attempt.cost_nanodollars = price_usage(provider, model, attempt.tokens)
        _settle_attempt(path, row_id, attempt)


def usage_today() -> dict:
    """Return today's recorded spend, usage, and current budget in UTC."""
    today = datetime.now(UTC).date()
    limit = _daily_limit()
    path = Path(os.getenv("GATEWAY_USAGE_DB") or _DEFAULT_PATH)
    with _database(path) as db:
        spend, tokens, attempts, unpriced, pending = db.execute(
            _DAILY_TOTALS, (today.isoformat(),)
        ).fetchone()
    return {
        "date": today.isoformat(),
        "resets_at": datetime.combine(
            today + timedelta(days=1), time(), UTC
        ).isoformat(),
        "budget_usd": _usd(limit),
        "spend_usd": _usd(spend),
        "remaining_usd": None if limit is None else _usd(max(0, limit - spend)),
        "tokens": tokens,
        "attempts": attempts,
        "unpriced_attempts": unpriced,
        "unsettled_attempts": pending,
    }


def _begin_attempt(path, started, provider, model, limit) -> int:
    """Check recorded spend and persist admission before calling a provider."""
    day = started.date().isoformat()
    if limit is not None and not has_price(provider, model):
        raise PricingUnavailable(f"Pricing is unavailable for {provider}/{model}.")
    with _database(path) as db:
        if limit is not None:
            db.execute("BEGIN IMMEDIATE")
            spend, *_ = db.execute(_DAILY_TOTALS, (day,)).fetchone()
            if spend >= limit:
                raise SpendLimitExceeded("Daily gateway spend limit reached.")
        return db.execute(
            """
            INSERT INTO usage_attempts (day, started_at, provider, model, price_version)
            VALUES (?, ?, ?, ?, ?)
            """,
            (day, started.isoformat(), provider, model, PRICE_VERSION),
        ).lastrowid


def _settle_attempt(path: Path, row_id: int, attempt: AttemptUsage) -> None:
    """Persist usage and price together so an attempt is counted once."""
    with _database(path) as db:
        db.execute(
            """
            UPDATE usage_attempts
            SET usage = ?, tokens = ?, cost_nanodollars = ?, settled = 1
            WHERE id = ?
            """,
            (
                json.dumps(attempt.tokens) if attempt.tokens else None,
                sum(attempt.tokens.values()),
                attempt.cost_nanodollars,
                row_id,
            ),
        )


@contextmanager
def _database(path: Path) -> Iterator[sqlite3.Connection]:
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


def _daily_limit() -> int | None:
    """Read an optional USD limit without rounding in the budget comparison."""
    raw = os.getenv("GATEWAY_DAILY_BUDGET_USD", "").strip()
    if not raw:
        return None
    try:
        amount = Decimal(raw) * NANODOLLARS_PER_USD
        if not 0 <= amount <= 2**63 - 1 or amount != amount.to_integral_value():
            raise InvalidOperation
        return int(amount)
    except (DecimalException, ValueError) as exc:
        raise UsageStoreError(
            "GATEWAY_DAILY_BUDGET_USD must be a nonnegative amount with up to nine decimal places."
        ) from exc


def _usd(nanodollars: int | None) -> float | None:
    return None if nanodollars is None else nanodollars / NANODOLLARS_PER_USD
