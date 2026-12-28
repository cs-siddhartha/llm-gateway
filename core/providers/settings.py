"""Provider credentials for the local gateway and Cloudflare Worker."""

import os
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Literal, TypedDict

import constants
from core.errors import ProviderSettingsError
from core.router import MODEL_ROUTES

KEY_NAMES = {
    constants.OPENAI: "OPENAI_API_KEY",
    constants.ANTHROPIC: "ANTHROPIC_API_KEY",
    constants.GEMINI: "GEMINI_API_KEY",
}
_ENDPOINTS = {
    constants.OPENAI: constants.OPENAI_URL,
    constants.ANTHROPIC: constants.ANTHROPIC_URL,
    constants.GEMINI: constants.GEMINI_INTERACTIONS_URL,
}

_PATH = Path(__file__).resolve().parents[2] / ".gateway-providers.sqlite3"
worker_provider_keys: ContextVar[dict[str, str | None] | None] = ContextVar(
    "worker_provider_keys", default=None
)


class ProviderSettings(TypedDict):
    """Describe the provider route and credential source available to the dashboard."""

    id: str
    alias: str
    model: str
    endpoint: str
    timeout: int
    key_name: str
    key_source: Literal["saved", "environment"] | None


@contextmanager
def _database() -> Iterator[sqlite3.Connection]:
    """Restrict the local credential file to its owner and commit each update."""
    try:
        descriptor = os.open(_PATH, os.O_CREAT | os.O_RDWR, 0o600)
        try:
            os.fchmod(descriptor, 0o600)
        finally:
            os.close(descriptor)
        with closing(sqlite3.connect(_PATH)) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS provider_keys (
                    provider TEXT PRIMARY KEY,
                    api_key TEXT NOT NULL
                )
                """)
            yield db
    except (OSError, sqlite3.Error) as exc:
        raise ProviderSettingsError("Provider settings are unavailable.") from exc


def list_provider_settings() -> list[ProviderSettings]:
    """Report the configured routes and credential sources without exposing keys."""
    return [
        {
            "id": provider,
            "alias": alias,
            "model": model,
            "endpoint": _ENDPOINTS[provider],
            "timeout": constants.DEFAULT_TIMEOUT,
            "key_name": KEY_NAMES[provider],
            "key_source": _key_source(provider),
        }
        for alias, (provider, model) in MODEL_ROUTES.items()
    ]


def _key_source(provider: str) -> Literal["saved", "environment"] | None:
    """Report the credential source without returning the credential itself."""
    if _saved_key(provider):
        return "saved"
    if os.getenv(KEY_NAMES[provider]):
        return "environment"
    return None


def get_api_key(provider: str) -> str | None:
    """Use Worker bindings in Cloudflare and saved or environment keys locally."""
    keys = worker_provider_keys.get()
    if keys is not None:
        return keys[provider]
    return _saved_key(provider) or os.getenv(KEY_NAMES[provider])


def _saved_key(provider: str) -> str | None:
    """Read the local override, if present, on each upstream attempt."""
    if not _PATH.exists():
        return None
    with _database() as db:
        row = db.execute(
            "SELECT api_key FROM provider_keys WHERE provider = ?", (provider,)
        ).fetchone()
    return row[0] if row else None


def save_key(provider: str, api_key: str) -> None:
    """Replace the local override in a single SQLite write."""
    with _database() as db:
        db.execute(
            """
            INSERT INTO provider_keys (provider, api_key) VALUES (?, ?)
            ON CONFLICT (provider) DO UPDATE SET api_key = excluded.api_key
            """,
            (provider, api_key),
        )


def remove_key(provider: str) -> None:
    """Remove the local override so the environment key can take effect."""
    with _database() as db:
        db.execute("DELETE FROM provider_keys WHERE provider = ?", (provider,))
