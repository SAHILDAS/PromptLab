import json
from dataclasses import replace
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .config import Settings
from .json_schema import InvalidSchema, ValidationResult, validate_text, validator_for
from .schemas import (
    ExperimentRead,
    GenerateRequest,
    Identifier,
    MessageInput,
    ModelSelection,
)
from .service import GenerationPlan, GenerationService, InvalidGeneration


class ValidateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    json_schema: dict
    response: str = Field(max_length=64_000)


class StructuredRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    selection: ModelSelection
    json_schema: dict
    prompt: str = Field(min_length=1, max_length=8000)
    name: Identifier = "Structured output"
    correction_retries: int = Field(default=0, ge=0, le=3)
    prefer_native: bool = True


class StructuredAttempt(BaseModel):
    experiment: ExperimentRead
    validation: ValidationResult | None


class StructuredResult(BaseModel):
    mode: Literal["schema", "json_object", "prompt"]
    attempts: list[StructuredAttempt]


def schema_instructions(schema: dict) -> MessageInput:
    return MessageInput(
        role="system",
        content="Return a single JSON value with no Markdown fences. Conform to this JSON Schema:\n"
        + json.dumps(schema, ensure_ascii=False),
    )


def with_schema(
    plan: GenerationPlan, schema: dict, prefer_native: bool = True
) -> tuple[GenerationPlan, Literal["schema", "json_object", "prompt"]]:
    mode = plan.model.structured_output if prefer_native else None
    if mode == "json_object" and schema.get("type") != "object":
        mode = None
    return (replace(plan, json_schema=schema), mode) if mode else (plan, "prompt")


def build_router(generation: GenerationService, settings: Settings) -> APIRouter:
    router = APIRouter(prefix="/api/v1/structured-output")

    @router.get("/config")
    def get_config() -> dict[str, int]:
        return {"max_correction_retries": settings.structured_retry_limit}

    @router.post("/validate")
    def validate(payload: ValidateRequest) -> ValidationResult:
        try:
            validator = validator_for(payload.json_schema)
        except InvalidSchema as error:
            raise HTTPException(422, str(error)) from None
        return validate_text(validator, payload.response)

    @router.post("", status_code=201)
    async def generate_structured(payload: StructuredRequest) -> StructuredResult:
        if payload.correction_retries > settings.structured_retry_limit:
            raise HTTPException(
                422, "Requested correction retries exceed the server limit."
            )
        if not payload.prompt.strip():
            raise HTTPException(422, "Enter a prompt.")
        try:
            validator = validator_for(payload.json_schema)
        except InvalidSchema as error:
            raise HTTPException(422, str(error)) from None

        instructions = schema_instructions(payload.json_schema)
        original = MessageInput(role="user", content=payload.prompt)
        base = GenerateRequest(
            name=payload.name,
            messages=[instructions, original],
            **payload.selection.model_dump(),
        )
        try:
            plan = generation.prepare(base)
        except InvalidGeneration as error:
            raise HTTPException(422, str(error)) from None

        plan, mode = with_schema(plan, payload.json_schema, payload.prefer_native)

        attempts = []
        for number in range(payload.correction_retries + 1):
            experiment = await generation.collect(plan)
            run = experiment.runs[0]
            result = (
                validate_text(validator, run.response or "")
                if run.status == "succeeded"
                else None
            )
            attempts.append(StructuredAttempt(experiment=experiment, validation=result))
            if result is None or result.valid or number == payload.correction_retries:
                break
            summary = "\n".join(
                f"{issue.path}: {issue.message}" for issue in result.issues
            )[:1600]
            correction = MessageInput(
                role="user",
                content=f"Regenerate the JSON for the original prompt and correct these validation errors:\n{summary}",
            )
            plan = replace(
                plan,
                request=base.model_copy(
                    update={"messages": [instructions, original, correction]}
                ),
            )
        return StructuredResult(mode=mode, attempts=attempts)

    return router
