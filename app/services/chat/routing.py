from app import constants
from app.errors import InvalidChatRequest

MODEL_ROUTES = {
    "fast": (constants.OPENAI, "gpt-6-luna"),
    "anthropic": (constants.ANTHROPIC, "claude-haiku-5-5"),
    "gemini": (constants.GEMINI, "gemini-4-hydrogen"),
}
MODEL_FALLBACKS = {"fast": ("gemini",)}


def resolve_model(alias: str) -> tuple[str, str]:
    """Resolve a caller-facing alias to a provider and model ID."""
    try:
        return MODEL_ROUTES[alias]
    except KeyError as exc:
        raise InvalidChatRequest(f"Unknown model alias: {alias}") from exc


def resolve_targets(
    provider: str | None, model: str, fallbacks: list[str] | tuple[str, ...] | None
) -> list[tuple[str, str]]:
    """Resolve the primary target and unique backups in attempt order."""
    defaults = MODEL_FALLBACKS.get(model, ()) if provider is None else ()
    aliases = _select_fallback_aliases(fallbacks, defaults)
    primary = (
        resolve_model(model) if provider is None else (provider.strip().lower(), model)
    )
    backups = (resolve_model(alias) for alias in aliases)
    return list(dict.fromkeys((primary, *backups)))


def _select_fallback_aliases(
    fallbacks: list[str] | tuple[str, ...] | None, defaults: tuple[str, ...]
) -> list[str] | tuple[str, ...]:
    """Validate a per-call override, including an empty list that disables backups."""
    if fallbacks is None:
        return defaults
    if isinstance(fallbacks, (list, tuple)) and all(
        isinstance(alias, str) for alias in fallbacks
    ):
        return fallbacks
    raise InvalidChatRequest("Fallbacks must be a list or tuple of model aliases.")
