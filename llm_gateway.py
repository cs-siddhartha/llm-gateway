from pathlib import Path

from dotenv import load_dotenv

import constants
from core.errors import LLMGatewayError
from core.providers import anthropic, gemini, openai

load_dotenv(Path(__file__).with_name(".env"))


def generate(provider, model, messages, max_tokens=constants.DEFAULT_MAX_TOKENS):
    """Return a normalized response for a chat request to a supported provider."""

    provider = provider.strip().lower()

    if provider == constants.ANTHROPIC:
        text = anthropic.generate_text(model, messages, max_tokens)
    elif provider == constants.OPENAI:
        text = openai.generate_text(model, messages, max_tokens)
    elif provider == constants.GEMINI:
        text = gemini.generate_text(model, messages, max_tokens)
    else:
        raise LLMGatewayError("Unsupported provider.")

    return {"provider": provider, "model": model, "text": text}
