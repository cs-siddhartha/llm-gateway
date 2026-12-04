from pathlib import Path

from dotenv import load_dotenv

import constants
from core.errors import LLMGatewayError
from core.providers import anthropic, gemini, openai
from core.router import resolve_model

load_dotenv(Path(__file__).with_name(".env"))


def generate(
    provider=None, model=None, messages=None, max_tokens=constants.DEFAULT_MAX_TOKENS
):
    """Generate a reply using a model alias or an explicit provider and model ID."""
    if not isinstance(model, str) or not model.strip():
        raise LLMGatewayError("A model alias or model ID is required.")
    if messages is None:
        raise LLMGatewayError("Messages are required.")

    if provider is None:
        provider, model = resolve_model(model)
    else:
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
