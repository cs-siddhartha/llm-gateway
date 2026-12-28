from typing import Literal, NotRequired, TypedDict

type TokenUsage = dict[str, int]


class UsageDetails(TypedDict):
    """Usage and estimated spend attributed to this gateway reply."""

    usage: TokenUsage | None
    cost_usd: float | None
    cache_hit: bool


class ChatReply(UsageDetails):
    """Complete text reply with the model that served it."""

    provider: str
    model: str
    text: str | None


class ChatStreamEvent(TypedDict):
    """Shared stream contract keeps transports independent of orchestration."""

    type: Literal["text_delta", "done"]
    provider: str
    model: str
    text: str
    usage: NotRequired[TokenUsage | None]
    cost_usd: NotRequired[float | None]
    cache_hit: NotRequired[bool]


def usage_object(raw: object) -> dict:
    """Treat absent or malformed provider usage objects as unavailable."""
    return raw if isinstance(raw, dict) else {}


def token_counts(**counts: object) -> TokenUsage:
    """Keep only the nonnegative integer counts a provider actually supplied."""
    return {
        name: count
        for name, count in counts.items()
        if isinstance(count, int) and not isinstance(count, bool) and count >= 0
    }


def split_input_tokens(usage: TokenUsage) -> TokenUsage:
    """Separate cache reads and writes from a provider's inclusive input total."""
    if "input_tokens" not in usage:
        return usage
    cached = sum(count for name, count in usage.items() if name.startswith("cache"))
    if cached > usage["input_tokens"]:
        return {}
    return {**usage, "input_tokens": usage["input_tokens"] - cached}
