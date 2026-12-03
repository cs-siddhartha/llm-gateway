import os

import requests

import constants
from core.errors import LLMGatewayError


def generate_text(model, messages, max_tokens):
    """Send the conversation to OpenAI Chat Completions and extract its reply text."""
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise LLMGatewayError("Missing OPENAI_API_KEY.")

    try:
        response = requests.post(
            constants.OPENAI_URL,
            headers={"Authorization": f"Bearer {api_key}"},
            json={
                "model": model,
                "messages": messages,
                "max_completion_tokens": max_tokens,
            },
            timeout=constants.DEFAULT_TIMEOUT,
        )
    except requests.RequestException as exc:
        raise LLMGatewayError("OpenAI request failed.") from exc

    if response.status_code != 200:
        raise LLMGatewayError(f"OpenAI API error (HTTP {response.status_code}).")

    try:
        return response.json()["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise LLMGatewayError("Invalid OpenAI response.") from exc
