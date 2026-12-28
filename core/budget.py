import os
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal, DecimalException, InvalidOperation
from pathlib import Path

from core.errors import PricingUnavailable, UsageStoreError
from core.ledger import begin_attempt, daily_totals, settle_attempt
from core.pricing import NANODOLLARS_PER_USD, PRICE_VERSION, has_price, price_usage
from core.usage import TokenUsage, UsageDetails

_DEFAULT_PATH = Path(__file__).resolve().parents[1] / ".gateway-usage.sqlite3"
worker_daily_budget: ContextVar[str | None] = ContextVar(
    "worker_daily_budget", default=None
)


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
    path = _usage_path()
    row_id = _begin_attempt(path, started, provider, model, _daily_limit())
    attempt = AttemptUsage()
    try:
        yield attempt
    finally:
        attempt.cost_nanodollars = price_usage(provider, model, attempt.tokens)
        settle_attempt(path, row_id, attempt.tokens, attempt.cost_nanodollars)


def usage_today() -> dict:
    """Return today's recorded spend, usage, and current budget in UTC."""
    today = datetime.now(UTC).date()
    limit = _daily_limit()
    path = _usage_path()
    spend, tokens, attempts, unpriced, pending = daily_totals(path, today.isoformat())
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
    if limit is not None and not has_price(provider, model):
        raise PricingUnavailable(f"Pricing is unavailable for {provider}/{model}.")
    return begin_attempt(path, started, provider, model, PRICE_VERSION, limit)


def _daily_limit() -> int | None:
    """Read an optional USD limit without rounding in the budget comparison."""
    configured = worker_daily_budget.get()
    raw = (
        os.getenv("GATEWAY_DAILY_BUDGET_USD", "") if configured is None else configured
    ).strip()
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


def _usage_path() -> Path:
    return Path(os.getenv("GATEWAY_USAGE_DB") or _DEFAULT_PATH)
