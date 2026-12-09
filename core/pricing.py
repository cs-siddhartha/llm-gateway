"""Versioned standard API prices for the gateway's configured models."""

from core.usage import TokenUsage

PRICE_VERSION = "2026-12-07"
NANODOLLARS_PER_USD = 1_000_000_000

# Integer nanodollars per token. Sources are linked in the README.
MODEL_PRICES = {
    ("openai", "gpt-6-luna"): (
        (
            272_000,
            {
                "input_tokens": 100,
                "cached_input_tokens": 10,
                "cache_write_30m_tokens": 125,
                "output_tokens": 500,
                "reasoning_tokens": 500,
            },
        ),
        (
            None,
            {
                "input_tokens": 200,
                "cached_input_tokens": 20,
                "cache_write_30m_tokens": 250,
                "output_tokens": 750,
                "reasoning_tokens": 750,
            },
        ),
    ),
    ("anthropic", "claude-haiku-5-5"): (
        (
            100_000,
            {
                "input_tokens": 100,
                "cached_input_tokens": 10,
                "cache_write_5m_tokens": 125,
                "cache_write_1h_tokens": 200,
                "output_tokens": 500,
            },
        ),
        (
            None,
            {
                "input_tokens": 500,
                "cached_input_tokens": 50,
                "cache_write_5m_tokens": 625,
                "cache_write_1h_tokens": 1_000,
                "output_tokens": 2_500,
            },
        ),
    ),
    ("gemini", "gemini-4-hydrogen"): (
        (
            None,
            {
                "input_tokens": 1_500,
                "cached_input_tokens": 75,
                "output_tokens": 7_500,
                "reasoning_tokens": 7_500,
                "tool_input_tokens": 1_500,
            },
        ),
    ),
}


def _model_key(provider: str, model: str) -> tuple[str, str]:
    return provider, model.removeprefix("models/") if provider == "gemini" else model


def has_price(provider: str, model: str) -> bool:
    return _model_key(provider, model) in MODEL_PRICES


def price_usage(provider: str, model: str, usage: TokenUsage) -> int | None:
    """Price reported, disjoint counts using the serving model's applicable tier."""
    tiers = MODEL_PRICES.get(_model_key(provider, model))
    if tiers is None or not {"input_tokens", "output_tokens"} <= usage.keys():
        return None
    prompt_tokens = sum(
        count
        for name, count in usage.items()
        if name not in {"output_tokens", "reasoning_tokens"}
    )
    rates = next(
        rates for ceiling, rates in tiers if ceiling is None or prompt_tokens <= ceiling
    )
    if not usage.keys() <= rates.keys():
        return None
    return sum(count * rates[name] for name, count in usage.items())
