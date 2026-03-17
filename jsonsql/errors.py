"""
Friendly error types with field-name suggestions powered by difflib.
"""

import difflib
from typing import List, Optional


class JsonSQLError(Exception):
    """Base error for all JsonSQL errors."""


class ParseError(JsonSQLError):
    """Raised when the SQL string cannot be parsed."""


class ExecutionError(JsonSQLError):
    """Raised when a parsed query cannot be executed against the data."""


class TableNotFoundError(ExecutionError):
    """Raised when the FROM table does not exist in the JSON data."""

    def __init__(self, table: str, available: List[str]):
        suggestion = _suggest(table, available)
        msg = f"Unknown table `{table}`."
        if suggestion:
            msg += f" Did you mean `{suggestion}`?"
        elif available:
            msg += f" Available tables: {', '.join(available)}"
        super().__init__(msg)


class FieldNotFoundError(ExecutionError):
    """Raised when a selected field does not exist in any row."""

    def __init__(self, field: str, table: str, available: List[str]):
        suggestion = _suggest(field, available)
        msg = f"Unknown field `{field}` in table `{table}`."
        if suggestion:
            msg += f" Did you mean `{suggestion}`?"
        super().__init__(msg)


class FunctionNotFoundError(ExecutionError):
    """Raised when an unknown function is called."""

    def __init__(self, name: str, available: Optional[List[str]] = None):
        suggestion = _suggest(name, available or [])
        msg = f"Unknown function `{name}`."
        if suggestion:
            msg += f" Did you mean `{suggestion}`?"
        super().__init__(msg)


def _suggest(name: str, candidates: List[str]) -> Optional[str]:
    matches = difflib.get_close_matches(name, candidates, n=1, cutoff=0.6)
    return matches[0] if matches else None
