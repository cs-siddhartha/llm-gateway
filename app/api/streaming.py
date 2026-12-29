"""Server-sent event responses for chat streams."""

import json
from collections.abc import Callable, Generator, Iterable, Iterator
from itertools import chain

from fastapi.responses import StreamingResponse
from starlette.types import Receive, Scope, Send

from app.api.errors import gateway_error
from app.errors import LLMGatewayError
from app.usage import ChatStreamEvent


def _gateway_frames(events: Iterator[ChatStreamEvent]) -> Iterator[str]:
    """Serialize native chat events and report failures after headers."""
    try:
        for event in events:
            yield sse_frame(event, name=event["type"])
    except LLMGatewayError as exc:
        _, body = gateway_error(exc)
        yield sse_frame(body, name="error")


class ChatEventResponse(StreamingResponse):
    """Start the gateway stream before headers and close it when the response ends."""

    def __init__(
        self,
        events: Generator[ChatStreamEvent],
        *,
        frames: Callable[[Iterator[ChatStreamEvent]], Iterable[str]] = _gateway_frames,
    ):
        self._events = events
        first_event = next(events)
        super().__init__(
            frames(chain((first_event,), events)),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache"},
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Close the upstream stream even if the client disconnects."""
        try:
            await super().__call__(scope, receive, send)
        finally:
            self._events.close()


def sse_frame(data: dict, *, name: str | None = None) -> str:
    """Encode a JSON SSE frame, optionally with a named event."""
    event = f"event: {name}\n" if name is not None else ""
    return f"{event}data: {json.dumps(data)}\n\n"
