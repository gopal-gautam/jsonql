"""
JsonSQLEngine — the main public API.

Usage::

    # Object-style JSON (multiple collections)
    engine = JsonSQLEngine("data.json")
    result = engine.query("SELECT name FROM users WHERE age > 30")

    # Array-style JSON (single flat list)
    engine = JsonSQLEngine("people.json", table_name="people")
    result = engine.query("SELECT name FROM people")

    # From a Python dict/list directly
    engine = JsonSQLEngine([{"a": 1}, {"a": 2}], table_name="items")

    print(result)               # formatted table string
    print(engine.raw_result)    # dict with 'columns' and 'rows'
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from jsonsql.ast_nodes import ExitStatement
from jsonsql.errors import JsonSQLError, ParseError
from jsonsql.executor import Executor
from jsonsql.formatter import format_result
from jsonsql.parser import parse_sql
from jsonsql.plugins import load_plugins

_DEFAULT_TABLE_NAME = "data"


class JsonSQLEngine:
    """
    High-level engine that loads JSON, parses SQL, executes, and formats.

    Parameters
    ----------
    source : str | Path | dict | list
        Path to a JSON file, or an already-loaded Python structure.
        - If the file / value is a **dict** whose values contain lists, each
          list is exposed as a table (e.g. ``{"users": [...], "orders": [...]}``)
        - If the file / value is a **list of objects**, it is wrapped into a
          single-table dict using *table_name*.
    table_name : str | None
        Name to assign when the source is a bare array.  Defaults to
        ``"data"`` if not supplied.  Ignored when the source is already a dict
        of collections.
    output_format : str
        Default output formatter — ``"table"``, ``"json"``, ``"csv"``, or
        ``"raw"``.
    plugin_dirs : list[str] | None
        Extra directories to scan for plugin modules.
    """

    def __init__(
        self,
        source: Union[str, Path, dict, list],
        table_name: Optional[str] = None,
        output_format: str = "table",
        plugin_dirs: Optional[List[str]] = None,
    ):
        # Load plugins once
        load_plugins(plugin_dirs)

        # Load data
        raw = self._load_source(source)
        self._data = self._normalise(raw, table_name)

        self._format = output_format
        self._views: Dict[str, Any] = {}
        self._executor = Executor(self._data, views=self._views)
        self._last_result: Optional[dict] = None

    # ── Source loading / normalisation ────────────────────────────────────

    @staticmethod
    def _load_source(source: Union[str, Path, dict, list]) -> Any:
        """Return the raw Python object from *source*."""
        if isinstance(source, (dict, list)):
            return source
        path = Path(source)
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    @staticmethod
    def _normalise(raw: Any, table_name: Optional[str]) -> dict:
        """
        Ensure *raw* is a ``{name: [rows]}`` dict the executor can work with.

        Rules
        -----
        1. ``raw`` is already a **dict** and contains at least one list value
           → use it as-is (classic multi-table mode).
        2. ``raw`` is a **dict** but has **no** list values (e.g. a flat object)
           → wrap it: ``{table_name: [raw]}``.
        3. ``raw`` is a **list of dicts** → wrap it: ``{table_name: raw}``.
        4. ``raw`` is a **list of non-dicts** (scalars) → wrap each value in a
           ``{"value": v}`` dict so it's still queryable.
        """
        name = table_name or _DEFAULT_TABLE_NAME

        if isinstance(raw, dict):
            has_lists = any(isinstance(v, list) for v in raw.values())
            if has_lists and table_name is None:
                # Classic multi-collection mode
                return raw
            if has_lists and table_name is not None:
                # User explicitly asked for a table name — they want the whole
                # dict treated as a single row or they want a specific key.
                if table_name in raw and isinstance(raw[table_name], list):
                    return raw  # just honour the existing key
                # Wrap the whole dict as one row
                return {name: [raw]}
            # No list values — treat as a single-row table
            return {name: [raw]}

        if isinstance(raw, list):
            if raw and isinstance(raw[0], dict):
                return {name: raw}
            # List of scalars
            return {name: [{"value": v} for v in raw]}

        # Fallback: wrap anything else as a single-row table
        return {name: [{"value": raw}]}

    # ── Public properties ────────────────────────────────────────────────

    @property
    def tables(self) -> List[str]:
        return self._executor.tables

    @property
    def raw_result(self) -> Optional[dict]:
        """The raw result dict from the last query."""
        return self._last_result

    @property
    def data(self) -> dict:
        """The normalised data dict powering the engine."""
        return self._data

    # ── Query methods ────────────────────────────────────────────────────

    def query(self, sql: str, output_format: Optional[str] = None) -> str:
        """
        Parse, execute, and format a SQL query.

        Returns the formatted output string.
        Raises JsonSQLError subclasses on errors.
        """
        fmt = output_format or self._format
        ast = parse_sql(sql)

        if isinstance(ast, ExitStatement):
            raise SystemExit(0)

        result = self._executor.execute(ast)
        self._last_result = result
        return format_result(result, fmt)

    def query_raw(self, sql: str) -> dict:
        """Parse and execute, returning the raw result dict."""
        ast = parse_sql(sql)
        if isinstance(ast, ExitStatement):
            raise SystemExit(0)
        result = self._executor.execute(ast)
        self._last_result = result
        return result
