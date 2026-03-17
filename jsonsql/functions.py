"""
Built-in function registry.

Functions are plain callables registered by name. Plugins can add more via
``register_function``.

Two categories:
  * **Scalar** — called once per row, returns a single value.
  * **Aggregate** — called with the full column of values, returns one value.
"""

from __future__ import annotations

import json
import math
import re
from typing import Any, Callable, Dict, List, Optional

from jsonsql.errors import FunctionNotFoundError


# ── Registry ─────────────────────────────────────────────────────────────────

_SCALAR_FUNCTIONS: Dict[str, Callable] = {}
_AGGREGATE_FUNCTIONS: Dict[str, Callable] = {}


def register_scalar(name: str, fn: Callable) -> None:
    _SCALAR_FUNCTIONS[name.upper()] = fn


def register_aggregate(name: str, fn: Callable) -> None:
    _AGGREGATE_FUNCTIONS[name.upper()] = fn


def get_scalar(name: str) -> Callable:
    fn = _SCALAR_FUNCTIONS.get(name.upper())
    if fn is None:
        raise FunctionNotFoundError(
            name, list(_SCALAR_FUNCTIONS) + list(_AGGREGATE_FUNCTIONS)
        )
    return fn


def get_aggregate(name: str) -> Callable:
    fn = _AGGREGATE_FUNCTIONS.get(name.upper())
    if fn is None:
        raise FunctionNotFoundError(
            name, list(_SCALAR_FUNCTIONS) + list(_AGGREGATE_FUNCTIONS)
        )
    return fn


def is_aggregate(name: str) -> bool:
    return name.upper() in _AGGREGATE_FUNCTIONS


def all_function_names() -> List[str]:
    return sorted(set(_SCALAR_FUNCTIONS) | set(_AGGREGATE_FUNCTIONS))


# ── Aggregate implementations ────────────────────────────────────────────────

def _agg_count(values: List[Any], distinct: bool = False) -> int:
    if distinct:
        return len({v for v in values if v is not None})
    return len(values)


def _agg_count_star(values: List[Any], distinct: bool = False) -> int:
    """COUNT(*) — counts all rows including NULLs."""
    if distinct:
        return len({v for v in values if v is not None})
    return len(values)


def _agg_sum(values: List[Any], distinct: bool = False) -> Optional[float]:
    nums = [v for v in values if v is not None]
    if distinct:
        nums = list(set(nums))
    return sum(nums) if nums else None


def _agg_avg(values: List[Any], distinct: bool = False) -> Optional[float]:
    nums = [v for v in values if v is not None]
    if distinct:
        nums = list(set(nums))
    return sum(nums) / len(nums) if nums else None


def _agg_min(values: List[Any], distinct: bool = False) -> Any:
    filtered = [v for v in values if v is not None]
    return min(filtered) if filtered else None


def _agg_max(values: List[Any], distinct: bool = False) -> Any:
    filtered = [v for v in values if v is not None]
    return max(filtered) if filtered else None


register_aggregate("COUNT", _agg_count)
register_aggregate("SUM", _agg_sum)
register_aggregate("AVG", _agg_avg)
register_aggregate("MIN", _agg_min)
register_aggregate("MAX", _agg_max)


# ── Scalar implementations ──────────────────────────────────────────────────

# String functions
register_scalar("UPPER", lambda s: s.upper() if isinstance(s, str) else s)
register_scalar("LOWER", lambda s: s.lower() if isinstance(s, str) else s)
register_scalar("LENGTH", lambda s: len(s) if s is not None else None)
register_scalar("TRIM", lambda s: s.strip() if isinstance(s, str) else s)
register_scalar("LTRIM", lambda s: s.lstrip() if isinstance(s, str) else s)
register_scalar("RTRIM", lambda s: s.rstrip() if isinstance(s, str) else s)
register_scalar(
    "SUBSTR",
    lambda s, start, length=None: (
        s[int(start) - 1: int(start) - 1 + int(length)]
        if length is not None
        else s[int(start) - 1:]
    ) if isinstance(s, str) else None,
)
register_scalar(
    "REPLACE",
    lambda s, old, new: s.replace(old, new) if isinstance(s, str) else s,
)
register_scalar(
    "CONCAT",
    lambda *args: "".join(str(a) for a in args if a is not None),
)

# Numeric functions
register_scalar("ABS", lambda x: abs(x) if x is not None else None)
register_scalar("ROUND", lambda x, n=0: round(x, int(n)) if x is not None else None)
register_scalar("CEIL", lambda x: math.ceil(x) if x is not None else None)
register_scalar("FLOOR", lambda x: math.floor(x) if x is not None else None)

# Null handling
register_scalar(
    "COALESCE",
    lambda *args: next((a for a in args if a is not None), None),
)
register_scalar(
    "IFNULL",
    lambda val, default: val if val is not None else default,
)

# Type conversion
register_scalar("CAST_INT", lambda x: int(x) if x is not None else None)
register_scalar("CAST_FLOAT", lambda x: float(x) if x is not None else None)
register_scalar("CAST_STR", lambda x: str(x) if x is not None else None)

# JSON functions
register_scalar(
    "JSON_EXTRACT",
    lambda obj, path: _json_extract(obj, path),
)
register_scalar(
    "JSON_TYPE",
    lambda obj: type(obj).__name__ if obj is not None else "null",
)
register_scalar(
    "JSON_LENGTH",
    lambda obj: len(obj) if isinstance(obj, (list, dict)) else None,
)
register_scalar(
    "JSON_KEYS",
    lambda obj: list(obj.keys()) if isinstance(obj, dict) else None,
)


def _json_extract(obj: Any, path: str) -> Any:
    """Extract a value from a nested structure using dot path like '$.a.b'."""
    if obj is None:
        return None
    parts = path.lstrip("$").lstrip(".").split(".")
    current = obj
    for part in parts:
        if not part:
            continue
        if isinstance(current, dict):
            current = current.get(part)
        elif isinstance(current, list):
            try:
                current = current[int(part)]
            except (ValueError, IndexError):
                return None
        else:
            return None
    return current
