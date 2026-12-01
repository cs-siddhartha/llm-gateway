import os
from pathlib import Path
from urllib.parse import quote

import requests
from dotenv import load_dotenv

import constants

load_dotenv(Path(__file__).with_name(".env"))


class LLMGatewayError(Exception):
    """Raised when the gateway cannot return a valid response."""


def generate(provider, model, messages, max_tokens=constants.DEFAULT_MAX_TOKENS):
    """Return a normalized response for a chat request to a supported provider."""

    provider = provider.strip().lower()

    if provider == constants.ANTHROPIC:
        text = _call_anthropic(model, messages, max_tokens)
    elif provider == constants.OPENAI:
        text = _call_openai(model, messages, max_tokens)
    elif provider == constants.GEMINI:
        text = _call_gemini(model, messages, max_tokens)
    else:
        raise LLMGatewayError("Unsupported provider.")

    return {"provider": provider, "model": model, "text": text}


def _call_anthropic(model, messages, max_tokens):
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


def _call_openai(model, messages, max_tokens):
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


def _call_gemini(model, messages, max_tokens):
    """Translate text chat messages to Gemini's format and extract the reply."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise LLMGatewayError("Missing GEMINI_API_KEY.")

    system_parts = []
    contents = []
    roles = {"user": "user", "assistant": "model"}
    for message in messages:
        role = message.get("role")
        content = message.get("content")
        if not isinstance(content, str):
            raise LLMGatewayError("Gemini messages must contain text.")
        part = {"text": content}
        if role == "system":
            system_parts.append(part)
        elif role in roles:
            contents.append({"role": roles[role], "parts": [part]})
        else:
            raise LLMGatewayError(f"Unsupported Gemini message role: {role}.")

    payload = {
        "contents": contents,
        "generationConfig": {"maxOutputTokens": max_tokens},
    }
    if system_parts:
        payload["systemInstruction"] = {"parts": system_parts}

    model_id = quote(model.removeprefix("models/"), safe="")
    try:
        response = requests.post(
            f"{constants.GEMINI_MODELS_URL}/{model_id}:generateContent",
            headers={"x-goog-api-key": api_key},
            json=payload,
            timeout=constants.DEFAULT_TIMEOUT,
        )
    except requests.RequestException as exc:
        raise LLMGatewayError("Gemini request failed.") from exc

    if response.status_code != 200:
        raise LLMGatewayError(f"Gemini API error (HTTP {response.status_code}).")

    try:
        candidates = response.json().get("candidates", [])
        if not candidates:
            return None
        parts = candidates[0].get("content", {}).get("parts", [])
        return (
            "".join(
                part["text"]
                for part in parts
                if "text" in part and not part.get("thought")
            )
            or None
        )
    except (ValueError, AttributeError, KeyError, TypeError) as exc:
        raise LLMGatewayError("Invalid Gemini response.") from exc
