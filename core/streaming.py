from collections.abc import Callable, Generator, Sequence
from contextlib import closing
from functools import partial
from itertools import chain
from typing import Literal, TypedDict

from core.fallback import run_with_fallbacks


class ChatStreamEvent(TypedDict):
    """Public event shape shared by all chat streams."""

    type: Literal["text_delta", "done"]
    provider: str
    model: str
    text: str


def stream_with_fallbacks(
    targets: Sequence[tuple[str, str]], attempt: Callable[[str, str], Generator[str]]
) -> Generator[ChatStreamEvent]:
    """Choose a stream before exposing any text, then finish with that target."""
    provider, model, chunks, first_text = run_with_fallbacks(
        targets, partial(_start_stream, attempt=attempt)
    )
    with closing(chunks):
        for text in chain((first_text,), chunks):
            if text:
                yield {
                    "type": "text_delta",
                    "provider": provider,
                    "model": model,
                    "text": text,
                }

    yield {"type": "done", "provider": provider, "model": model, "text": ""}


def _start_stream(provider, model, *, attempt):
    """Pull the first visible text so opening failures can trigger a fallback."""
    chunks = attempt(provider, model)
    try:
        first_text = next((text for text in chunks if text), None)
    except BaseException:
        chunks.close()
        raise
    return provider, model, chunks, first_text
