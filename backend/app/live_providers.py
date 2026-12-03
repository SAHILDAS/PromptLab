import json
from collections.abc import AsyncGenerator

import httpx
from openai import (
    APIConnectionError,
    APIError,
    APIStatusError,
    APITimeoutError,
    AsyncOpenAI,
)

from .config import Settings
from .providers import (
    MockProvider,
    Model,
    Provider,
    ProviderError,
    ProviderRegistry,
    TextDelta,
    Usage,
)
from .schemas import MessageInput, ParamValue


def _status_error(status: int, code: str | None = None) -> ProviderError:
    if code == "context_length_exceeded":
        return ProviderError(
            "context_limit", "The conversation exceeds the model's context window."
        )
    if status in {401, 403}:
        return ProviderError(
            "authentication", "Provider credentials are invalid or lack access."
        )
    if status == 404:
        return ProviderError(
            "model_unavailable", "The configured provider or model was not found."
        )
    if status == 429:
        return ProviderError(
            "rate_limit", "The provider rate limit or quota was exceeded."
        )
    if status >= 500:
        return ProviderError(
            "provider_unavailable", "The provider is temporarily unavailable."
        )
    return ProviderError(
        "provider_rejected", "The provider rejected the generation request."
    )


def _token_count(value: object) -> int | None:
    return value if type(value) is int and value >= 0 else None


class OllamaProvider:
    def __init__(
        self,
        base_url: str,
        models: tuple[str, ...],
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self._base_url = base_url
        self._models = models
        self._transport = transport

    def models(self) -> tuple[Model, ...]:
        return tuple(
            Model(
                name,
                name,
                False,
                {
                    "max_output_tokens": 256,
                    "temperature": 0.7,
                    "top_p": 0.9,
                    "top_k": 40,
                    "stop": [],
                },
                "schema",
            )
            for name in self._models
        )

    async def stream(
        self,
        model: str,
        messages: list[MessageInput],
        parameters: dict[str, ParamValue],
        *,
        json_schema: dict | None = None,
    ) -> AsyncGenerator[TextDelta | Usage, None]:
        options = parameters.copy()
        options["num_predict"] = options.pop("max_output_tokens")
        payload = {
            "model": model,
            "messages": [message.model_dump() for message in messages],
            "options": options,
            "stream": True,
        }
        if json_schema is not None:
            payload["format"] = json_schema
        try:
            async with (
                httpx.AsyncClient(
                    base_url=self._base_url,
                    timeout=30,
                    transport=self._transport,
                    trust_env=False,
                ) as client,
                client.stream("POST", "/api/chat", json=payload) as response,
            ):
                if response.is_error:
                    raise _status_error(response.status_code)
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    chunk = json.loads(line)
                    if not isinstance(chunk, dict) or "error" in chunk:
                        raise ProviderError(
                            "provider_rejected", "Ollama returned a generation error."
                        )
                    message = chunk.get("message", {})
                    content = (
                        message.get("content") if isinstance(message, dict) else None
                    )
                    if isinstance(content, str) and content:
                        yield TextDelta(content)
                    if chunk.get("done") is True:
                        input_tokens = _token_count(chunk.get("prompt_eval_count"))
                        output_tokens = _token_count(chunk.get("eval_count"))
                        source = (
                            "provider"
                            if input_tokens is not None or output_tokens is not None
                            else None
                        )
                        yield Usage(input_tokens, output_tokens, source, "local")
                        return
        except httpx.TimeoutException:
            raise ProviderError("timeout", "Ollama timed out.") from None
        except httpx.HTTPError:
            raise ProviderError(
                "provider_unavailable", "The Ollama connection failed."
            ) from None
        except (ValueError, UnicodeError):
            raise ProviderError(
                "invalid_response", "Ollama returned invalid stream data."
            ) from None
        raise ProviderError(
            "interrupted", "Ollama disconnected before completing the response."
        )


class OpenAIProvider:
    def __init__(
        self,
        model: str,
        api_key: str,
        transport: httpx.AsyncBaseTransport | None = None,
        *,
        json_mode: bool = False,
    ):
        self._model = model
        self._api_key = api_key
        self._transport = transport
        self._json_mode = json_mode

    def models(self) -> tuple[Model, ...]:
        return (
            Model(
                self._model,
                self._model,
                False,
                {"max_output_tokens": 256},
                "json_object" if self._json_mode else None,
            ),
        )

    async def stream(
        self,
        model: str,
        messages: list[MessageInput],
        parameters: dict[str, ParamValue],
        *,
        json_schema: dict | None = None,
    ) -> AsyncGenerator[TextDelta | Usage, None]:
        if not self._api_key:
            raise ProviderError(
                "missing_api_key", "Configure an OpenAI API key on the backend."
            )
        completed = False
        usage = Usage(billing="external")
        try:
            async with AsyncOpenAI(
                api_key=self._api_key,
                base_url="https://api.openai.com/v1",
                max_retries=0,
                timeout=30,
                http_client=httpx.AsyncClient(
                    transport=self._transport, timeout=30, trust_env=False
                ),
            ) as client:
                stream = await client.chat.completions.create(
                    model=model,
                    messages=[message.model_dump() for message in messages],
                    max_completion_tokens=int(parameters["max_output_tokens"]),
                    stream=True,
                    stream_options={"include_usage": True},
                    **(
                        {"response_format": {"type": "json_object"}}
                        if json_schema is not None
                        else {}
                    ),
                )
                async with stream:
                    async for chunk in stream:
                        for choice in chunk.choices:
                            if choice.delta.content:
                                yield TextDelta(choice.delta.content)
                            if choice.finish_reason == "content_filter":
                                raise ProviderError(
                                    "content_filtered",
                                    "The provider filtered the response.",
                                )
                            if choice.finish_reason:
                                completed = True
                        if chunk.usage is not None:
                            usage = Usage(
                                _token_count(chunk.usage.prompt_tokens),
                                _token_count(chunk.usage.completion_tokens),
                                "provider",
                                "external",
                            )
        except APITimeoutError:
            raise ProviderError("timeout", "OpenAI timed out.") from None
        except APIStatusError as error:
            raise _status_error(error.status_code, error.code) from None
        except APIConnectionError:
            raise ProviderError(
                "provider_unavailable", "The OpenAI connection failed."
            ) from None
        except (APIError, ValueError, AttributeError, httpx.HTTPError):
            raise ProviderError(
                "invalid_response",
                "OpenAI returned invalid or interrupted stream data.",
            ) from None
        if not completed:
            raise ProviderError(
                "interrupted", "OpenAI disconnected before completing the response."
            )
        yield usage


def configured_registry(settings: Settings) -> ProviderRegistry:
    providers: dict[str, Provider] = {"mock": MockProvider()}
    if settings.ollama_models:
        providers["ollama"] = OllamaProvider(
            settings.ollama_url, settings.ollama_models
        )
    if settings.openai_model:
        providers["openai"] = OpenAIProvider(
            settings.openai_model, settings.openai_api_key
        )
    return ProviderRegistry(providers)
