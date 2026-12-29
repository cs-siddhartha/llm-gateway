"""Text request and response schemas for Gemini GenerateContent."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app import constants
from app.api.schemas.chat import ChatMessage


class TextPart(BaseModel):
    """Accept the text variant of Gemini content parts."""

    model_config = ConfigDict(extra="forbid", strict=True)

    text: str


class Content(BaseModel):
    """Represent a Gemini text turn or system instruction."""

    model_config = ConfigDict(extra="forbid", strict=True)

    role: Literal["user", "model"] = "user"
    parts: list[TextPart] = Field(min_length=1)

    def text(self) -> str:
        """Flatten the text parts for the shared gateway message format."""
        return "".join(part.text for part in self.parts)


class GenerationConfig(BaseModel):
    """Accept the output token limit and the supported single candidate."""

    model_config = ConfigDict(extra="forbid", strict=True)

    max_output_tokens: int = Field(
        default=constants.DEFAULT_MAX_TOKENS, alias="maxOutputTokens", gt=0
    )
    candidate_count: Literal[1] = Field(default=1, alias="candidateCount")


class GenerateContentRequest(BaseModel):
    """Validate the supported subset of Gemini's content generation request."""

    model_config = ConfigDict(extra="forbid", strict=True)

    contents: list[Content] = Field(min_length=1)
    system_instruction: Content | None = Field(default=None, alias="systemInstruction")
    generation_config: GenerationConfig = Field(
        default_factory=GenerationConfig, alias="generationConfig"
    )

    def gateway_messages(self) -> list[dict[str, str]]:
        """Prepend the system instruction and normalize Gemini's model role."""
        messages = [
            ChatMessage(
                role="assistant" if content.role == "model" else "user",
                content=content.text(),
            )
            for content in self.contents
        ]
        if self.system_instruction is not None:
            messages.insert(
                0, ChatMessage(role="system", content=self.system_instruction.text())
            )
        return [message.model_dump() for message in messages]


class UsageMetadata(BaseModel):
    """Report Gemini's inclusive prompt total and its output and cache breakdown."""

    prompt_token_count: int = Field(serialization_alias="promptTokenCount")
    candidates_token_count: int = Field(serialization_alias="candidatesTokenCount")
    total_token_count: int = Field(serialization_alias="totalTokenCount")
    cached_content_token_count: int | None = Field(
        default=None, serialization_alias="cachedContentTokenCount"
    )
    thoughts_token_count: int | None = Field(
        default=None, serialization_alias="thoughtsTokenCount"
    )
    tool_use_prompt_token_count: int | None = Field(
        default=None, serialization_alias="toolUsePromptTokenCount"
    )


class Candidate(BaseModel):
    """Represent the single text candidate, including a terminal reason when known."""

    index: Literal[0] = 0
    content: Content | None = None
    finish_reason: Literal["STOP"] | None = Field(
        default=None, serialization_alias="finishReason"
    )


class GenerateContentResponse(BaseModel):
    """Represent a buffered GenerateContent reply or a streaming chunk."""

    candidates: list[Candidate]
    model_version: str = Field(serialization_alias="modelVersion")
    usage_metadata: UsageMetadata | None = Field(
        default=None, serialization_alias="usageMetadata"
    )
