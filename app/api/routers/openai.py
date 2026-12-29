"""OpenAI-compatible Chat Completions routes backed by the shared gateway."""

from collections.abc import Awaitable, Callable
from functools import partial
from time import time
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.routing import APIRoute

from app import constants
from app.api.dependencies import require_gateway_token
from app.api.errors import validation_error_detail
from app.api.responses.openai import (
    completion_error,
    completion_frames,
    completion_response,
    error_payload,
)
from app.api.schemas.openai import ChatCompletion, ChatCompletionRequest
from app.api.streaming import ChatEventResponse
from app.errors import LLMGatewayError
from app.services.chat import gateway


class OpenAIRoute(APIRoute):
    """Return OpenAI-shaped errors for this router's requests and dependencies."""

    def get_route_handler(self) -> Callable[[Request], Awaitable[Response]]:
        """Wrap FastAPI's handler while preserving auth response headers."""
        handle = super().get_route_handler()

        async def handle_with_openai_errors(request: Request) -> Response:
            """Format failures before streaming starts."""
            try:
                return await handle(request)
            except RequestValidationError as exc:
                field, message = validation_error_detail(exc)
                param = field.removeprefix("body.") if field != "body" else None
                return JSONResponse(
                    error_payload(400, message, "invalid_request", param=param),
                    status_code=400,
                )
            except HTTPException as exc:
                code = "invalid_api_key" if exc.status_code == 401 else "request_failed"
                return JSONResponse(
                    error_payload(exc.status_code, str(exc.detail), code),
                    status_code=exc.status_code,
                    headers=exc.headers,
                )
            except LLMGatewayError as exc:
                status, body = completion_error(exc)
                return JSONResponse(body, status_code=status)

        return handle_with_openai_errors


router = APIRouter(prefix="/v1", route_class=OpenAIRoute)


@router.post(
    "/chat/completions",
    dependencies=[Depends(require_gateway_token)],
    response_model=ChatCompletion,
    responses={
        200: {"content": {"text/event-stream": {}}},
        "4XX": {"description": "Client errors use the OpenAI error format."},
        400: {"description": "Invalid chat completion request."},
        401: {"description": "A valid gateway bearer token is required."},
        429: {"description": "Daily gateway spend limit reached."},
        502: {"description": "Upstream request failed."},
        503: {"description": "Usage accounting or provider settings are unavailable."},
    },
)
def create_completion(
    request: ChatCompletionRequest,
) -> ChatCompletion | StreamingResponse:
    """Serve text chat through the existing provider routing and usage accounting."""
    provider, separator, model = request.model.partition("/")
    completion_id = f"chatcmpl-{uuid4().hex}"
    created = int(time())
    result = gateway.chat(
        provider=provider if separator else None,
        model=model if separator else request.model,
        messages=[
            message.to_gateway_message().model_dump() for message in request.messages
        ],
        max_tokens=request.max_completion_tokens
        or request.max_tokens
        or constants.DEFAULT_MAX_TOKENS,
        stream=request.stream,
    )
    if isinstance(result, dict):
        return completion_response(result, completion_id=completion_id, created=created)
    options = request.stream_options
    return ChatEventResponse(
        result,
        frames=partial(
            completion_frames,
            completion_id=completion_id,
            created=created,
            include_usage=options.include_usage if options is not None else False,
        ),
    )
