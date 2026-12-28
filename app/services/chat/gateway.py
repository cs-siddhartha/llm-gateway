from collections.abc import Generator
from contextlib import closing
from functools import partial

from app import constants, errors
from app.providers import get_provider
from app.services.accounting.budget import track_attempt
from app.services.chat.cache import cache_provider_attempts, find_cached_reply
from app.services.chat.fallback import run_with_fallbacks
from app.services.chat.routing import resolve_targets
from app.services.chat.streaming import stream_with_fallbacks
from app.usage import ChatReply, ChatStreamEvent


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
    adapter = get_provider(provider)
    with track_attempt(provider, model) as attempt:
        text, usage = adapter.generate_text(model, messages, max_tokens)
        attempt.tokens.update(usage)
    return {"provider": provider, "model": model, "text": text, **attempt.details()}


def _stream_for_provider(
    provider, model, messages, max_tokens
) -> Generator[ChatStreamEvent]:
    """Emit text immediately and attach settled usage to the terminal event."""
    adapter = get_provider(provider)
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
