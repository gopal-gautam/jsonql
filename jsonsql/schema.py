"""
Automatic schema inference from JSON data.

Inspects rows in a collection and builds a mapping of field paths to types.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set


def infer_schema(rows: List[dict]) -> Dict[str, str]:
    """
    Return a dict mapping dotted field paths to their inferred type string.

    Example output::

        {
            "id": "integer",
            "name": "string",
            "address.city": "string",
            "skills": "array",
        }
    """
    schema: Dict[str, Set[str]] = {}
    for row in rows:
        _collect(row, "", schema)

    # Collapse type sets into a single label
    result: Dict[str, str] = {}
    for path, types in sorted(schema.items()):
        types.discard("null")
        if not types:
            result[path] = "null"
        elif len(types) == 1:
            result[path] = types.pop()
        else:
            result[path] = " | ".join(sorted(types))
    return result


def get_all_fields(rows: List[dict]) -> List[str]:
    """Return a flat sorted list of all dotted field paths across all rows."""
    fields: Set[str] = set()
    for row in rows:
        _collect_paths(row, "", fields)
    return sorted(fields)


def _collect(obj: Any, prefix: str, schema: Dict[str, Set[str]]) -> None:
    if isinstance(obj, dict):
        for key, value in obj.items():
            path = f"{prefix}.{key}" if prefix else key
            _collect(value, path, schema)
    elif isinstance(obj, list):
        schema.setdefault(prefix, set()).add("array")
        for item in obj:
            if isinstance(item, dict):
                _collect(item, prefix + "[]", schema)
    else:
        tname = _type_name(obj)
        schema.setdefault(prefix, set()).add(tname)


def _collect_paths(obj: Any, prefix: str, paths: Set[str]) -> None:
    if isinstance(obj, dict):
        for key, value in obj.items():
            path = f"{prefix}.{key}" if prefix else key
            paths.add(path)
            if isinstance(value, dict):
                _collect_paths(value, path, paths)
    # We don't recurse into arrays for top-level field listing


def _type_name(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "float"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__
