"""Request models for provider credential settings."""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

ProviderId = Literal["openai", "anthropic", "gemini"]


class ProviderKey(BaseModel):
    """Accept a credential for storage without including it in responses."""

    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)

    api_key: SecretStr = Field(min_length=1, max_length=512)

    @field_validator("api_key")
    @classmethod
    def validate_api_key(cls, value: SecretStr) -> SecretStr:
        """Trim pasted keys and reject characters invalid in an HTTP header."""
        key = value.get_secret_value().strip()
        if not re.fullmatch(r"[!-~]+", key):
            raise ValueError("Enter an API key without whitespace.")
        return SecretStr(key)
