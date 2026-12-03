import asyncio
from collections.abc import AsyncGenerator
from contextlib import aclosing
from dataclasses import dataclass
from datetime import UTC, datetime
from time import perf_counter

import anyio
from sqlalchemy.orm import Session, sessionmaker

from . import repository
from .config import Settings
from .models import Experiment, Message, Run
from .pricing import estimate
from .providers import (
    Model,
    Provider,
    ProviderError,
    ProviderRegistry,
    TextDelta,
    Usage,
)
from .schemas import ExperimentRead, GenerateRequest, ParamValue


class InvalidGeneration(ValueError):
    pass


@dataclass(frozen=True)
class GenerationPlan:
    request: GenerateRequest
    provider: Provider
    model: Model
    parameters: dict[str, ParamValue]
    json_schema: dict | None = None


class GenerationService:
    def __init__(
        self,
        settings: Settings,
        registry: ProviderRegistry,
        sessions: sessionmaker[Session],
    ):
        self._settings = settings
        self._registry = registry
        self._sessions = sessions
        self._slots = anyio.CapacityLimiter(settings.max_concurrent_generations)

    def prepare(self, request: GenerateRequest) -> GenerationPlan:
        try:
            provider = self._registry.get(request.provider)
        except KeyError:
            raise InvalidGeneration("Unknown provider.") from None
        model = next(
            (model for model in provider.models() if model.id == request.model), None
        )
        if model is None:
            raise InvalidGeneration("Unknown model for the selected provider.")

        overrides = request.parameters.model_dump(exclude_none=True)
        unsupported = sorted(overrides.keys() - model.parameter_defaults.keys())
        if unsupported:
            raise InvalidGeneration(
                f"Unsupported parameters: {', '.join(unsupported)}."
            )
        return GenerationPlan(
            request, provider, model, model.parameter_defaults | overrides
        )

    async def collect(self, plan: GenerationPlan) -> ExperimentRead:
        async with aclosing(self.events(plan)) as events:
            async for event in events:
                if isinstance(event, ExperimentRead):
                    return event
        raise RuntimeError("Generation did not produce an experiment.")

    def _save(self, experiment: Experiment) -> ExperimentRead:
        with self._sessions() as session:
            return ExperimentRead.model_validate(repository.save(session, experiment))

    async def events(
        self, plan: GenerationPlan
    ) -> AsyncGenerator[TextDelta | ExperimentRead, None]:
        request = plan.request
        created = datetime.now(UTC)
        started = perf_counter()
        deadline = anyio.current_time() + self._settings.generation_timeout
        first_text_ms = None
        chunks: list[str] = []
        usage = Usage()
        status, error = "succeeded", None
        acquired = False
        stream = None

        try:
            with anyio.fail_at(deadline):
                await self._slots.acquire()
            acquired = True
            stream = plan.provider.stream(
                plan.model.id,
                request.messages,
                plan.parameters,
                **(
                    {"json_schema": plan.json_schema}
                    if plan.json_schema is not None
                    else {}
                ),
            )
            while True:
                with anyio.fail_at(deadline):
                    event = await anext(stream, None)
                if event is None:
                    break
                if isinstance(event, Usage):
                    usage = event
                elif event.text:
                    if first_text_ms is None and not plan.model.simulated:
                        first_text_ms = (perf_counter() - started) * 1000
                    chunks.append(event.text)
                    yield event
        except TimeoutError:
            status = "failed"
            error = ProviderError("timeout", "Generation exceeded the request timeout.")
        except ProviderError as failure:
            status, error = "failed", failure
        except (asyncio.CancelledError, GeneratorExit):
            status = "cancelled"
            error = ProviderError("cancelled", "The client disconnected.")
            raise
        except Exception:
            status = "failed"
            error = ProviderError()
            raise
        finally:
            with anyio.CancelScope(shield=True):
                try:
                    if stream is not None:
                        await stream.aclose()
                finally:
                    if acquired:
                        self._slots.release()
                cost, cost_source = estimate(
                    usage,
                    self._settings.pricing.get(f"{request.provider}/{plan.model.id}"),
                )
                experiment = Experiment(
                    name=request.name,
                    created_at=created,
                    messages=[
                        Message(
                            position=position,
                            role=message.role,
                            content=message.content,
                        )
                        for position, message in enumerate(request.messages)
                    ],
                    runs=[
                        Run(
                            provider=request.provider,
                            model=plan.model.id,
                            parameters=plan.parameters,
                            status=status,
                            response="".join(chunks)
                            if chunks or status == "succeeded"
                            else None,
                            input_tokens=usage.input_tokens,
                            output_tokens=usage.output_tokens,
                            usage_source=usage.source,
                            duration_ms=(perf_counter() - started) * 1000,
                            first_text_ms=first_text_ms,
                            estimated_cost_usd=cost,
                            cost_source=cost_source,
                            error=error.public_message if error else None,
                            error_code=error.code if error else None,
                        )
                    ],
                )
                saved = await anyio.to_thread.run_sync(self._save, experiment)
        yield saved
