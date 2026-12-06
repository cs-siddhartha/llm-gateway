import os
from collections.abc import Generator

import constants
from core.errors import LLMGatewayError
from core.providers.http import post_json
from core.providers.sse import stream_text_deltas, text_part


def generate_text(model, messages, max_tokens):
    """Send a conversation to Anthropic Messages and extract its reply text."""
    headers = _request_headers()
    payload = _build_payload(model, messages, max_tokens)
    data = post_json(
        "Anthropic", constants.ANTHROPIC_URL, headers=headers, payload=payload
    )
    return _extract_text(data)


def stream_text(model, messages, max_tokens) -> Generator[str]:
    """Yield the visible text blocks in an Anthropic Messages stream."""
    headers = _request_headers()
    payload = _build_payload(model, messages, max_tokens)
    payload["stream"] = True
    return stream_text_deltas(
        "Anthropic",
        constants.ANTHROPIC_URL,
        headers=headers,
        payload=payload,
        parse_event=_parse_stream_event,
    )


def _request_headers():
    """Use the same Anthropic credentials and API version in both modes."""
    api_key = os.getenv("ANTHROPIC_API_KEY")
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


def _parse_stream_event(event):
    """Translate Anthropic text blocks and its terminal message event."""
    match event["type"]:
        case "message_stop":
            return True, None
        case "content_block_start":
            return False, text_part(event["content_block"], "text")
        case "content_block_delta":
            return False, text_part(event["delta"], "text_delta")
    return False, None
