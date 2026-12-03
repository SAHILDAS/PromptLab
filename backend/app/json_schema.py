import json
from math import isfinite
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import SchemaError
from pydantic import BaseModel
from referencing import Registry
from referencing.exceptions import Unresolvable


class InvalidSchema(ValueError):
    pass


class ValidationIssue(BaseModel):
    path: str
    keyword: str
    message: str


class ValidationResult(BaseModel):
    valid: bool
    document: Any = None
    issues: list[ValidationIssue]


def _reject_constant(_value: str) -> None:
    raise ValueError("Non-finite numbers are invalid JSON.")


def _finite_float(value: str) -> float:
    result = float(value)
    if not isfinite(result):
        raise ValueError("JSON number is outside the supported finite range.")
    return result


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate object keys are invalid for this validator.")
        result[key] = value
    return result


def _check_references(schema: Any) -> None:
    if isinstance(schema, dict):
        for key, value in schema.items():
            if key in {"$ref", "$dynamicRef"} and (
                not isinstance(value, str) or not value.startswith("#")
            ):
                raise InvalidSchema(
                    "Schema references must target fragments in the same document."
                )
            if (
                key == "$schema"
                and value != "https://json-schema.org/draft/2020-12/schema"
            ):
                raise InvalidSchema("Use the JSON Schema Draft 2020-12 dialect.")
            _check_references(value)
    elif isinstance(schema, list):
        for item in schema:
            _check_references(item)


def validator_for(schema: dict) -> Draft202012Validator:
    try:
        if len(json.dumps(schema, ensure_ascii=False, allow_nan=False)) > 6000:
            raise InvalidSchema("The JSON Schema exceeds 6,000 characters.")
        _check_references(schema)
        Draft202012Validator.check_schema(schema)
    except InvalidSchema:
        raise
    except SchemaError as error:
        raise InvalidSchema(f"Invalid JSON Schema: {error.message[:240]}") from None
    except (ValueError, TypeError, RecursionError):
        raise InvalidSchema(
            "The JSON Schema is invalid or too deeply nested."
        ) from None
    return Draft202012Validator(
        schema, registry=Registry(), format_checker=FormatChecker()
    )


def validate_text(validator: Draft202012Validator, text: str) -> ValidationResult:
    try:
        if len(text) > 64_000:
            raise ValueError("JSON exceeds the validation size limit.")
        document = json.loads(
            text,
            parse_constant=_reject_constant,
            parse_float=_finite_float,
            object_pairs_hook=_unique_keys,
        )
        json.dumps(document, ensure_ascii=False).encode("utf-8")
    except (ValueError, RecursionError) as error:
        return ValidationResult(
            valid=False,
            issues=[
                ValidationIssue(
                    path="$",
                    keyword="json",
                    message=f"Invalid JSON: {str(error)[:180]}",
                )
            ],
        )

    issues = []
    try:
        for error in validator.iter_errors(document):
            path = "$" + "".join(
                f"[{part}]" if isinstance(part, int) else f"[{json.dumps(part)}]"
                for part in error.absolute_path
            )
            issues.append(
                ValidationIssue(
                    path=path, keyword=str(error.validator), message=error.message[:320]
                )
            )
            if len(issues) == 20:
                break
    except (Unresolvable, RecursionError):
        issues.append(
            ValidationIssue(
                path="$",
                keyword="reference",
                message="A schema reference could not be resolved safely.",
            )
        )
    return ValidationResult(valid=not issues, document=document, issues=issues)
