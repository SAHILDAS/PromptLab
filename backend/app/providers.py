import json
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from typing import Literal, Protocol

from .mock_json import sample_value
from .schemas import MessageInput, ParamValue


@dataclass(frozen=True)
class Model:
    id: str
    name: str
    simulated: bool
    parameter_defaults: dict[str, ParamValue]
    structured_output: Literal["schema", "json_object"] | None = None


@dataclass(frozen=True)
class Usage:
    input_tokens: int | None = None
    output_tokens: int | None = None
    source: str | None = None
    billing: str | None = None


@dataclass(frozen=True)
class TextDelta:
    text: str


class ProviderError(Exception):
    """A generation failure with a stable code and a public-safe message."""

    def __init__(
        self,
        code: str = "provider_failure",
        message: str = "Provider generation failed.",
    ):
        super().__init__(message)
        self.code = code
        self.public_message = message


class Provider(Protocol):
    def models(self) -> tuple[Model, ...]: ...

    def stream(
        self,
        model: str,
        messages: list[MessageInput],
        parameters: dict[str, ParamValue],
        *,
        json_schema: dict | None = None,
    ) -> AsyncGenerator[TextDelta | Usage, None]: ...


class MockProvider:
    def models(self) -> tuple[Model, ...]:
        return (
            Model("mock-echo", "Mock Echo", True, {"max_output_tokens": 128}, "schema"),
        )

    async def stream(
        self,
        model: str,
        messages: list[MessageInput],
        parameters: dict[str, ParamValue],
        *,
        json_schema: dict | None = None,
    ) -> AsyncGenerator[TextDelta | Usage, None]:
        last_message = next(
            message.content for message in reversed(messages) if message.role == "user"
        )
        if json_schema is not None:
            response = json.dumps(
                sample_value(json_schema), ensure_ascii=False, separators=(",", ":")
            )
            # Approximate byte-based budget for a synthetic fixture, including truncation.
            limit = int(parameters["max_output_tokens"]) * 4
            output = response.encode()[:limit].decode(errors="ignore")
            yield TextDelta(output)
            yield Usage(
                sum(len(message.content.split()) for message in messages),
                (len(output.encode()) + 3) // 4,
                "simulated",
                "simulated",
            )
            return
        words = f"Simulated response: {last_message}".split()
        limit = int(parameters["max_output_tokens"])
        selected_words = words[:limit]
        for index, word in enumerate(selected_words):
            yield TextDelta(f" {word}" if index else word)
        yield Usage(
            input_tokens=sum(len(message.content.split()) for message in messages),
            output_tokens=len(selected_words),
            source="simulated",
            billing="simulated",
        )


class ProviderRegistry:
    def __init__(self, providers: dict[str, Provider]):
        self._providers = providers.copy()

    def ids(self) -> list[str]:
        return sorted(self._providers)

    def get(self, provider_id: str) -> Provider:
        return self._providers[provider_id]
