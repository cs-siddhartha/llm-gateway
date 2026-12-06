import os
from collections.abc import Generator

import constants
from core.errors import LLMGatewayError
from core.providers.http import post_json
from core.providers.sse import stream_text_deltas


def generate_text(model, messages, max_tokens):
    """Send the conversation to OpenAI Chat Completions and extract its reply text."""
    data = post_json(
        "OpenAI",
        constants.OPENAI_URL,
        headers=_request_headers(),
        payload=_build_payload(model, messages, max_tokens),
    )

    try:
        text = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMGatewayError("Invalid OpenAI response.") from exc
    if text is not None and not isinstance(text, str):
        raise LLMGatewayError("Invalid OpenAI response.")
    return text


def stream_text(model, messages, max_tokens) -> Generator[str]:
    """Yield visible Chat Completions text as it arrives."""
    payload = _build_payload(model, messages, max_tokens)
    payload["stream"] = True
    return stream_text_deltas(
        "OpenAI",
        constants.OPENAI_URL,
        headers=_request_headers(),
        payload=payload,
        parse_event=_parse_stream_event,
        done_marker=b"[DONE]",
    )


def _request_headers():
    """Require an OpenAI key before sending either kind of request."""
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise LLMGatewayError("Missing OPENAI_API_KEY.")
    return {"Authorization": f"Bearer {api_key}"}


def _build_payload(model, messages, max_tokens):
    return {"model": model, "messages": messages, "max_completion_tokens": max_tokens}


def _parse_stream_event(event):
    """Read the first choice's text while allowing role and usage-only chunks."""
    choices = event["choices"]
    if not choices:
        return False, None
    return False, choices[0]["delta"].get("content")
