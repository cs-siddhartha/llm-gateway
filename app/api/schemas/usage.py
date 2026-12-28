"""Response model for daily usage and budget reporting."""

from pydantic import BaseModel


class UsageReport(BaseModel):
    """Expose the UTC budget window and recorded usage totals."""

    date: str
    resets_at: str
    budget_usd: float | None
    spend_usd: float
    remaining_usd: float | None
    tokens: int
    attempts: int
    unpriced_attempts: int
    unsettled_attempts: int
