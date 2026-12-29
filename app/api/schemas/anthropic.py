"""Text request and response schemas for Anthropic Messages."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.api.schemas.chat import ChatMessage


class TextBlock(BaseModel):
    """Represent the text variant of Anthropic's content blocks."""

    model_config = ConfigDict(extra="forbid", strict=True)

    type: Literal["text"] = "text"
    text: str


type TextContent = str | Annotated[list[TextBlock], Field(min_length=1)]


def _text(content: TextContent) -> str:
    """Flatten text blocks for the shared gateway message format."""
    return (
        content
        if isinstance(content, str)
        else "".join(block.text for block in content)
    )


class MessageParam(BaseModel):
    """Validate one text turn in a Messages request."""

    model_config = ConfigDict(extra="forbid", strict=True)

    role: Literal["user", "assistant"]
    content: TextContent


class MessageRequest(BaseModel):
    """Validate the supported subset of Anthropic's Messages API."""

    model_config = ConfigDict(extra="forbid", strict=True)

    model: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    messages: list[MessageParam] = Field(min_length=1)
    max_tokens: int = Field(gt=0)
    system: TextContent | None = None
    stream: bool = False

    def gateway_messages(self) -> list[dict[str, str]]:
        """Prepend the optional system prompt to the conversation."""
        messages = [
            ChatMessage(role=message.role, content=_text(message.content))
            for message in self.messages
        ]
        if self.system is not None:
            messages.insert(0, ChatMessage(role="system", content=_text(self.system)))
        return [message.model_dump() for message in messages]


class MessageUsage(BaseModel):
    """Report Anthropic's separate counts for uncached input, cache, and output."""

    input_tokens: int
    output_tokens: int
    cache_creation_input_tokens: int | None = None
    cache_read_input_tokens: int | None = None


class Message(BaseModel):
    """Represent a buffered response or the opening streaming snapshot."""

    id: str
    model: str
    type: Literal["message"] = "message"
    role: Literal["assistant"] = "assistant"
    content: list[TextBlock]
    stop_reason: Literal["end_turn"] | None
    stop_sequence: None = None
    usage: MessageUsage
