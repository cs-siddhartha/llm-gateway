"""Translate gateway completion and error events to the OpenAI HTTP format."""

import json
from collections.abc import Iterator
from itertools import chain

from app.api.errors import gateway_error
from app.api.schemas.openai import (
    AssistantMessage,
    ChatCompletion,
    ChunkChoice,
    CompletionChoice,
    CompletionChunk,
    CompletionMetadata,
    CompletionUsage,
)
from app.errors import LLMGatewayError
from app.usage import ChatReply, ChatStreamEvent, TokenUsage

_PROMPT_TOKEN_FIELDS = (
    "input_tokens",
    "cached_input_tokens",
    "cache_write_5m_tokens",
    "cache_write_30m_tokens",
    "cache_write_1h_tokens",
    "tool_input_tokens",
)

_ERROR_TYPES = {
    400: "invalid_request_error",
    401: "authentication_error",
    429: "rate_limit_error",
}


def completion_response(
    reply: ChatReply, *, completion_id: str, created: int
) -> ChatCompletion:
    """Wrap a buffered gateway reply with the served model and aggregate usage."""
    return ChatCompletion(
        id=completion_id,
        created=created,
        model=reply["model"],
        choices=[CompletionChoice(message=AssistantMessage(content=reply["text"]))],
        usage=_completion_usage(reply["usage"]),
    )


def completion_frames(
    events: Iterator[ChatStreamEvent],
    *,
    completion_id: str,
    created: int,
    include_usage: bool,
) -> Iterator[str]:
    """Emit a stable completion identity, assistant deltas, and terminal SSE frames."""
    first = next(events)
    metadata = CompletionMetadata(
        id=completion_id, created=created, model=first["model"]
    )
    yield _chunk(metadata, [ChunkChoice(delta={"role": "assistant"})], include_usage)
    try:
        for event in chain((first,), events):
            if event["type"] == "done":
                yield from _finish_frames(metadata, event.get("usage"), include_usage)
                return
            yield _chunk(
                metadata,
                [ChunkChoice(delta={"content": event["text"]})],
                include_usage,
            )
    except LLMGatewayError as exc:
        _, body = completion_error(exc)
        yield f"data: {json.dumps(body)}\n\n"


def _finish_frames(
    metadata: CompletionMetadata, usage: TokenUsage | None, include_usage: bool
) -> Iterator[str]:
    """Send the final choice, optional usage, and completion marker in that order."""
    yield _chunk(metadata, [ChunkChoice(delta={}, finish_reason="stop")], include_usage)
    if include_usage:
        yield _chunk(metadata, [], include_usage, _completion_usage(usage))
    yield "data: [DONE]\n\n"


def _chunk(
    metadata: CompletionMetadata,
    choices: list[ChunkChoice],
    include_usage: bool,
    usage: CompletionUsage | None = None,
) -> str:
    """Serialize the chunk as data-only SSE, omitting usage when unrequested."""
    chunk = CompletionChunk(**metadata.model_dump(), choices=choices, usage=usage)
    return f"data: {chunk.model_dump_json(exclude=None if include_usage else {'usage'})}\n\n"


def _completion_usage(usage: TokenUsage | None) -> CompletionUsage | None:
    """Recombine disjoint gateway token categories into OpenAI totals."""
    if usage is None:
        return None
    prompt_tokens = sum(usage.get(field, 0) for field in _PROMPT_TOKEN_FIELDS)
    completion_tokens = usage.get("output_tokens", 0) + usage.get("reasoning_tokens", 0)
    return CompletionUsage(
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=prompt_tokens + completion_tokens,
    )


def completion_error(
    exc: LLMGatewayError,
) -> tuple[int, dict[str, dict[str, str | None]]]:
    """Preserve gateway status and error codes in the OpenAI error envelope."""
    status, body = gateway_error(exc)
    error = body["error"]
    return status, error_payload(status, error["message"], error["code"])


def error_payload(
    status: int, message: str, code: str, *, param: str | None = None
) -> dict[str, dict[str, str | None]]:
    """Build the error body used for JSON responses and interrupted streams."""
    return {
        "error": {
            "message": message,
            "type": _ERROR_TYPES.get(status, "api_error"),
            "param": param,
            "code": code,
        }
    }
