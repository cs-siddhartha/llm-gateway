from collections.abc import Generator
from contextlib import closing
from functools import partial
from pathlib import Path

from dotenv import load_dotenv

import constants
from core import errors
from core.budget import track_attempt
from core.cache import cache_provider_attempts, find_cached_reply
from core.fallback import run_with_fallbacks
from core.providers import ChatProvider, anthropic, gemini, openai
from core.router import resolve_targets
from core.streaming import ChatStreamEvent, stream_with_fallbacks
from core.usage import ChatReply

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
) -> ChatReply | Generator[ChatStreamEvent]:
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

    return _chat_buffered(
        targets, messages=messages, max_tokens=max_tokens, cache=cache
    )


# Preserve the original entry point and exception for callers that import them.
generate = chat
LLMGatewayError = errors.LLMGatewayError


def _chat_buffered(targets, *, messages, max_tokens, cache) -> ChatReply:
    """Follow normal routing, with cache-only lookup after a budget rejection."""
    attempt = partial(_generate_for_provider, messages=messages, max_tokens=max_tokens)
    if not cache:
        return run_with_fallbacks(targets, attempt)
    attempt = cache_provider_attempts(attempt, messages=messages, max_tokens=max_tokens)
    try:
        return run_with_fallbacks(targets, attempt)
    except errors.SpendLimitExceeded:
        cached = find_cached_reply(targets, messages=messages, max_tokens=max_tokens)
        if cached is None:
            raise
        return cached


def _generate_for_provider(provider, model, messages, max_tokens) -> ChatReply:
    """Dispatch one attempt and identify the provider and model in the reply."""
    adapter = _get_provider(provider)
    with track_attempt(provider, model) as attempt:
        text, usage = adapter.generate_text(model, messages, max_tokens)
        attempt.tokens.update(usage)
    return {"provider": provider, "model": model, "text": text, **attempt.details()}


def _stream_for_provider(
    provider, model, messages, max_tokens
) -> Generator[ChatStreamEvent]:
    """Emit text immediately and attach settled usage to the terminal event."""
    adapter = _get_provider(provider)
    with track_attempt(provider, model) as attempt:
        chunks = adapter.stream_text(model, messages, max_tokens, usage=attempt.tokens)
        with closing(chunks):
            for text in chunks:
                if text:
                    yield {
                        "type": "text_delta",
                        "provider": provider,
                        "model": model,
                        "text": text,
                    }
    yield {
        "type": "done",
        "provider": provider,
        "model": model,
        "text": "",
        **attempt.details(),
    }


def _get_provider(provider: str) -> ChatProvider:
    """Resolve adapter names consistently for buffered and streaming requests."""
    try:
        return _PROVIDERS[provider]
    except KeyError as exc:
        raise errors.InvalidChatRequest("Unsupported provider.") from exc
