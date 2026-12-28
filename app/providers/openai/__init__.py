from collections.abc import Generator
from functools import partial

from app import constants
from app.errors import LLMGatewayError
from app.providers.http import post_json
from app.providers.sse import stream_text_deltas
from app.services.providers import get_api_key
from app.usage import TokenUsage, split_input_tokens, token_counts, usage_object


def generate_text(model, messages, max_tokens):
    """Extract the Chat Completions reply and its reported usage."""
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
    return text, _usage(data.get("usage"))


def stream_text(model, messages, max_tokens, *, usage: TokenUsage) -> Generator[str]:
    """Yield visible text and collect the final usage-only chunk."""
    payload = _build_payload(model, messages, max_tokens)
    payload["stream"] = True
    payload["stream_options"] = {"include_usage": True}
    return stream_text_deltas(
        "OpenAI",
        constants.OPENAI_URL,
        headers=_request_headers(),
        payload=payload,
        parse_event=partial(_parse_stream_event, usage=usage),
        done_marker=b"[DONE]",
    )


def _request_headers():
    """Require an OpenAI key before sending either kind of request."""
    api_key = get_api_key(constants.OPENAI)
    if not api_key:
        raise LLMGatewayError("Missing OPENAI_API_KEY.")
    return {"Authorization": f"Bearer {api_key}"}


def _build_payload(model, messages, max_tokens):
    return {"model": model, "messages": messages, "max_completion_tokens": max_tokens}


def _parse_stream_event(event, *, usage):
    """Read the first choice's text while allowing role and usage-only chunks."""
    usage.update(_usage(event.get("usage")))
    choices = event["choices"]
    if not choices:
        return False, None
    return False, choices[0]["delta"].get("content")


def _usage(raw: dict | None) -> TokenUsage:
    """Separate cached input, default-TTL writes, and reasoning from totals."""
    raw = usage_object(raw)
    prompt_details = usage_object(raw.get("prompt_tokens_details"))
    completion_details = usage_object(raw.get("completion_tokens_details"))
    usage = split_input_tokens(
        token_counts(
            input_tokens=raw.get("prompt_tokens"),
            cached_input_tokens=prompt_details.get("cached_tokens"),
            cache_write_30m_tokens=prompt_details.get("cache_write_tokens"),
            output_tokens=raw.get("completion_tokens"),
            reasoning_tokens=completion_details.get("reasoning_tokens"),
        )
    )
    if "output_tokens" in usage:
        usage["output_tokens"] -= usage.get("reasoning_tokens", 0)
        if usage["output_tokens"] < 0:
            return {}
    return usage
