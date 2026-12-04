import os

import constants
from core.errors import LLMGatewayError
from core.providers.http import post_json


def generate_text(model, messages, max_tokens):
    """Send the conversation to OpenAI Chat Completions and extract its reply text."""
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise LLMGatewayError("Missing OPENAI_API_KEY.")

    data = post_json(
        "OpenAI",
        constants.OPENAI_URL,
        headers={"Authorization": f"Bearer {api_key}"},
        payload={
            "model": model,
            "messages": messages,
            "max_completion_tokens": max_tokens,
        },
    )

    try:
        text = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMGatewayError("Invalid OpenAI response.") from exc
    if text is not None and not isinstance(text, str):
        raise LLMGatewayError("Invalid OpenAI response.")
    return text
