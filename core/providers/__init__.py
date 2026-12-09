"""Adapters for supported model providers."""

from collections.abc import Generator
from typing import Protocol

from core.usage import TokenUsage


class ChatProvider(Protocol):
    """Adapters normalize provider usage for complete replies and streamed deltas."""

    def generate_text(
        self, model: str, messages, max_tokens: int
    ) -> tuple[str | None, TokenUsage]: ...

    def stream_text(
        self, model: str, messages, max_tokens: int, *, usage: TokenUsage
    ) -> Generator[str]: ...
