"""Translate gateway replies to Gemini GenerateContent responses and events."""

from collections.abc import Iterator

from app.api.errors import gateway_error
from app.api.schemas.gemini import (
    Candidate,
    Content,
    GenerateContentResponse,
    TextPart,
    UsageMetadata,
)
from app.api.streaming import sse_frame
from app.errors import LLMGatewayError
from app.usage import ChatReply, ChatStreamEvent, TokenUsage

_ERROR_STATUSES = {
    400: "INVALID_ARGUMENT",
    401: "UNAUTHENTICATED",
    429: "RESOURCE_EXHAUSTED",
    503: "UNAVAILABLE",
}


def error_payload(status: int, message: str) -> dict:
    """Build the Google API error object for HTTP errors and SSE."""
    return {
        "error": {
            "code": status,
            "status": _ERROR_STATUSES.get(status, "INTERNAL"),
            "message": message,
        }
    }


def content_response(reply: ChatReply) -> GenerateContentResponse:
    """Wrap the final assistant text in a Gemini candidate."""
    return _response(
        reply["model"], reply["text"], finished=True, tokens=reply["usage"]
    )


def content_frames(events: Iterator[ChatStreamEvent]) -> Iterator[str]:
    """Send data-only SSE chunks with the finish reason and usage at the end."""
    try:
        for event in events:
            finished = event["type"] == "done"
            response = _response(
                event["model"],
                None if finished else event["text"],
                finished=finished,
                tokens=event.get("usage"),
            )
            yield sse_frame(response.model_dump(by_alias=True, exclude_none=True))
    except LLMGatewayError as exc:
        status, body = gateway_error(exc)
        yield sse_frame(error_payload(status, body["error"]["message"]))


def _response(
    model: str, text: str | None, *, finished: bool, tokens: TokenUsage | None
) -> GenerateContentResponse:
    """Build a response whose terminal-only chunk can omit the content object."""
    candidate = Candidate(
        content=Content(role="model", parts=[TextPart(text=text)])
        if text is not None
        else None,
        finish_reason="STOP" if finished else None,
    )
    return GenerateContentResponse(
        model_version=model,
        candidates=[candidate],
        usage_metadata=_usage_metadata(tokens),
    )


def _usage_metadata(tokens: TokenUsage | None) -> UsageMetadata | None:
    """Restore Gemini's inclusive input total and preserve reported token categories."""
    if not tokens:
        return None
    cached = tokens.get("cached_input_tokens")
    thoughts = tokens.get("reasoning_tokens")
    tool_input = tokens.get("tool_input_tokens")
    prompt = tokens.get("input_tokens", 0) + (cached or 0)
    output = tokens.get("output_tokens", 0)
    return UsageMetadata(
        prompt_token_count=prompt,
        candidates_token_count=output,
        total_token_count=prompt + output + (thoughts or 0) + (tool_input or 0),
        cached_content_token_count=cached,
        thoughts_token_count=thoughts,
        tool_use_prompt_token_count=tool_input,
    )
