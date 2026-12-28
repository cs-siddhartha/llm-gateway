from collections.abc import Generator
from functools import partial

from app import constants
from app.errors import LLMGatewayError
from app.providers.http import post_json
from app.providers.sse import stream_text_deltas, text_part
from app.services.providers import get_api_key
from app.usage import TokenUsage, token_counts, usage_object


def generate_text(model, messages, max_tokens):
    """Extract the Messages reply and its reported usage."""
    headers = _request_headers()
    payload = _build_payload(model, messages, max_tokens)
    data = post_json(
        "Anthropic", constants.ANTHROPIC_URL, headers=headers, payload=payload
    )
    return _extract_text(data), _usage(data.get("usage"))


def stream_text(model, messages, max_tokens, *, usage: TokenUsage) -> Generator[str]:
    """Yield text blocks and retain the cumulative usage reported by Anthropic."""
    headers = _request_headers()
    payload = _build_payload(model, messages, max_tokens)
    payload["stream"] = True
    return stream_text_deltas(
        "Anthropic",
        constants.ANTHROPIC_URL,
        headers=headers,
        payload=payload,
        parse_event=partial(_parse_stream_event, usage=usage),
    )


def _request_headers():
    """Use the same Anthropic credentials and API version in both modes."""
    api_key = get_api_key(constants.ANTHROPIC)
    if not api_key:
        raise LLMGatewayError("Missing ANTHROPIC_API_KEY.")

    return {
        "x-api-key": api_key,
        "anthropic-version": constants.ANTHROPIC_VERSION,
        "Content-Type": "application/json",
    }


def _build_payload(model, messages, max_tokens):
    """Move system instructions into the Anthropic Messages payload."""
    system_text = None
    non_system_messages = []
    for msg in messages:
        if msg.get("role") == "system":
            system_text = msg.get("content")
        else:
            non_system_messages.append(msg)

    payload = {
        "model": model,
        "messages": non_system_messages,
        "max_tokens": max_tokens,
    }
    if system_text:
        payload["system"] = system_text

    return payload


def _extract_text(data):
    """Read the first text block and preserve valid replies without text."""
    try:
        content = data["content"]
        if not isinstance(content, list):
            raise LLMGatewayError("Invalid Anthropic response.")
        text = next(
            (block["text"] for block in content if block["type"] == "text"), None
        )
    except (KeyError, TypeError) as exc:
        raise LLMGatewayError("Invalid Anthropic response.") from exc
    if text is not None and not isinstance(text, str):
        raise LLMGatewayError("Invalid Anthropic response.")
    return text


def _parse_stream_event(event, *, usage):
    """Translate Anthropic text blocks and its terminal message event."""
    _collect_usage(event, usage)
    match event["type"]:
        case "message_stop":
            return True, None
        case "content_block_start":
            return False, text_part(event["content_block"], "text")
        case "content_block_delta":
            return False, text_part(event["delta"], "text_delta")
    return False, None


def _collect_usage(event: dict, usage: TokenUsage) -> None:
    """Keep initial input counts and use the cumulative delta for output."""
    match event["type"]:
        case "message_start":
            initial = _usage(event["message"].get("usage"))
            initial.pop("output_tokens", None)
            usage.update(initial)
        case "message_delta":
            usage.update(_usage(event.get("usage")))


def _usage(raw: dict | None) -> TokenUsage:
    """Keep Anthropic's disjoint input, cache, and output categories."""
    raw = usage_object(raw)
    cache_creation = usage_object(raw.get("cache_creation"))
    fallback_cache_write = (
        None if cache_creation else raw.get("cache_creation_input_tokens")
    )
    return token_counts(
        input_tokens=raw.get("input_tokens"),
        output_tokens=raw.get("output_tokens"),
        cached_input_tokens=raw.get("cache_read_input_tokens"),
        cache_write_5m_tokens=cache_creation.get(
            "ephemeral_5m_input_tokens", fallback_cache_write
        ),
        cache_write_1h_tokens=cache_creation.get("ephemeral_1h_input_tokens"),
    )
