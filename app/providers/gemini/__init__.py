from collections.abc import Generator
from functools import partial

from app import constants
from app.errors import LLMGatewayError
from app.providers.http import post_json
from app.providers.sse import stream_text_deltas, text_part
from app.services.providers import get_api_key
from app.usage import TokenUsage, split_input_tokens, token_counts, usage_object


def generate_text(model, messages, max_tokens):
    """Send a stateless Gemini interaction using the caller's text conversation."""
    interaction = post_json(
        "Gemini",
        constants.GEMINI_INTERACTIONS_URL,
        headers=_request_headers(),
        payload=_build_payload(model, messages, max_tokens),
    )
    return _extract_text(interaction), _usage(interaction.get("usage"))


def stream_text(model, messages, max_tokens, *, usage: TokenUsage) -> Generator[str]:
    """Yield text deltas and capture usage from the terminal interaction."""
    headers = _request_headers()
    payload = _build_payload(model, messages, max_tokens)
    payload["stream"] = True
    return stream_text_deltas(
        "Gemini",
        f"{constants.GEMINI_INTERACTIONS_URL}?alt=sse",
        headers=headers,
        payload=payload,
        parse_event=partial(_parse_stream_event, usage=usage),
    )


def _request_headers():
    """Keep interaction authentication and revision consistent in both modes."""
    api_key = get_api_key(constants.GEMINI)
    if not api_key:
        raise LLMGatewayError("Missing GEMINI_API_KEY.")
    return {"x-goog-api-key": api_key, "Api-Revision": constants.GEMINI_API_REVISION}


def _build_payload(model, messages, max_tokens):
    """Turn the caller's message history into a stateless interaction request."""
    system_messages, steps = _format_messages(messages)
    payload = {
        "model": model.removeprefix("models/"),
        "input": steps,
        "store": False,
        "generation_config": {"max_output_tokens": max_tokens},
    }
    if system_messages:
        payload["system_instruction"] = "\n\n".join(system_messages)

    return payload


def _format_messages(messages):
    """Split system instructions from Gemini's user and assistant steps."""
    system_messages = []
    steps = []
    step_types = {"user": "user_input", "assistant": "model_output"}
    for message in messages:
        role = message.get("role")
        content = message.get("content")
        if not isinstance(content, str):
            raise LLMGatewayError("Gemini messages must contain text.")
        if role == "system":
            system_messages.append(content)
        elif role in step_types:
            steps.append(
                {
                    "type": step_types[role],
                    "content": [{"type": "text", "text": content}],
                }
            )
        else:
            raise LLMGatewayError(f"Unsupported Gemini message role: {role}.")
    return system_messages, steps


def _extract_text(interaction):
    """Check the Interaction status and extract text from its reply steps."""
    try:
        _check_interaction_status(interaction)
        return "".join(_model_text_parts(interaction.get("steps", []))) or None
    except (KeyError, TypeError) as exc:
        raise LLMGatewayError("Invalid Gemini response.") from exc


def _check_interaction_status(interaction):
    """Accept completed replies and valid partial replies at the token limit."""
    status = interaction["status"]
    if status not in {"completed", "incomplete"}:
        raise LLMGatewayError(f"Gemini interaction ended with status {status!r}.")


def _parse_stream_event(event, *, usage):
    """Translate Gemini text steps and verify the final interaction status."""
    match event["event_type"]:
        case "interaction.completed":
            usage.update(_usage(event["interaction"].get("usage")))
            _check_interaction_status(event["interaction"])
            return True, None
        case "step.delta":
            return False, text_part(event["delta"], "text")
    return False, None


def _usage(raw: dict | None) -> TokenUsage:
    """Separate Gemini cache reads, visible output, and thinking tokens."""
    raw = usage_object(raw)
    return split_input_tokens(
        token_counts(
            input_tokens=raw.get("total_input_tokens"),
            cached_input_tokens=raw.get("total_cached_tokens"),
            output_tokens=raw.get("total_output_tokens"),
            reasoning_tokens=raw.get("total_thought_tokens"),
            tool_input_tokens=raw.get("total_tool_use_tokens"),
        )
    )


def _model_text_parts(steps):
    """Yield text parts from model output while skipping other step types."""
    for step in steps:
        if step["type"] != "model_output":
            continue
        for part in step["content"]:
            if part["type"] == "text":
                yield part["text"]
