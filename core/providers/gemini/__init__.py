import os

import requests

import constants
from core.errors import LLMGatewayError


def generate_text(model, messages, max_tokens):
    """Send a stateless Gemini interaction using the caller's text conversation."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise LLMGatewayError("Missing GEMINI_API_KEY.")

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

    payload = {
        "model": model.removeprefix("models/"),
        "input": steps,
        "store": False,
        "generation_config": {"max_output_tokens": max_tokens},
    }
    if system_messages:
        payload["system_instruction"] = "\n\n".join(system_messages)

    try:
        response = requests.post(
            constants.GEMINI_INTERACTIONS_URL,
            headers={
                "x-goog-api-key": api_key,
                "Api-Revision": constants.GEMINI_API_REVISION,
            },
            json=payload,
            timeout=constants.DEFAULT_TIMEOUT,
        )
    except requests.RequestException as exc:
        raise LLMGatewayError("Gemini request failed.") from exc

    if response.status_code != 200:
        raise LLMGatewayError(f"Gemini API error (HTTP {response.status_code}).")

    try:
        interaction = response.json()
        status = interaction["status"]
        if status not in {"completed", "incomplete"}:
            raise LLMGatewayError(f"Gemini interaction ended with status {status!r}.")

        return (
            "".join(
                part["text"]
                for step in interaction.get("steps", [])
                if step["type"] == "model_output"
                for part in step["content"]
                if part["type"] == "text"
            )
            or None
        )
    except (ValueError, AttributeError, KeyError, TypeError) as exc:
        raise LLMGatewayError("Invalid Gemini response.") from exc
