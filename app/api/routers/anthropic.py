"""Anthropic Messages routes backed by the shared text gateway."""

from functools import partial
from uuid import uuid4

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app import constants
from app.api.dependencies import require_anthropic_key
from app.api.native_routes import NativeRoute
from app.api.responses.anthropic import error_payload, message_frames, message_response
from app.api.schemas.anthropic import Message, MessageRequest
from app.api.streaming import ChatEventResponse
from app.services.chat import gateway


class AnthropicRoute(NativeRoute):
    """Format request and gateway errors for the Anthropic SDK."""

    error_payload = staticmethod(error_payload)


router = APIRouter(
    prefix="/v1",
    route_class=AnthropicRoute,
    dependencies=[Depends(require_anthropic_key)],
)


@router.post(
    "/messages",
    response_model=Message,
    responses={200: {"content": {"text/event-stream": {}}}},
)
def create_message(request: MessageRequest) -> Message | StreamingResponse:
    """Serve Anthropic text messages using the shared budgets and usage ledger."""
    result = gateway.chat(
        provider=None if request.model == constants.ANTHROPIC else constants.ANTHROPIC,
        model=request.model,
        messages=request.gateway_messages(),
        max_tokens=request.max_tokens,
        stream=request.stream,
    )
    message_id = f"msg_{uuid4().hex}"
    if isinstance(result, dict):
        return message_response(result, message_id=message_id)
    return ChatEventResponse(
        result, frames=partial(message_frames, message_id=message_id)
    )
