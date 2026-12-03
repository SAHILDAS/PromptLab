"""Validate simulated model output with Pydantic and bounded correction."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class SentimentResult(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    label: Literal["positive", "negative", "mixed"]
    confidence: float = Field(ge=0, le=1)


def validate_with_correction(
    simulated_replies: list[str], max_corrections: int
) -> SentimentResult | None:
    for attempt, reply in enumerate(simulated_replies[: max_corrections + 1], start=1):
        try:
            result = SentimentResult.model_validate_json(reply)
        except ValidationError as error:
            for issue in error.errors(include_input=False, include_url=False):
                field = ".".join(map(str, issue["loc"])) or "response"
                print(f"Attempt {attempt}: {field}: {issue['msg']}")
        else:
            print(f"Attempt {attempt}: valid {result.model_dump_json()}")
            return result
    print("Correction budget exhausted.")
    return None


def main() -> None:
    print("Simulated model output")
    replies = [
        '{"label":"mixed"}',
        '{"label":"mixed","confidence":"high"}',
        '{"label":"mixed","confidence":0.75}',
    ]
    validate_with_correction(replies, max_corrections=2)


if __name__ == "__main__":
    main()
