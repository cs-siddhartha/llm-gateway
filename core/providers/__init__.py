"""Adapters for supported model providers."""

from collections.abc import Generator
from typing import Protocol


class ChatProvider(Protocol):
    """Adapters supply complete text or a closeable iterator of text deltas."""

    def generate_text(self, model: str, messages, max_tokens: int) -> str | None: ...

    def stream_text(self, model: str, messages, max_tokens: int) -> Generator[str]: ...
