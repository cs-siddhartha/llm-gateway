"""Chat inference endpoints."""

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.api.dependencies import require_gateway_token
from app.api.schemas.chat import ChatRequest
from app.api.streaming import ChatEventResponse
from app.services.chat import gateway
from app.usage import ChatReply

router = APIRouter()


@router.post(
    "/chat",
    dependencies=[Depends(require_gateway_token)],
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
) -> ChatReply | StreamingResponse:
    """Send a chat request through the gateway and translate its result to HTTP."""
    result = gateway.chat(**request.model_dump())
    if isinstance(result, dict):
        return result
    return ChatEventResponse(result)
