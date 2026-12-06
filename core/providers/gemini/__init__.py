import os
from collections.abc import Generator

import constants
from core.errors import LLMGatewayError
from core.providers.http import post_json
from core.providers.sse import stream_text_deltas, text_part


def generate_text(model, messages, max_tokens):
    """Send a stateless Gemini interaction using the caller's text conversation."""
    interaction = post_json(
        "Gemini",
        constants.GEMINI_INTERACTIONS_URL,
        headers=_request_headers(),
        payload=_build_payload(model, messages, max_tokens),
    )
    return _extract_text(interaction)


def stream_text(model, messages, max_tokens) -> Generator[str]:
    """Yield model text deltas from the stateless Interactions API stream."""
    headers = _request_headers()
    payload = _build_payload(model, messages, max_tokens)
    payload["stream"] = True
    return stream_text_deltas(
        "Gemini",
        f"{constants.GEMINI_INTERACTIONS_URL}?alt=sse",
        headers=headers,
        payload=payload,
        parse_event=_parse_stream_event,
    )


def _request_headers():
    """Keep interaction authentication and revision consistent in both modes."""
    api_key = os.getenv("GEMINI_API_KEY")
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


def _parse_stream_event(event):
    """Translate Gemini text steps and verify the final interaction status."""
    match event["event_type"]:
        case "interaction.completed":
            _check_interaction_status(event["interaction"])
            return True, None
        case "step.delta":
            return False, text_part(event["delta"], "text")
    return False, None


def _model_text_parts(steps):
    """Yield text parts from model output while skipping other step types."""
    for step in steps:
        if step["type"] != "model_output":
            continue
        for part in step["content"]:
            if part["type"] == "text":
                yield part["text"]
