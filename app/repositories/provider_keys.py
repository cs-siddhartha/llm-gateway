"""SQLite persistence for API keys saved by the local operator."""

import os
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager

from app.config import PROVIDER_KEYS_DB
from app.errors import ProviderSettingsError


@contextmanager
def _database() -> Iterator[sqlite3.Connection]:
    """Restrict the local credential file to its owner and commit each update."""
    try:
        descriptor = os.open(PROVIDER_KEYS_DB, os.O_CREAT | os.O_RDWR, 0o600)
        try:
            os.fchmod(descriptor, 0o600)
        finally:
            os.close(descriptor)
        with closing(sqlite3.connect(PROVIDER_KEYS_DB)) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS provider_keys (
                    provider TEXT PRIMARY KEY,
                    api_key TEXT NOT NULL
                )
                """)
            yield db
    except (OSError, sqlite3.Error) as exc:
        raise ProviderSettingsError("Provider settings are unavailable.") from exc


def get_saved_key(provider: str) -> str | None:
    """Read the local override, if present, on each upstream attempt."""
    if not PROVIDER_KEYS_DB.exists():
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
