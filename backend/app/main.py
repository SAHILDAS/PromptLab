from asyncio import gather
from collections.abc import Iterator
from contextlib import asynccontextmanager
from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import analytics, evaluation, repository, service, structured
from .config import Settings
from .db import build_engine
from .live_providers import configured_registry
from .providers import Model, ProviderRegistry
from .schemas import (
    CompareRequest,
    ExperimentPage,
    ExperimentRead,
    GenerateRequest,
    RunRead,
    RunReview,
)
from .security import BrowserOriginMiddleware
from .sse import GenerationStream, frames
from .templates import build_router


def create_app(
    settings: Settings | None = None, registry: ProviderRegistry | None = None
) -> FastAPI:
    settings = settings or Settings.from_env()
    registry = registry or configured_registry(settings)
    engine = build_engine(settings.database_url)
    sessions = sessionmaker(engine, expire_on_commit=False)
    generation = service.GenerationService(settings, registry, sessions)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(title="PromptLab", lifespan=lifespan)
    app.add_middleware(
        BrowserOriginMiddleware, frontend_origin=settings.frontend_origin
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type"],
    )

    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=list(settings.allowed_hosts)
    )

    def open_session() -> Iterator[Session]:
        with sessions() as session:
            yield session

    app.include_router(build_router(open_session))
    app.include_router(structured.build_router(generation, settings))
    app.include_router(evaluation.build_router(generation, sessions))

    @app.exception_handler(SQLAlchemyError)
    async def database_error(
        _request: Request, _error: SQLAlchemyError
    ) -> JSONResponse:
        return JSONResponse({"detail": "Database operation failed."}, status_code=503)

    @app.exception_handler(RequestValidationError)
    async def request_error(
        _request: Request, error: RequestValidationError
    ) -> JSONResponse:
        issues = [
            {"loc": issue["loc"], "msg": issue["msg"], "type": issue["type"]}
            for issue in error.errors()
        ]
        return JSONResponse({"detail": issues}, status_code=422)

    @app.get("/api/v1/health")
    def health(session: Annotated[Session, Depends(open_session)]) -> dict[str, str]:
        session.execute(text("SELECT 1 FROM experiments LIMIT 1"))
        return {"status": "ok"}

    @app.get("/api/v1/providers")
    def providers() -> list[str]:
        return registry.ids()

    @app.get("/api/v1/providers/{provider_id}/models")
    def models(provider_id: str) -> tuple[Model, ...]:
        try:
            return registry.get(provider_id).models()
        except KeyError:
            raise HTTPException(status_code=404, detail="Unknown provider.") from None

    def prepare(payload: GenerateRequest) -> service.GenerationPlan:
        try:
            return generation.prepare(payload)
        except service.InvalidGeneration as error:
            raise HTTPException(status_code=422, detail=str(error)) from None

    @app.post("/api/v1/generate", status_code=201)
    async def generate(payload: GenerateRequest) -> ExperimentRead:
        return await generation.collect(prepare(payload))

    @app.post("/api/v1/compare", status_code=201)
    async def compare(payload: CompareRequest) -> list[ExperimentRead]:
        left, right = [prepare(item) for item in payload.generations()]
        return list(await gather(generation.collect(left), generation.collect(right)))

    @app.get("/api/v1/analytics/summary")
    def analytics_summary(session: Annotated[Session, Depends(open_session)]) -> dict:
        return analytics.usage_summary(session)

    @app.post(
        "/api/v1/generate/stream",
        status_code=200,
        response_class=GenerationStream,
        responses={200: {"content": {"text/event-stream": {}}}},
    )
    async def stream_generation(payload: GenerateRequest) -> GenerationStream:
        return GenerationStream(frames(generation.events(prepare(payload))))

    @app.get("/api/v1/experiments")
    def list_experiments(
        session: Annotated[Session, Depends(open_session)],
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
        offset: Annotated[int, Query(ge=0)] = 0,
        q: Annotated[str, Query(max_length=120)] = "",
        provider: Annotated[str, Query(max_length=64)] = "",
        model: Annotated[str, Query(max_length=120)] = "",
    ) -> ExperimentPage:
        items, total = repository.list_page(session, limit, offset, q, provider, model)
        return ExperimentPage(
            items=[ExperimentRead.model_validate(item) for item in items],
            total=total,
            limit=limit,
            offset=offset,
        )

    @app.get("/api/v1/experiments/{experiment_id}")
    def get_experiment(
        experiment_id: UUID, session: Annotated[Session, Depends(open_session)]
    ) -> ExperimentRead:
        experiment = repository.get(session, str(experiment_id))
        if experiment is None:
            raise HTTPException(status_code=404, detail="Experiment not found.")
        return ExperimentRead.model_validate(experiment)

    @app.patch("/api/v1/experiments/{experiment_id}/runs/{run_id}")
    def review_run(
        experiment_id: UUID,
        run_id: int,
        review: RunReview,
        session: Annotated[Session, Depends(open_session)],
    ) -> RunRead:
        experiment = repository.get(session, str(experiment_id))
        run = (
            next((run for run in experiment.runs if run.id == run_id), None)
            if experiment
            else None
        )
        if run is None:
            raise HTTPException(404, "Run not found.")
        for field, value in review.model_dump(exclude_unset=True).items():
            setattr(run, field, value)
        session.commit()
        return RunRead.model_validate(run)

    @app.delete("/api/v1/experiments/{experiment_id}", status_code=204)
    def delete_experiment(
        experiment_id: UUID, session: Annotated[Session, Depends(open_session)]
    ) -> Response:
        experiment = repository.get(session, str(experiment_id))
        if experiment is None:
            raise HTTPException(status_code=404, detail="Experiment not found.")
        repository.delete(session, experiment)
        return Response(status_code=204)

    return app


app = create_app()
