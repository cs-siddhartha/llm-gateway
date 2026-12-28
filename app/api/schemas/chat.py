"""Request models for gateway chat."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app import constants


class ChatMessage(BaseModel):
    """Accept the text message roles shared by the gateway providers."""

    model_config = ConfigDict(extra="forbid", strict=True)

    role: Literal["system", "user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    """Validate HTTP input before passing it to the gateway."""

    model_config = ConfigDict(extra="forbid", strict=True)

    model: str = Field(min_length=1)
    messages: list[ChatMessage] = Field(min_length=1)
    provider: str | None = None
    max_tokens: int = Field(default=constants.DEFAULT_MAX_TOKENS, gt=0)
    fallbacks: list[str] | None = None
    cache: bool = True
    stream: bool = False
