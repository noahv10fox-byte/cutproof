"""Inventory validation against the bundled JSON Schema.

The runtime keeps zero dependencies, so this is a small validator for the
subset of JSON Schema that the inventory schema uses: ``$ref`` to local
definitions, ``type``, ``required``, ``properties``, ``additionalProperties``,
``items``, ``enum``, ``minimum``, ``maximum``, ``minLength``, ``minItems`` and
``maxItems``. Error paths use ``a.b`` and ``a[0].b`` form.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

SCHEMA_FILE = Path(__file__).with_name("schema") / "inventory.schema.json"


def load_schema() -> dict[str, Any]:
    """Load the packaged schema. Falls back to the repository copy."""
    candidates = [SCHEMA_FILE]
    repo_copy = Path(__file__).resolve().parents[2] / "schema" / "inventory.schema.json"
    candidates.append(repo_copy)
    for candidate in candidates:
        if candidate.is_file():
            with candidate.open(encoding="utf-8") as handle:
                return json.load(handle)
    raise FileNotFoundError("inventory.schema.json is missing")


def _typename(value: Any) -> str:
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    if value is None:
        return "null"
    return type(value).__name__


def _matches_type(value: Any, expected: str) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "null":
        return value is None
    return True


def _child(path: str, key: str) -> str:
    return f"{path}.{key}" if path else key


def _resolve(schema: dict[str, Any], root: dict[str, Any]) -> dict[str, Any]:
    ref = schema.get("$ref")
    if not isinstance(ref, str) or not ref.startswith("#/"):
        return schema
    node: Any = root
    for part in ref[2:].split("/"):
        node = node[part]
    return node if isinstance(node, dict) else {}


def validate_inventory(data: Any, schema: dict[str, Any] | None = None) -> list[dict[str, str]]:
    """Return a list of ``{"path": ..., "message": ...}`` errors (empty = valid)."""
    root = schema if schema is not None else load_schema()
    errors: list[dict[str, str]] = []
    _validate(data, root, root, "", errors)
    return errors


def _validate(
    value: Any,
    schema: dict[str, Any],
    root: dict[str, Any],
    path: str,
    errors: list[dict[str, str]],
) -> None:
    schema = _resolve(schema, root)
    if not schema:
        return

    expected = schema.get("type")
    if isinstance(expected, str) and not _matches_type(value, expected):
        errors.append(
            {
                "path": path or "<root>",
                "message": f"expected {expected}, got {_typename(value)}",
            }
        )
        return

    allowed = schema.get("enum")
    if isinstance(allowed, list) and value not in allowed:
        errors.append(
            {
                "path": path or "<root>",
                "message": f"{value!r} is not one of {allowed}",
            }
        )

    if isinstance(value, dict):
        for key in schema.get("required", []) or []:
            if key not in value:
                errors.append(
                    {
                        "path": _child(path, key) if path else key,
                        "message": "required field is missing",
                    }
                )
        properties = schema.get("properties") or {}
        if isinstance(properties, dict):
            for key, child_schema in properties.items():
                if key in value and isinstance(child_schema, dict):
                    _validate(value[key], child_schema, root, _child(path, key), errors)
        additional = schema.get("additionalProperties")
        if additional is False and isinstance(properties, dict):
            for key in value:
                if key not in properties:
                    errors.append(
                        {
                            "path": _child(path, key),
                            "message": "unknown field",
                        }
                    )

    if isinstance(value, list):
        items = schema.get("items")
        if isinstance(items, dict):
            for index, item in enumerate(value):
                _validate(item, items, root, f"{path}[{index}]", errors)
        minimum = schema.get("minItems")
        if isinstance(minimum, int) and len(value) < minimum:
            errors.append(
                {
                    "path": path or "<root>",
                    "message": f"expected at least {minimum} item(s), got {len(value)}",
                }
            )
        maximum = schema.get("maxItems")
        if isinstance(maximum, int) and len(value) > maximum:
            errors.append(
                {
                    "path": path or "<root>",
                    "message": f"expected at most {maximum} item(s), got {len(value)}",
                }
            )

    if isinstance(value, str):
        min_length = schema.get("minLength")
        if isinstance(min_length, int) and len(value) < min_length:
            errors.append(
                {
                    "path": path or "<root>",
                    "message": f"expected at least {min_length} character(s)",
                }
            )

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        minimum = schema.get("minimum")
        if isinstance(minimum, (int, float)) and value < minimum:
            errors.append(
                {
                    "path": path or "<root>",
                    "message": f"expected >= {minimum}, got {value}",
                }
            )
        maximum = schema.get("maximum")
        if isinstance(maximum, (int, float)) and value > maximum:
            errors.append(
                {
                    "path": path or "<root>",
                    "message": f"expected <= {maximum}, got {value}",
                }
            )
