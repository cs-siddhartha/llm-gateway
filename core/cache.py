import json
from collections.abc import Sequence
from threading import Lock
from time import monotonic

from core.usage import ChatReply

CACHE_TTL_SECONDS = 300
MAX_CACHE_ENTRIES = 100

_cached_replies: dict[tuple[str, str, str], tuple[float, ChatReply]] = {}
_cache_lock = Lock()


def cache_provider_attempts(attempt, *, messages, max_tokens):
    """Cache successful text replies separately for each attempted target."""
    request_key = _request_key(messages, max_tokens)
    if request_key is None:
        return attempt

    def attempt_with_cache(provider, model):
        """Use the selected provider and model to isolate each target's replies."""
        key = (provider, model, request_key)
        return _get_or_store_reply(key, attempt, provider, model)

    return attempt_with_cache


def find_cached_reply(
    targets: Sequence[tuple[str, str]], *, messages, max_tokens
) -> ChatReply | None:
    """Look through routed cache entries when the budget blocks upstream calls."""
    request_key = _request_key(messages, max_tokens)
    if request_key is None:
        return None
    for provider, model in targets:
        if (reply := _get_cached_reply((provider, model, request_key))) is not None:
            return reply
    return None


def _request_key(messages, max_tokens) -> str | None:
    """Build the same key for provider attempts and cache-only reads."""
    try:
        return json.dumps((messages, max_tokens), sort_keys=True)
    except TypeError, ValueError:
        return None


def _get_or_store_reply(key, attempt, provider, model):
    """Return a cached reply or save a fresh text reply for this request."""
    cached_reply = _get_cached_reply(key)
    if cached_reply is not None:
        return cached_reply

    reply = attempt(provider, model)
    if isinstance(reply["text"], str):
        _store_reply(key, reply)
    return reply


def _get_cached_reply(key):
    """Return a fresh cached reply and remove expired entries on lookup."""
    with _cache_lock:
        entry = _cached_replies.get(key)
        if entry is None:
            return None

        expires_at, reply = entry
        if monotonic() < expires_at:
            return reply.copy()

        del _cached_replies[key]
        return None


def _store_reply(key, reply):
    """Save a reply and evict the oldest entry when the cache reaches its limit."""
    cached: ChatReply = {**reply, "usage": None, "cost_usd": 0.0, "cache_hit": True}
    with _cache_lock:
        _cached_replies.pop(key, None)
        _cached_replies[key] = (monotonic() + CACHE_TTL_SECONDS, cached)
        if len(_cached_replies) > MAX_CACHE_ENTRIES:
            del _cached_replies[next(iter(_cached_replies))]
