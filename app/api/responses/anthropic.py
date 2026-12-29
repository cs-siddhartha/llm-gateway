"""Translate gateway replies to Anthropic Messages and streaming events."""

from collections.abc import Iterator
from itertools import chain

from app.api.errors import gateway_error
from app.api.schemas.anthropic import Message, MessageUsage, TextBlock
from app.api.streaming import sse_frame
from app.errors import LLMGatewayError
from app.usage import ChatReply, ChatStreamEvent, TokenUsage

_ERROR_TYPES = {
    400: "invalid_request_error",
    401: "authentication_error",
    429: "rate_limit_error",
    503: "overloaded_error",
}
_CACHE_WRITES = (
    "cache_write_5m_tokens",
    "cache_write_30m_tokens",
    "cache_write_1h_tokens",
)


def error_payload(status: int, message: str) -> dict:
    """Build the Messages API error object for JSON responses and SSE."""
    return {
        "type": "error",
        "error": {"type": _ERROR_TYPES.get(status, "api_error"), "message": message},
    }


def message_response(reply: ChatReply, *, message_id: str) -> Message:
    """Wrap an assistant reply in the Messages API response format."""
    return Message(
        id=message_id,
        model=reply["model"],
        content=[TextBlock(text=reply["text"])] if reply["text"] is not None else [],
        stop_reason="end_turn",
        usage=_message_usage(reply["usage"]),
    )


def message_frames(
    events: Iterator[ChatStreamEvent], *, message_id: str
) -> Iterator[str]:
    """Send a Messages snapshot followed by the text block and final usage."""
    first = next(events)
    opening = Message(
        id=message_id,
        model=first["model"],
        content=[],
        stop_reason=None,
        usage=_message_usage(None),
    )
    yield _event("message_start", message=opening.model_dump())
    try:
        yield from _content_frames(chain((first,), events))
    except LLMGatewayError as exc:
        status, body = gateway_error(exc)
        yield sse_frame(error_payload(status, body["error"]["message"]), name="error")


def _content_frames(events: Iterator[ChatStreamEvent]) -> Iterator[str]:
    """Emit one text block when there is text, then finish the message."""
    started = False
    for event in events:
        if event["type"] == "done":
            if started:
                yield _event("content_block_stop", index=0)
            yield _event(
                "message_delta",
                delta={"stop_reason": "end_turn", "stop_sequence": None},
                usage=_message_usage(event.get("usage")).model_dump(exclude_none=True),
            )
            yield _event("message_stop")
            return
        if not started:
            yield _event(
                "content_block_start",
                index=0,
                content_block={"type": "text", "text": ""},
            )
            started = True
        yield _event(
            "content_block_delta",
            index=0,
            delta={"type": "text_delta", "text": event["text"]},
        )


def _event(name: str, **payload: object) -> str:
    """Use the same event name in the SSE header and its JSON payload."""
    return sse_frame({"type": name, **payload}, name=name)


def _message_usage(tokens: TokenUsage | None) -> MessageUsage:
    """Recombine cache writes and supply Anthropic's required token fields."""
    tokens = tokens or {}
    cache_writes = [tokens[field] for field in _CACHE_WRITES if field in tokens]
    return MessageUsage(
        input_tokens=tokens.get("input_tokens", 0),
        output_tokens=tokens.get("output_tokens", 0),
        cache_read_input_tokens=tokens.get("cached_input_tokens"),
        cache_creation_input_tokens=sum(cache_writes) if cache_writes else None,
    )
