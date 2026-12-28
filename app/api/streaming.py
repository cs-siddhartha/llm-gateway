"""Server-sent event responses for chat streams."""

import json
from collections.abc import Generator
from itertools import chain

from fastapi.responses import StreamingResponse
from starlette.types import Receive, Scope, Send

from app.api.errors import gateway_error
from app.errors import LLMGatewayError
from app.usage import ChatStreamEvent


class ChatEventResponse(StreamingResponse):
    """Start the gateway stream before headers and close it when the response ends."""

    def __init__(self, events: Generator[ChatStreamEvent]):
        self._events = events
        first_event = next(events)
        super().__init__(
            self._frames(first_event),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache"},
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Close the upstream stream even if the client disconnects."""
        try:
            await super().__call__(scope, receive, send)
        finally:
            self._events.close()

    def _frames(self, first_event: ChatStreamEvent) -> Generator[str]:
        """Serialize gateway events and report failures that occur after headers."""
        try:
            for event in chain((first_event,), self._events):
                yield _sse_frame(event["type"], event)
        except LLMGatewayError as exc:
            _, body = gateway_error(exc)
            yield _sse_frame("error", body)


def _sse_frame(name: str, data: dict) -> str:
    return f"event: {name}\ndata: {json.dumps(data)}\n\n"
