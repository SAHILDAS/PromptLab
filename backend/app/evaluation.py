from asyncio import gather
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

import anyio
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from .json_schema import validate_text, validator_for
from .models import EvaluationRecord
from .schemas import GenerateRequest, MessageInput, ModelSelection
from .service import GenerationPlan, GenerationService, InvalidGeneration
from .structured import schema_instructions, with_schema

DATASET_PATH = (
    Path(__file__).resolve().parents[2] / "datasets" / "promptlab-mini-v1.json"
)


class BenchmarkCase(BaseModel):
    id: str
    title: str
    category: str
    prompt: str
    expected: str | None = None
    keywords: list[str] = Field(default_factory=list)
    schema_definition: dict | None = Field(default=None, alias="schema")


class Dataset(BaseModel):
    id: str
    title: str
    cases: list[BenchmarkCase]


class EvaluationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    selections: Annotated[list[ModelSelection], Field(min_length=1, max_length=2)]
    allow_external: bool = False


class Check(BaseModel):
    name: Literal["exact_match", "keywords", "schema"]
    passed: bool
    detail: str


def score(case: BenchmarkCase, response: str, succeeded: bool) -> list[Check]:
    checks = []
    if case.expected is not None:
        checks.append(
            Check(
                name="exact_match",
                passed=succeeded and response.strip() == case.expected,
                detail=f"Expected: {case.expected}",
            )
        )
    if case.keywords:
        missing = [
            keyword
            for keyword in case.keywords
            if keyword.casefold() not in response.casefold()
        ]
        checks.append(
            Check(
                name="keywords",
                passed=succeeded and not missing,
                detail=f"Missing: {', '.join(missing)}"
                if missing
                else "All required keywords appear.",
            )
        )
    if case.schema_definition is not None:
        validation = validate_text(validator_for(case.schema_definition), response)
        checks.append(
            Check(
                name="schema",
                passed=succeeded and validation.valid,
                detail="Schema passed."
                if validation.valid
                else validation.issues[0].message,
            )
        )
    return checks


def _mean(values: list) -> float | None:
    return sum(values) / len(values) if values else None


def _summarize(results: list[dict]) -> dict:
    checks = [check for row in results for check in row["checks"]]
    return {
        "cases": len(results),
        "passed": sum(row["passed"] for row in results),
        "failed_requests": sum(row["status"] != "succeeded" for row in results),
        "metrics": {
            name: {
                "passed": sum(check.passed for check in checks if check.name == name),
                "total": sum(check.name == name for check in checks),
            }
            for name in ("exact_match", "keywords", "schema")
        },
        "mean_duration_ms": _mean([row["duration_ms"] for row in results]),
        "mean_total_tokens": _mean(
            [row["total_tokens"] for row in results if row["total_tokens"] is not None]
        ),
    }


def build_router(
    generation: GenerationService, sessions: sessionmaker[Session]
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/evaluations")
    dataset = Dataset.model_validate_json(DATASET_PATH.read_text())
    benchmark_slot = anyio.CapacityLimiter(1)

    def save_result(result: dict) -> dict:
        created = datetime.now(UTC)
        with sessions() as session:
            record = EvaluationRecord(
                dataset_id=dataset.id, created_at=created, result=result
            )
            session.add(record)
            session.commit()
            return {"id": record.id, "created_at": created.isoformat(), **result}

    @router.get("/dataset")
    def get_dataset() -> dict:
        return {
            "id": dataset.id,
            "title": dataset.title,
            "cases": len(dataset.cases),
            "categories": sorted({case.category for case in dataset.cases}),
        }

    @router.get("")
    def list_evaluations(limit: Annotated[int, Query(ge=1, le=50)] = 20) -> list[dict]:
        query = (
            select(EvaluationRecord)
            .order_by(EvaluationRecord.created_at.desc())
            .limit(limit)
        )
        with sessions() as session:
            return [
                {
                    "id": row.id,
                    "created_at": row.created_at.replace(tzinfo=UTC).isoformat(),
                    "dataset_id": row.dataset_id,
                    "models": [group["model"] for group in row.result["groups"]],
                }
                for row in session.scalars(query)
            ]

    @router.get("/{evaluation_id}")
    def get_evaluation(evaluation_id: UUID) -> dict:
        with sessions() as session:
            record = session.get(EvaluationRecord, str(evaluation_id))
            if record is None:
                raise HTTPException(404, "Evaluation not found.")
            return {
                "id": record.id,
                "created_at": record.created_at.replace(tzinfo=UTC).isoformat(),
                **record.result,
            }

    async def run_case(case: BenchmarkCase, plan: GenerationPlan) -> dict:
        experiment = await generation.collect(plan)
        run = experiment.runs[0]
        checks = score(case, run.response or "", run.status == "succeeded")
        return {
            "case_id": case.id,
            "title": case.title,
            "category": case.category,
            "prompt": case.prompt,
            "response": run.response,
            "status": run.status,
            "error": run.error,
            "checks": checks,
            "passed": run.status == "succeeded"
            and all(check.passed for check in checks),
            "duration_ms": run.duration_ms,
            "total_tokens": run.total_tokens,
            "usage_source": run.usage_source,
            "experiment_id": experiment.id,
        }

    def plan_case(case: BenchmarkCase, selection: ModelSelection) -> GenerationPlan:
        messages = [MessageInput(role="user", content=case.prompt)]
        if case.schema_definition is not None:
            messages.insert(0, schema_instructions(case.schema_definition))
        plan = generation.prepare(
            GenerateRequest(
                name=f"Benchmark · {case.title}",
                messages=messages,
                **selection.model_dump(),
            )
        )
        if case.schema_definition is not None:
            plan, _ = with_schema(plan, case.schema_definition)
        return plan

    async def run_group(selection: ModelSelection, plans: list[GenerationPlan]) -> dict:
        # Run cases sequentially per configuration to avoid benchmarking our own queue.
        results = [
            await run_case(case, plan)
            for case, plan in zip(dataset.cases, plans, strict=True)
        ]
        summary = _summarize(results)
        for row in results:
            row["checks"] = [check.model_dump() for check in row["checks"]]
        return {
            "provider": selection.provider,
            "model": selection.model,
            "parameters": plans[0].parameters,
            "simulated": plans[0].model.simulated,
            "summary": summary,
            "cases": results,
        }

    @router.post("/run", status_code=201)
    async def start_evaluation(payload: EvaluationRequest) -> dict:
        if (
            any(selection.provider == "openai" for selection in payload.selections)
            and not payload.allow_external
        ):
            raise HTTPException(
                422, "Confirm external API usage before running the benchmark."
            )
        try:
            plans = [
                [plan_case(case, selection) for case in dataset.cases]
                for selection in payload.selections
            ]
        except InvalidGeneration as error:
            raise HTTPException(422, str(error)) from None
        try:
            benchmark_slot.acquire_nowait()
        except anyio.WouldBlock:
            raise HTTPException(409, "A benchmark is already running.") from None
        try:
            groups = await gather(
                *(
                    run_group(selection, group)
                    for selection, group in zip(payload.selections, plans, strict=True)
                ),
                return_exceptions=True,
            )
            for group in groups:
                if isinstance(group, BaseException):
                    raise group
            return await anyio.to_thread.run_sync(
                save_result, {"dataset_id": dataset.id, "groups": groups}
            )
        finally:
            benchmark_slot.release()

    return router
