from collections.abc import Callable, Generator, Sequence
from contextlib import closing
from functools import partial
from itertools import chain
from typing import Literal, NotRequired, TypedDict

from core.fallback import run_with_fallbacks
from core.usage import TokenUsage


class ChatStreamEvent(TypedDict):
    """Public event shape shared by all chat streams."""

    type: Literal["text_delta", "done"]
    provider: str
    model: str
    text: str
    usage: NotRequired[TokenUsage | None]
    cost_usd: NotRequired[float | None]
    cache_hit: NotRequired[bool]


def stream_with_fallbacks(
    targets: Sequence[tuple[str, str]],
    attempt: Callable[[str, str], Generator[ChatStreamEvent]],
) -> Generator[ChatStreamEvent]:
    """Choose a stream before exposing any event, then finish with that target."""
    events, first_event = run_with_fallbacks(
        targets, partial(_start_stream, attempt=attempt)
    )
    with closing(events):
        yield from chain((first_event,), events)


def _start_stream(provider, model, *, attempt):
    """Pull the first client event so opening failures can trigger a fallback."""
    events = attempt(provider, model)
    try:
        first_event = next(events)
    except BaseException:
        events.close()
        raise
    return events, first_event
