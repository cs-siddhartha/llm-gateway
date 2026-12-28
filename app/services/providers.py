"""Resolve provider credentials and report which settings are in effect."""

from typing import Literal

from pydantic import BaseModel

from app import constants
from app.config import PROVIDER_KEY_NAMES, provider_api_key, worker_settings
from app.repositories.provider_keys import get_saved_key
from app.services.chat.routing import MODEL_ROUTES

_ENDPOINTS = {
    constants.OPENAI: constants.OPENAI_URL,
    constants.ANTHROPIC: constants.ANTHROPIC_URL,
    constants.GEMINI: constants.GEMINI_INTERACTIONS_URL,
}


class ProviderSettings(BaseModel):
    """Describe the provider route and credential source available to the dashboard."""

    id: str
    alias: str
    model: str
    endpoint: str
    timeout: int
    key_name: str
    key_source: Literal["saved", "environment"] | None


def list_provider_settings() -> list[ProviderSettings]:
    """Report the configured routes and credential sources without exposing keys."""
    return [
        ProviderSettings(
            id=provider,
            alias=alias,
            model=model,
            endpoint=_ENDPOINTS[provider],
            timeout=constants.DEFAULT_TIMEOUT,
            key_name=PROVIDER_KEY_NAMES[provider],
            key_source=_key_source(provider),
        )
        for alias, (provider, model) in MODEL_ROUTES.items()
    ]


def _key_source(provider: str) -> Literal["saved", "environment"] | None:
    """Report the credential source without returning the credential itself."""
    if get_saved_key(provider):
        return "saved"
    if provider_api_key(provider):
        return "environment"
    return None


def get_api_key(provider: str) -> str | None:
    """Use Worker bindings in Cloudflare and saved or environment keys locally."""
    if worker_settings.get() is not None:
        return provider_api_key(provider)
    return get_saved_key(provider) or provider_api_key(provider)
