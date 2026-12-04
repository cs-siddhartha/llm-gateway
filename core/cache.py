import json

_cached_replies: dict[tuple[str, str, str], dict[str, str | None]] = {}


def cache_provider_attempts(attempt, *, messages, max_tokens):
    """Cache successful text replies separately for each attempted target."""
    try:
        request_key = json.dumps((messages, max_tokens), sort_keys=True)
    except TypeError, ValueError:
        return attempt

    def attempt_with_cache(provider, model):
        """Use the selected provider and model to isolate each target's replies."""
        key = (provider, model, request_key)
        return _get_or_store_reply(key, attempt, provider, model)

    return attempt_with_cache


def _get_or_store_reply(key, attempt, provider, model):
    """Return a cached reply or save a fresh text reply for this request."""
    cached_reply = _cached_replies.get(key)
    if cached_reply is not None:
        return cached_reply.copy()

    reply = attempt(provider, model)
    if isinstance(reply["text"], str):
        _cached_replies[key] = reply.copy()
    return reply
