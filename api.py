import json
import os
import re
from collections.abc import Generator
from hmac import compare_digest
from itertools import chain
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, SecretStr

import constants
import llm_gateway
from core.budget import usage_today
from core.errors import (
    InvalidChatRequest,
    LLMGatewayError,
    ProviderSettingsError,
    SpendLimitExceeded,
    UsageStoreError,
)
from core.providers.settings import (
    ProviderSettings,
    list_provider_settings,
    remove_key,
    save_key,
)
from core.usage import ChatReply, ChatStreamEvent

_gateway_router = APIRouter()
_bearer = HTTPBearer(auto_error=False)


async def _require_gateway_token(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> None:
    """Require the configured secret before handling chat or usage requests."""
    env = request.scope.get("env")
    expected = (
        os.getenv("GATEWAY_AUTH_TOKEN", "")
        if env is None
        else getattr(env, "GATEWAY_AUTH_TOKEN", "")
    )
    if (
        not expected.strip()
        or credentials is None
        or not compare_digest(credentials.credentials.encode(), expected.encode())
    ):
        raise HTTPException(
            status_code=401,
            detail="A valid gateway bearer token is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )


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


async def _invalid_body(_request: Request, exc: RequestValidationError) -> JSONResponse:
    """Describe the first validation error without returning the submitted content."""
    error = exc.errors()[0]
    field = ".".join(map(str, error["loc"]))
    message = f"{field}: {error['msg']}"
    return JSONResponse(_error_body("invalid_request", message), status_code=400)


_ERROR_RESPONSES = {
    InvalidChatRequest: (400, "invalid_request"),
    SpendLimitExceeded: (429, "spend_limit_exceeded"),
    UsageStoreError: (503, "usage_unavailable"),
    ProviderSettingsError: (503, "provider_settings_unavailable"),
}


def _gateway_error(exc: LLMGatewayError) -> tuple[int, dict]:
    """Use the same transport codes before headers and inside SSE error events."""
    status, code = next(
        (
            response
            for kind, response in _ERROR_RESPONSES.items()
            if isinstance(exc, kind)
        ),
        (502, "upstream_error"),
    )
    return status, _error_body(code, str(exc))


async def _gateway_failure(_request: Request, exc: LLMGatewayError) -> JSONResponse:
    """Translate gateway failures at the HTTP boundary for every endpoint."""
    status, body = _gateway_error(exc)
    return JSONResponse(body, status_code=status)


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
        except LLMGatewayError as exc:
            _, body = _gateway_error(exc)
            yield _sse_frame("error", body)


def _sse_frame(name: str, data: dict) -> str:
    return f"event: {name}\ndata: {json.dumps(data)}\n\n"


@_gateway_router.post(
    "/chat",
    dependencies=[Depends(_require_gateway_token)],
    response_model=ChatReply,
    responses={
        200: {"content": {"text/event-stream": {}}},
        "4XX": {"description": "Invalid chat requests return HTTP 400."},
        401: {"description": "A valid gateway bearer token is required."},
        429: {"description": "Daily gateway spend limit reached."},
        502: {"description": "Upstream request failed."},
        503: {"description": "Usage accounting or provider settings are unavailable."},
    },
)
def chat(
    request: ChatRequest,
) -> ChatReply | StreamingResponse | JSONResponse:
    """Send a chat request through the gateway and translate its result to HTTP."""
    result = llm_gateway.chat(**request.model_dump())
    if isinstance(result, dict):
        return result
    return ChatEventResponse(result)


@_gateway_router.get(
    "/usage",
    dependencies=[Depends(_require_gateway_token)],
    responses={
        401: {"description": "A valid gateway bearer token is required."},
        503: {"description": "Usage accounting is unavailable."},
    },
)
def get_usage() -> dict:
    """Return the shared UTC day's usage and budget."""
    return usage_today()


_provider_settings_router = APIRouter(
    prefix="/api/providers",
    dependencies=[Depends(_require_gateway_token)],
    responses={
        401: {"description": "A valid gateway bearer token is required."},
        503: {"description": "Provider settings are unavailable."},
    },
)
ProviderId = Literal["openai", "anthropic", "gemini"]


class ProviderKey(BaseModel):
    """Accept a credential for storage without including it in responses."""

    model_config = ConfigDict(extra="forbid", strict=True)

    api_key: SecretStr = Field(min_length=1, max_length=512)


@_provider_settings_router.get("")
def list_providers(response: Response) -> list[ProviderSettings]:
    """Return the current routes and the source of each credential."""
    response.headers["Cache-Control"] = "no-store"
    return list_provider_settings()


@_provider_settings_router.put("/{provider}/key", status_code=204)
def set_provider_key(provider: ProviderId, body: ProviderKey) -> None:
    """Save an API key that subsequent gateway requests can use."""
    key = body.api_key.get_secret_value().strip()
    if not re.fullmatch(r"[!-~]+", key):
        raise InvalidChatRequest("Enter an API key without whitespace.")
    save_key(provider, key)


@_provider_settings_router.delete("/{provider}/key", status_code=204)
def clear_provider_key(provider: ProviderId) -> None:
    """Clear the saved override and let the environment key take effect."""
    remove_key(provider)


def _create_gateway_api() -> FastAPI:
    """Share inference routes and exception handling between API deployments."""
    gateway = FastAPI(
        title="AI Gateway",
        exception_handlers={
            RequestValidationError: _invalid_body,
            LLMGatewayError: _gateway_failure,
        },
    )
    gateway.include_router(_gateway_router)
    return gateway


def _create_backend_api() -> FastAPI:
    """Configure the standalone FastAPI backend and its browser clients."""
    gateway = _create_gateway_api()
    gateway.include_router(_provider_settings_router)
    origins = ["http://127.0.0.1:3000", "http://localhost:3000"]
    if origin := os.getenv("GATEWAY_DASHBOARD_ORIGIN", "").strip().rstrip("/"):
        origins.append(origin)
    gateway.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
    return gateway


app = _create_backend_api()
worker_app = _create_gateway_api()
