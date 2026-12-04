from pathlib import Path

from dotenv import load_dotenv

import constants
from core.errors import LLMGatewayError, ProviderHTTPError
from core.providers import anthropic, gemini, openai
from core.router import FALLBACK_HTTP_STATUSES, MODEL_FALLBACKS, resolve_model

load_dotenv(Path(__file__).with_name(".env"))


def generate(
    provider=None, model=None, messages=None, max_tokens=constants.DEFAULT_MAX_TOKENS
):
    """Generate a reply using a model alias or an explicit provider and model ID."""
    if not isinstance(model, str) or not model.strip():
        raise LLMGatewayError("A model alias or model ID is required.")
    if messages is None:
        raise LLMGatewayError("Messages are required.")

    fallback_alias = None
    if provider is None:
        fallback_alias = MODEL_FALLBACKS.get(model)
        provider, model = resolve_model(model)
    else:
        provider = provider.strip().lower()

    try:
        return _generate_for_provider(provider, model, messages, max_tokens)
    except ProviderHTTPError as exc:
        if fallback_alias is None or exc.status_code not in FALLBACK_HTTP_STATUSES:
            raise
        primary_error = exc

    provider, model = resolve_model(fallback_alias)
    try:
        return _generate_for_provider(provider, model, messages, max_tokens)
    except LLMGatewayError as exc:
        raise LLMGatewayError(
            f"Primary request failed: {primary_error} Fallback failed: {exc}"
        ) from exc


def _generate_for_provider(provider, model, messages, max_tokens):
    """Dispatch one attempt and identify the provider and model in the reply."""
    if provider == constants.ANTHROPIC:
        text = anthropic.generate_text(model, messages, max_tokens)
    elif provider == constants.OPENAI:
        text = openai.generate_text(model, messages, max_tokens)
    elif provider == constants.GEMINI:
        text = gemini.generate_text(model, messages, max_tokens)
    else:
        raise LLMGatewayError("Unsupported provider.")

    return {"provider": provider, "model": model, "text": text}
