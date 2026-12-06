from functools import partial
from pathlib import Path

from dotenv import load_dotenv

import constants
from core.cache import cache_provider_attempts
from core.errors import LLMGatewayError
from core.fallback import run_with_fallbacks
from core.providers import anthropic, gemini, openai
from core.router import resolve_targets

load_dotenv(Path(__file__).with_name(".env"))


def chat(
    provider=None,
    model=None,
    messages=None,
    max_tokens=constants.DEFAULT_MAX_TOKENS,
    *,
    fallbacks: list[str] | tuple[str, ...] | None = None,
    cache: bool = True,
):
    """Generate a reply and optionally try backup model aliases in order."""
    if not isinstance(model, str) or not model.strip():
        raise LLMGatewayError("A model alias or model ID is required.")
    if messages is None:
        raise LLMGatewayError("Messages are required.")

    targets = resolve_targets(provider, model, fallbacks)
    attempt = partial(_generate_for_provider, messages=messages, max_tokens=max_tokens)
    if cache:
        attempt = cache_provider_attempts(
            attempt, messages=messages, max_tokens=max_tokens
        )
    return run_with_fallbacks(targets, attempt)


# Preserve the original entry point for callers that already import it.
generate = chat


def _generate_for_provider(provider, model, messages, max_tokens):
    """Dispatch one attempt and identify the provider and model in the reply."""
    if provider == constants.ANTHROPIC:
        text = anthropic.generate_text(model, messages, max_tokens)
    elif provider == constants.OPENAI:
        text = openai.generate_text(model, messages, max_tokens)
    elif provider == constants.GEMINI:
        text = gemini.generate_text(model, messages, max_tokens)
    else:
        raise LLMGatewayError("Unsupported provider.")

    return {"provider": provider, "model": model, "text": text}
