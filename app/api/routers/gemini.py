"""Gemini GenerateContent routes backed by the shared text gateway."""

from collections.abc import Generator
from typing import Annotated

from fastapi import APIRouter, Depends, Path
from fastapi.responses import StreamingResponse

from app import constants
from app.api.dependencies import require_gemini_key
from app.api.native_routes import NativeRoute
from app.api.responses.gemini import content_frames, content_response, error_payload
from app.api.schemas.gemini import GenerateContentRequest, GenerateContentResponse
from app.api.streaming import ChatEventResponse
from app.services.chat import gateway
from app.usage import ChatReply, ChatStreamEvent


class GeminiRoute(NativeRoute):
    """Format request and gateway errors for the Google Gen AI SDK."""

    error_payload = staticmethod(error_payload)


router = APIRouter(
    prefix="/models",
    route_class=GeminiRoute,
    dependencies=[Depends(require_gemini_key)],
)

type ModelID = Annotated[str, Path(min_length=1)]


def _generate_content(
    model: str, request: GenerateContentRequest, *, stream: bool
) -> ChatReply | Generator[ChatStreamEvent]:
    """Route both Gemini methods through the same text and token limit conversion."""
    return gateway.chat(
        provider=None if model == constants.GEMINI else constants.GEMINI,
        model=model,
        messages=request.gateway_messages(),
        max_tokens=request.generation_config.max_output_tokens,
        stream=stream,
    )


@router.post("/{model}:generateContent", response_model_exclude_none=True)
def generate_content(
    model: ModelID, request: GenerateContentRequest
) -> GenerateContentResponse:
    """Return a complete Gemini text candidate."""
    result = _generate_content(model, request, stream=False)
    assert isinstance(result, dict)
    return content_response(result)


@router.post(
    "/{model}:streamGenerateContent",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}}},
)
def stream_generate_content(
    model: ModelID, request: GenerateContentRequest
) -> StreamingResponse:
    """Stream Gemini text candidates using server-sent events."""
    result = _generate_content(model, request, stream=True)
    assert not isinstance(result, dict)
    return ChatEventResponse(result, frames=content_frames)
