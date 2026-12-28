"""Validated settings for the standalone backend and Cloudflare Worker."""

from contextvars import ContextVar
from functools import cache
from pathlib import Path
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    StringConstraints,
    field_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict

from app import constants

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROVIDER_KEYS_DB = PROJECT_ROOT / ".gateway-providers.sqlite3"
_DEFAULT_USAGE_DB = PROJECT_ROOT / ".gateway-usage.sqlite3"

PROVIDER_KEY_NAMES = {
    constants.OPENAI: "OPENAI_API_KEY",
    constants.ANTHROPIC: "ANTHROPIC_API_KEY",
    constants.GEMINI: "GEMINI_API_KEY",
}

_LOCAL_CONFIG = SettingsConfigDict(
    env_file=PROJECT_ROOT / ".env",
    env_file_encoding="utf-8",
    case_sensitive=True,
    extra="ignore",
    frozen=True,
    hide_input_in_errors=True,
)


class RuntimeSettings(BaseModel):
    """Validate settings shared by local and Cloudflare requests."""

    model_config = ConfigDict(frozen=True, hide_input_in_errors=True)

    auth_token: SecretStr | None = Field(None, validation_alias="GATEWAY_AUTH_TOKEN")
    daily_budget_usd: str | None = Field(
        None, validation_alias="GATEWAY_DAILY_BUDGET_USD"
    )
    usage_db: Path | None = Field(None, validation_alias="GATEWAY_USAGE_DB")
    openai_api_key: SecretStr | None = Field(
        None, validation_alias=PROVIDER_KEY_NAMES[constants.OPENAI]
    )
    anthropic_api_key: SecretStr | None = Field(
        None, validation_alias=PROVIDER_KEY_NAMES[constants.ANTHROPIC]
    )
    gemini_api_key: SecretStr | None = Field(
        None, validation_alias=PROVIDER_KEY_NAMES[constants.GEMINI]
    )

    @field_validator("usage_db", mode="before")
    @classmethod
    def default_blank_usage_path(cls, value: object) -> object:
        """Treat a blank value in the environment template as an unset path."""
        return None if value == "" else value


class LocalSettings(BaseSettings, RuntimeSettings):
    """Read standalone API settings from the process environment and .env."""

    model_config = _LOCAL_CONFIG

    dashboard_origin: str = Field("", validation_alias="GATEWAY_DASHBOARD_ORIGIN")


class ListenerSettings(BaseSettings):
    """Require a valid bind address only when starting the standalone server."""

    model_config = _LOCAL_CONFIG

    host: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)] = (
        Field(validation_alias="GATEWAY_HOST")
    )
    port: int = Field(ge=0, le=65535, validation_alias="GATEWAY_PORT")


worker_settings: ContextVar[RuntimeSettings | None] = ContextVar(
    "worker_settings", default=None
)


@cache
def local_settings() -> LocalSettings:
    """Read local settings once for the lifetime of the backend process."""
    return LocalSettings()


def _runtime_settings() -> RuntimeSettings:
    """Use the current Worker request's settings when running on Cloudflare."""
    settings = worker_settings.get()
    return local_settings() if settings is None else settings


def dashboard_origin() -> str:
    """Return the frontend origin allowed to call the standalone API."""
    return local_settings().dashboard_origin.strip().rstrip("/")


def gateway_auth_token() -> str:
    """Unwrap the bearer secret for request authentication."""
    token = _runtime_settings().auth_token
    return token.get_secret_value() if token is not None else ""


def daily_budget_setting() -> str:
    """Return the amount to be converted to nanodollars by accounting."""
    return (_runtime_settings().daily_budget_usd or "").strip()


def usage_db_path() -> Path:
    """Resolve the configured usage ledger path or the local default."""
    return _runtime_settings().usage_db or _DEFAULT_USAGE_DB


def provider_api_key(provider: str) -> str | None:
    """Unwrap the configured provider key at the point of use."""
    settings = _runtime_settings()
    key = {
        constants.OPENAI: settings.openai_api_key,
        constants.ANTHROPIC: settings.anthropic_api_key,
        constants.GEMINI: settings.gemini_api_key,
    }[provider]
    return key.get_secret_value() if key is not None else None
