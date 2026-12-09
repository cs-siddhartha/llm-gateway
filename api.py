import json
from collections.abc import Generator
from itertools import chain
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

import constants
import llm_gateway
from core.budget import usage_today
from core.errors import (
    InvalidChatRequest,
    LLMGatewayError,
    SpendLimitExceeded,
    UsageStoreError,
)
from core.streaming import ChatStreamEvent
from core.usage import ChatReply

app = FastAPI(title="AI Gateway")


class ChatMessage(BaseModel):
    """Accept the text message roles shared by the gateway providers."""

    model_config = ConfigDict(extra="forbid", strict=True)

    role: Literal["system", "user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    """Validate HTTP input before passing it to the gateway."""

    model_config = ConfigDict(extra="forbid", strict=True)

    model: str = Field(min_length=1)
    messages: list[ChatMessage] = Field(min_length=1)
    provider: str | None = None
    max_tokens: int = Field(default=constants.DEFAULT_MAX_TOKENS, gt=0)
    fallbacks: list[str] | None = None
    cache: bool = True
    stream: bool = False


def _error_body(code: str, message: str) -> dict[str, dict[str, str]]:
    return {"error": {"code": code, "message": message}}


@app.exception_handler(RequestValidationError)
async def _invalid_body(_request: Request, exc: RequestValidationError) -> JSONResponse:
    """Describe the first validation error without returning the submitted content."""
    error = exc.errors()[0]
    field = ".".join(map(str, error["loc"]))
    message = f"{field}: {error['msg']}"
    return JSONResponse(_error_body("invalid_request", message), status_code=400)


@app.exception_handler(SpendLimitExceeded)
async def _spend_limit(_request: Request, exc: SpendLimitExceeded) -> JSONResponse:
    """Expose gateway budget rejections separately from upstream rate limits."""
    return JSONResponse(_error_body("spend_limit_exceeded", str(exc)), status_code=429)


@app.exception_handler(UsageStoreError)
async def _usage_unavailable(_request: Request, exc: UsageStoreError) -> JSONResponse:
    """Report that the usage ledger or its configuration is unavailable."""
    return JSONResponse(_error_body("usage_unavailable", str(exc)), status_code=503)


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

    async def __call__(self, scope, receive, send) -> None:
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
        except UsageStoreError as exc:
            yield _sse_frame("error", _error_body("usage_unavailable", str(exc)))
        except LLMGatewayError as exc:
            yield _sse_frame("error", _error_body("upstream_error", str(exc)))


def _sse_frame(name: str, data: dict) -> str:
    return f"event: {name}\ndata: {json.dumps(data)}\n\n"


@app.post(
    "/chat",
    response_model=ChatReply,
    responses={
        200: {"content": {"text/event-stream": {}}},
        "4XX": {"description": "Invalid chat requests return HTTP 400."},
        429: {"description": "Daily gateway spend limit reached."},
        502: {"description": "Upstream request failed."},
        503: {"description": "Usage accounting is unavailable."},
    },
)
def chat(
    request: ChatRequest,
) -> ChatReply | StreamingResponse | JSONResponse:
    """Send a chat request through the gateway and translate its result to HTTP."""
    try:
        result = llm_gateway.chat(**request.model_dump())
        if isinstance(result, dict):
            return result
        return ChatEventResponse(result)
    except SpendLimitExceeded, UsageStoreError:
        raise
    except InvalidChatRequest as exc:
        return JSONResponse(_error_body("invalid_request", str(exc)), status_code=400)
    except LLMGatewayError as exc:
        return JSONResponse(_error_body("upstream_error", str(exc)), status_code=502)


@app.get("/usage", responses={503: {"description": "Usage accounting is unavailable."}})
def get_usage() -> dict:
    """Return the shared UTC day's usage and budget."""
    return usage_today()
