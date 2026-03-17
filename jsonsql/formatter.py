"""
Output formatters — render query results as table, JSON, CSV, or raw.

Pluggable: register new formatters via ``register_formatter``.
"""

from __future__ import annotations

import csv
import io
import json
from typing import Any, Callable, Dict, List


_FORMATTERS: Dict[str, Callable] = {}


def register_formatter(name: str, fn: Callable[[dict], str]) -> None:
    _FORMATTERS[name.lower()] = fn


def get_formatter(name: str) -> Callable[[dict], str]:
    fn = _FORMATTERS.get(name.lower())
    if fn is None:
        available = ", ".join(sorted(_FORMATTERS))
        raise ValueError(f"Unknown format `{name}`. Available: {available}")
    return fn


def format_result(result: dict, fmt: str = "table") -> str:
    return get_formatter(fmt)(result)


# ── Built-in formatters ─────────────────────────────────────────────────────

def _fmt_table(result: dict) -> str:
    columns: List[str] = result.get("columns", [])
    rows: List[dict] = result.get("rows", [])

    if not columns and rows:
        columns = list(rows[0].keys())

    if not rows:
        return "(0 rows)"

    # Compute column widths
    widths = {c: len(str(c)) for c in columns}
    str_rows = []
    for row in rows:
        sr = {}
        for c in columns:
            val = row.get(c, None)
            s = "NULL" if val is None else str(val)
            sr[c] = s
            widths[c] = max(widths[c], len(s))
        str_rows.append(sr)

    # Build output
    lines = []

    # Header
    header = " | ".join(str(c).ljust(widths[c]) for c in columns)
    lines.append(header)
    lines.append("-+-".join("-" * widths[c] for c in columns))

    # Rows
    for sr in str_rows:
        line = " | ".join(sr[c].ljust(widths[c]) for c in columns)
        lines.append(line)

    lines.append(f"({len(rows)} row{'s' if len(rows) != 1 else ''})")
    return "\n".join(lines)


def _fmt_json(result: dict) -> str:
    rows = result.get("rows", [])
    return json.dumps(rows, indent=2, default=str)


def _fmt_csv(result: dict) -> str:
    columns = result.get("columns", [])
    rows = result.get("rows", [])
    if not columns and rows:
        columns = list(rows[0].keys())

    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({c: row.get(c) for c in columns})
    return buf.getvalue().rstrip()


def _fmt_raw(result: dict) -> str:
    rows = result.get("rows", [])
    return json.dumps(rows, default=str)


register_formatter("table", _fmt_table)
register_formatter("json", _fmt_json)
register_formatter("csv", _fmt_csv)
register_formatter("raw", _fmt_raw)
