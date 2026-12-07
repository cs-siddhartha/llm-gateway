from collections.abc import Generator
from functools import partial
from pathlib import Path

from dotenv import load_dotenv

import constants
from core import errors
from core.cache import cache_provider_attempts
from core.fallback import run_with_fallbacks
from core.providers import ChatProvider, anthropic, gemini, openai
from core.router import resolve_targets
from core.streaming import ChatStreamEvent, stream_with_fallbacks

load_dotenv(Path(__file__).with_name(".env"))

_PROVIDERS: dict[str, ChatProvider] = {
    constants.ANTHROPIC: anthropic,
    constants.OPENAI: openai,
    constants.GEMINI: gemini,
}


def chat(
    provider=None,
    model=None,
    messages=None,
    max_tokens=constants.DEFAULT_MAX_TOKENS,
    *,
    fallbacks: list[str] | tuple[str, ...] | None = None,
    cache: bool = True,
    stream: bool = False,
) -> dict[str, str | None] | Generator[ChatStreamEvent]:
    """Return a complete reply or yield provider-independent streaming events."""
    if not isinstance(model, str) or not model.strip():
        raise errors.InvalidChatRequest("A model alias or model ID is required.")
    if messages is None:
        raise errors.InvalidChatRequest("Messages are required.")

    targets = resolve_targets(provider, model, fallbacks)
    if stream:
        attempt = partial(
            _stream_for_provider, messages=messages, max_tokens=max_tokens
        )
        return stream_with_fallbacks(targets, attempt)

    attempt = partial(_generate_for_provider, messages=messages, max_tokens=max_tokens)
    if cache:
        attempt = cache_provider_attempts(
            attempt, messages=messages, max_tokens=max_tokens
        )
    return run_with_fallbacks(targets, attempt)


# Preserve the original entry point and exception for callers that import them.
generate = chat
LLMGatewayError = errors.LLMGatewayError


def _generate_for_provider(provider, model, messages, max_tokens):
    """Dispatch one attempt and identify the provider and model in the reply."""
    text = _get_provider(provider).generate_text(model, messages, max_tokens)
    return {"provider": provider, "model": model, "text": text}


def _stream_for_provider(provider, model, messages, max_tokens) -> Generator[str]:
    """Ask the selected adapter for text deltas using the shared stream contract."""
    return _get_provider(provider).stream_text(model, messages, max_tokens)


def _get_provider(provider: str) -> ChatProvider:
    """Resolve adapter names consistently for buffered and streaming requests."""
    try:
        return _PROVIDERS[provider]
    except KeyError as exc:
        raise errors.InvalidChatRequest("Unsupported provider.") from exc
