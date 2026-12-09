"""Adapters for supported model providers."""

from collections.abc import Generator
from typing import Protocol

import constants
from core.errors import InvalidChatRequest
from core.providers import anthropic, gemini, openai
from core.usage import TokenUsage


class ChatProvider(Protocol):
    """Adapters normalize provider usage for complete replies and streamed deltas."""

    def generate_text(
        self, model: str, messages, max_tokens: int
    ) -> tuple[str | None, TokenUsage]: ...

    def stream_text(
        self, model: str, messages, max_tokens: int, *, usage: TokenUsage
    ) -> Generator[str]: ...


_PROVIDERS: dict[str, ChatProvider] = {
    constants.ANTHROPIC: anthropic,
    constants.OPENAI: openai,
    constants.GEMINI: gemini,
}


def get_provider(provider: str) -> ChatProvider:
    """Keep registration and lookup together so orchestration only sees the contract."""
    try:
        return _PROVIDERS[provider]
    except KeyError as exc:
        raise InvalidChatRequest("Unsupported provider.") from exc
