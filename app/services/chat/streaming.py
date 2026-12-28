from collections.abc import Callable, Generator, Sequence
from contextlib import closing
from functools import partial
from itertools import chain

from app.services.chat.fallback import run_with_fallbacks
from app.usage import ChatStreamEvent

__all__ = ["ChatStreamEvent", "stream_with_fallbacks"]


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
