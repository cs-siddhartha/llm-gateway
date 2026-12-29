"""Pydantic schemas for text-only OpenAI Chat Completions."""

from typing import Annotated, Literal, Self, TypedDict

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.api.schemas.chat import ChatMessage


class TextPart(BaseModel):
    """Accept the text variant of an OpenAI message content part."""

    model_config = ConfigDict(extra="forbid", strict=True)

    type: Literal["text"]
    text: str


class OpenAIChatMessage(BaseModel):
    """Accept text and normalize developer instructions for the gateway."""

    model_config = ConfigDict(extra="forbid", strict=True)

    role: Literal["developer", "system", "user", "assistant"]
    content: str | Annotated[list[TextPart], Field(min_length=1)]

    def to_gateway_message(self) -> ChatMessage:
        """Join text parts and express developer instructions as system messages."""
        content = self.content
        return ChatMessage(
            role="system" if self.role == "developer" else self.role,
            content=content
            if isinstance(content, str)
            else "".join(part.text for part in content),
        )


class StreamOptions(BaseModel):
    """Configure whether streaming includes a final token usage chunk."""

    model_config = ConfigDict(extra="forbid", strict=True)

    include_usage: bool = False


class ChatCompletionRequest(BaseModel):
    """Validate the supported subset of the OpenAI request format."""

    model_config = ConfigDict(extra="forbid", strict=True)

    model: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    messages: list[OpenAIChatMessage] = Field(min_length=1)
    max_completion_tokens: int | None = Field(None, gt=0)
    max_tokens: int | None = Field(None, gt=0)
    n: Literal[1] = 1
    stream: bool = False
    stream_options: StreamOptions | None = None

    @model_validator(mode="after")
    def validate_options(self) -> Self:
        """Reject ambiguous token limits and stream options on buffered requests."""
        if self.max_completion_tokens is not None and self.max_tokens is not None:
            raise ValueError("Use either max_completion_tokens or max_tokens.")
        if self.stream_options is not None and not self.stream:
            raise ValueError("stream_options requires stream=true.")
        return self


class CompletionUsage(BaseModel):
    """Total tokens grouped by prompt and completion."""

    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class CompletionMetadata(BaseModel):
    """ID, timestamp, and served model shared by a completion and its chunks."""

    id: str
    created: int
    model: str


class AssistantMessage(BaseModel):
    """Text returned by the single supported completion choice."""

    role: Literal["assistant"] = "assistant"
    content: str | None


class CompletionChoice(BaseModel):
    """A completed assistant choice."""

    index: Literal[0] = 0
    message: AssistantMessage
    finish_reason: Literal["stop"] = "stop"


class ChatCompletion(CompletionMetadata):
    """OpenAI-shaped buffered completion response."""

    object: Literal["chat.completion"] = "chat.completion"
    choices: list[CompletionChoice]
    usage: CompletionUsage | None


class StreamDelta(TypedDict, total=False):
    """Optional fields carried by an assistant delta."""

    role: Literal["assistant"]
    content: str


class ChunkChoice(BaseModel):
    """An incremental choice or the end of the assistant choice."""

    index: Literal[0] = 0
    delta: StreamDelta
    finish_reason: Literal["stop"] | None = None


class CompletionChunk(CompletionMetadata):
    """OpenAI-shaped streaming chunk, including usage-only chunks."""

    object: Literal["chat.completion.chunk"] = "chat.completion.chunk"
    choices: list[ChunkChoice]
    usage: CompletionUsage | None = None
