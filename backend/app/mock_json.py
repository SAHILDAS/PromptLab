from math import ceil
from typing import Any


def sample_value(schema: dict | bool) -> Any:
    """Build a deterministic fixture for common schema constraints."""
    if not isinstance(schema, dict):
        return None
    if "const" in schema:
        return schema["const"]
    if schema.get("enum"):
        return schema["enum"][0]

    kind = schema.get("type")
    if isinstance(kind, list):
        kind = kind[0] if kind else None
    if kind == "object" or "properties" in schema:
        properties = schema.get("properties", {})
        return {
            name: sample_value(properties.get(name, True))
            for name in schema.get("required", properties)
        }
    if kind == "array":
        return [
            sample_value(schema.get("items", True))
            for _ in range(min(16, schema.get("minItems", 0)))
        ]
    if kind == "boolean":
        return False
    if kind == "null":
        return None
    if kind in {"integer", "number"}:
        value = schema.get("minimum", min(0, schema.get("maximum", 0)))
        if "exclusiveMinimum" in schema:
            value = max(value, schema["exclusiveMinimum"] + 1)
        if (
            "exclusiveMaximum" in schema
            and "minimum" not in schema
            and "exclusiveMinimum" not in schema
        ):
            value = min(value, schema["exclusiveMaximum"] - 1)
        return ceil(value) if kind == "integer" else value
    if kind == "string":
        example = {"date": "2026-01-01", "email": "sample@example.com"}.get(
            schema.get("format"), "sample"
        )
        minimum = min(schema.get("minLength", 0), 256)
        maximum = schema.get("maxLength", max(len(example), minimum))
        return example.ljust(minimum, "x")[:maximum]
    return None
