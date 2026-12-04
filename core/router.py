import constants
from core.errors import LLMGatewayError

MODEL_ROUTES = {
    "fast": (constants.OPENAI, "gpt-6-luna"),
    "anthropic": (constants.ANTHROPIC, "claude-haiku-5-5"),
    "gemini": (constants.GEMINI, "gemini-4-hydrogen"),
}
MODEL_FALLBACKS = {"fast": "gemini"}
FALLBACK_HTTP_STATUSES = {429, 503}


def resolve_model(alias: str) -> tuple[str, str]:
    """Resolve a caller-facing alias to a provider and model ID."""
    try:
        return MODEL_ROUTES[alias]
    except KeyError as exc:
        raise LLMGatewayError(f"Unknown model alias: {alias}") from exc
