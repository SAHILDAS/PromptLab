from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    computed_field,
    field_serializer,
    field_validator,
    model_validator,
)

Role = Literal["system", "user", "assistant"]
Identifier = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
]
ParamValue = float | int | list[str]


class MessageInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Role
    content: str = Field(min_length=1, max_length=8_000)

    @field_validator("content")
    @classmethod
    def require_text(cls, content: str) -> str:
        if not content.strip():
            raise ValueError("Message content must contain text.")
        return content


class Parameters(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    temperature: float | None = Field(default=None, ge=0, le=2)
    top_p: float | None = Field(default=None, gt=0, le=1)
    top_k: int | None = Field(default=None, ge=1, le=1000)
    max_output_tokens: int | None = Field(default=None, ge=1, le=4096)
    frequency_penalty: float | None = Field(default=None, ge=-2, le=2)
    presence_penalty: float | None = Field(default=None, ge=-2, le=2)
    stop: (
        list[Annotated[str, StringConstraints(min_length=1, max_length=128)]] | None
    ) = Field(default=None, max_length=4)


class GenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Identifier = "Untitled experiment"
    provider: Annotated[str, StringConstraints(min_length=1, max_length=64)] = "mock"
    model: Identifier = "mock-echo"
    messages: list[MessageInput] = Field(min_length=1, max_length=20)
    parameters: Parameters = Field(default_factory=Parameters)

    @model_validator(mode="after")
    def validate_conversation(self):
        if not any(message.role == "user" for message in self.messages):
            raise ValueError("At least one user message is required.")
        if sum(len(message.content) for message in self.messages) > 32_000:
            raise ValueError("The conversation exceeds the 32,000-character limit.")
        return self


class MessageRead(MessageInput):
    model_config = ConfigDict(from_attributes=True)


class RunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    provider: str
    model: str
    parameters: dict[str, ParamValue]
    status: Literal["succeeded", "failed", "cancelled"]
    response: str | None
    input_tokens: int | None
    output_tokens: int | None
    usage_source: str | None
    duration_ms: float
    first_text_ms: float | None
    estimated_cost_usd: Decimal | None
    cost_source: str | None
    error_code: str | None
    error: str | None
    rating: int | None
    notes: str | None

    @field_serializer("estimated_cost_usd", when_used="json")
    def format_cost(self, cost: Decimal | None) -> str | None:
        return format(cost, ".12f") if cost is not None else None

    @computed_field
    @property
    def total_tokens(self) -> int | None:
        if self.input_tokens is None or self.output_tokens is None:
            return None
        return self.input_tokens + self.output_tokens


class ExperimentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    created_at: datetime
    messages: list[MessageRead]
    runs: list[RunRead]

    @field_validator("created_at")
    @classmethod
    def use_utc(cls, value: datetime) -> datetime:
        return (
            value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
        )


class ExperimentPage(BaseModel):
    items: list[ExperimentRead]
    limit: int
    offset: int
    total: int


class RunReview(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rating: int | None = Field(default=None, ge=1, le=5)
    notes: str | None = Field(default=None, max_length=2000)


class ModelSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    model: Identifier
    parameters: Parameters = Field(default_factory=Parameters)


class CompareRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Identifier = "Model comparison"
    messages: list[MessageInput] = Field(min_length=1, max_length=20)
    selections: tuple[ModelSelection, ModelSelection]

    def generations(self) -> list[GenerateRequest]:
        return [
            GenerateRequest(
                name=self.name,
                messages=self.messages,
                **selection.model_dump(),
            )
            for selection in self.selections
        ]

    @model_validator(mode="after")
    def validate_conversation(self):
        self.generations()
        return self
