import os

import requests

import constants
from core.errors import LLMGatewayError


def generate_text(model, messages, max_tokens):
    """Send a conversation to Anthropic Messages and extract its reply text."""
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise LLMGatewayError("Missing ANTHROPIC_API_KEY.")

    headers = {
        "x-api-key": api_key,
        "anthropic-version": constants.ANTHROPIC_VERSION,
        "Content-Type": "application/json",
    }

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

    try:
        response = requests.post(
            constants.ANTHROPIC_URL,
            headers=headers,
            json=payload,
            timeout=constants.DEFAULT_TIMEOUT,
        )
    except requests.Timeout as exc:
        raise LLMGatewayError("Anthropic request timed out.") from exc

    if response.status_code != 200:
        raise LLMGatewayError("Anthropic API error: " + response.text)

    data = response.json()
    content = data.get("content", [])
    text_block = next((block for block in content if block.get("type") == "text"), None)
    return text_block.get("text") if text_block else None
