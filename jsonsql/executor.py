"""
Query executor — walks the AST and evaluates it against loaded JSON data.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from jsonsql.ast_nodes import (
    BetweenExpr,
    BinaryOp,
    CreateViewStatement,
    DescribeStatement,
    FieldRef,
    FunctionCall,
    InList,
    IsNull,
    JoinClause,
    JoinType,
    Literal,
    LogicalOp,
    OrderItem,
    SelectItem,
    SelectStatement,
    ShowSchemaStatement,
    ShowTablesStatement,
    Star,
    TableRef,
    UnaryOp,
    UnnestRef,
)
from jsonsql.errors import (
    ExecutionError,
    FieldNotFoundError,
    TableNotFoundError,
)
from jsonsql.functions import get_aggregate, get_scalar, is_aggregate
from jsonsql.schema import get_all_fields, infer_schema


class Executor:
    """Stateful executor bound to a loaded JSON dataset."""

    def __init__(self, data: dict, views: Optional[Dict[str, SelectStatement]] = None):
        self._data = data
        self._views: Dict[str, SelectStatement] = views or {}
        # Pre-compute available table names (top-level arrays)
        self._tables: List[str] = [
            k for k, v in data.items() if isinstance(v, list)
        ]

    @property
    def tables(self) -> List[str]:
        return self._tables + list(self._views)

    # ── Public entry point ───────────────────────────────────────────────

    def execute(self, ast) -> Any:
        """Execute an AST node and return a result dict."""
        if isinstance(ast, ShowTablesStatement):
            return self._exec_show_tables()
        if isinstance(ast, DescribeStatement):
            return self._exec_describe(ast)
        if isinstance(ast, ShowSchemaStatement):
            return self._exec_show_schema(ast)
        if isinstance(ast, CreateViewStatement):
            return self._exec_create_view(ast)
        if isinstance(ast, SelectStatement):
            return self._exec_select(ast)
        raise ExecutionError(f"Cannot execute {type(ast).__name__}")

    # ── Meta commands ────────────────────────────────────────────────────

    def _exec_show_tables(self) -> dict:
        tables = []
        for name in self._tables:
            rows = self._data[name]
            tables.append({"table_name": name, "row_count": len(rows)})
        for name in self._views:
            tables.append({"table_name": name + " (view)", "row_count": "?"})
        return {"columns": ["table_name", "row_count"], "rows": tables}

    def _exec_describe(self, ast: DescribeStatement) -> dict:
        rows = self._resolve_table(ast.table)
        schema = infer_schema(rows)
        result_rows = [
            {"field": path, "type": dtype}
            for path, dtype in schema.items()
        ]
        return {"columns": ["field", "type"], "rows": result_rows}

    def _exec_show_schema(self, ast: ShowSchemaStatement) -> dict:
        return self._exec_describe(DescribeStatement(table=ast.table))

    def _exec_create_view(self, ast: CreateViewStatement) -> dict:
        self._views[ast.name] = ast.query
        return {
            "columns": ["status"],
            "rows": [{"status": f"View `{ast.name}` created."}],
        }

    # ── SELECT execution pipeline ────────────────────────────────────────

    def _exec_select(self, ast: SelectStatement) -> dict:
        # 1) Resolve FROM
        rows = self._resolve_from(ast)

        # 2) Apply JOINs
        rows = self._apply_joins(rows, ast)

        # Validate field references against available fields
        if rows and ast.from_table:
            self._validate_fields(ast, rows[0])

        # 3) Apply WHERE
        if ast.where is not None:
            rows = [r for r in rows if self._eval_expr(ast.where, r)]

        # 4) GROUP BY + aggregates
        has_aggregates = self._has_aggregates(ast.select_items)
        if ast.group_by or has_aggregates:
            rows = self._apply_group_by(rows, ast)
        else:
            # 5) Evaluate select expressions per row (non-aggregate)
            rows = self._project(rows, ast.select_items)

        # 6) DISTINCT
        if ast.distinct:
            rows = self._apply_distinct(rows)

        # 7) ORDER BY
        if ast.order_by:
            rows = self._apply_order_by(rows, ast.order_by)

        # 8) OFFSET
        if ast.offset:
            rows = rows[ast.offset:]

        # 9) LIMIT
        if ast.limit is not None:
            rows = rows[: ast.limit]

        # Derive column names
        columns = self._derive_columns(ast.select_items, rows)
        return {"columns": columns, "rows": rows}

    # ── Field validation ─────────────────────────────────────────────────

    def _validate_fields(self, ast: SelectStatement, sample_row: dict) -> None:
        """Check that referenced fields actually exist, raising helpful errors."""
        table_name = ast.from_table.name if ast.from_table else "?"
        # Collect all known field paths from the sample row (including nested)
        available = set()
        for k in sample_row:
            if not k.startswith("__"):
                available.add(k)
        # Also gather nested keys from the raw table
        raw_rows = self._resolve_table(table_name) if ast.from_table else []
        for row in raw_rows[:10]:  # sample a few rows
            for k in get_all_fields([row]):
                available.add(k)

        for item in ast.select_items:
            self._validate_expr_fields(item.expr, table_name, available)
        if ast.where:
            self._validate_expr_fields(ast.where, table_name, available)

    def _validate_expr_fields(self, expr, table_name: str, available: set) -> None:
        if isinstance(expr, FieldRef):
            dotted = expr.dotted
            # Skip alias-qualified refs (e.g. u.name) — they're already prefixed
            if dotted in available or any(dotted.endswith(f".{a}") for a in available):
                return
            # Check if first part is an alias — skip validation for those
            if len(expr.parts) > 1:
                return  # Could be alias.field — we can't easily validate
            if dotted not in available:
                raise FieldNotFoundError(dotted, table_name, sorted(available))
        elif isinstance(expr, BinaryOp):
            self._validate_expr_fields(expr.left, table_name, available)
            self._validate_expr_fields(expr.right, table_name, available)
        elif isinstance(expr, LogicalOp):
            self._validate_expr_fields(expr.left, table_name, available)
            self._validate_expr_fields(expr.right, table_name, available)
        elif isinstance(expr, UnaryOp):
            self._validate_expr_fields(expr.operand, table_name, available)
        elif isinstance(expr, FunctionCall):
            for arg in expr.args:
                self._validate_expr_fields(arg, table_name, available)
        elif isinstance(expr, InList):
            self._validate_expr_fields(expr.expr, table_name, available)

    # ── FROM resolution ──────────────────────────────────────────────────

    def _resolve_from(self, ast: SelectStatement) -> List[dict]:
        if ast.from_table is None:
            return [{}]
        return self._resolve_table_ref(ast.from_table)

    def _resolve_table(self, name: str) -> List[dict]:
        """Return the row list for a table name, checking views too."""
        if name in self._views:
            result = self._exec_select(self._views[name])
            return result["rows"]
        if name not in self._data:
            raise TableNotFoundError(name, self.tables)
        data = self._data[name]
        if not isinstance(data, list):
            raise ExecutionError(
                f"`{name}` is not an array and cannot be queried as a table."
            )
        return data

    def _resolve_table_ref(self, ref: TableRef) -> List[dict]:
        rows = self._resolve_table(ref.name)
        alias = ref.alias or ref.name
        result = []
        for row in rows:
            new_row = dict(row)
            # Add alias-prefixed keys so that u.name resolves
            for k, v in row.items():
                new_row[f"{alias}.{k}"] = v
            result.append(new_row)
        return result

    # ── JOIN processing ──────────────────────────────────────────────────

    def _apply_joins(self, rows: List[dict], ast: SelectStatement) -> List[dict]:
        for join in ast.joins:
            rows = self._apply_single_join(rows, join, ast)
        return rows

    def _apply_single_join(
        self, left_rows: List[dict], join: JoinClause, ast: SelectStatement
    ) -> List[dict]:
        # UNNEST join — expand an array field
        if isinstance(join.right, UnnestRef):
            return self._apply_unnest(left_rows, join.right)

        # Table join
        right_ref = join.right
        right_rows = self._resolve_table_ref(right_ref)

        result = []
        r_alias = right_ref.alias or right_ref.name

        if join.join_type == JoinType.CROSS:
            for lr in left_rows:
                for rr in right_rows:
                    result.append(self._merge_rows(lr, rr, r_alias))
            return result

        if join.join_type in (JoinType.INNER, JoinType.LEFT):
            for lr in left_rows:
                matched = False
                for rr in right_rows:
                    merged = self._merge_rows(lr, rr, r_alias)
                    if join.condition and self._eval_expr(join.condition, merged):
                        result.append(merged)
                        matched = True
                if not matched and join.join_type == JoinType.LEFT:
                    # Null-fill right side
                    null_row = {k: None for k in (right_rows[0] if right_rows else {})}
                    result.append(self._merge_rows(lr, null_row, r_alias))
            return result

        if join.join_type == JoinType.RIGHT:
            for rr in right_rows:
                matched = False
                for lr in left_rows:
                    merged = self._merge_rows(lr, rr, r_alias)
                    if join.condition and self._eval_expr(join.condition, merged):
                        result.append(merged)
                        matched = True
                if not matched:
                    null_row = {k: None for k in (left_rows[0] if left_rows else {})}
                    l_alias = ast.from_table.alias or ast.from_table.name if ast.from_table else ""
                    result.append(self._merge_rows(null_row, rr, r_alias))
            return result

        return result

    def _merge_rows(self, left: dict, right: dict, right_alias: str) -> dict:
        """Merge two rows, prefixing right-side fields with the alias."""
        merged = dict(left)
        for k, v in right.items():
            if k == "__alias__":
                continue
            merged[f"{right_alias}.{k}"] = v
            # Also keep un-prefixed for unqualified references
            if k not in merged:
                merged[k] = v
        return merged

    def _apply_unnest(self, rows: List[dict], ref: UnnestRef) -> List[dict]:
        result = []
        for row in rows:
            arr = self._resolve_field(ref.field, row)
            if not isinstance(arr, list):
                arr = [arr] if arr is not None else []
            for item in arr:
                new_row = dict(row)
                new_row[ref.alias] = item
                # If item is a dict, also expose its fields prefixed
                if isinstance(item, dict):
                    for k, v in item.items():
                        new_row[f"{ref.alias}.{k}"] = v
                result.append(new_row)
        return result

    # ── Projection (non-aggregate SELECT) ────────────────────────────────

    def _project(self, rows: List[dict], items: List[SelectItem]) -> List[dict]:
        result = []
        for row in rows:
            out = {}
            for item in items:
                if isinstance(item.expr, Star):
                    table_alias = item.expr.table_alias
                    # Expand fields — filter duplicates from alias-prefixing
                    base_keys = {
                        k for k in row
                        if not k.startswith("__") and "." not in k
                    }
                    for k, v in row.items():
                        if k.startswith("__"):
                            continue
                        if table_alias:
                            # e.g. u.* — only include keys prefixed with u.
                            if k.startswith(table_alias + "."):
                                out[k] = v
                        else:
                            # SELECT * — skip alias-generated duplicates
                            # A key like "data.name" is a duplicate if "name"
                            # already exists and data.name equals row["name"]
                            if "." in k:
                                base = k.split(".", 1)[1]
                                if base in base_keys:
                                    continue
                            out[k] = v
                else:
                    col_name = item.alias or self._expr_name(item.expr)
                    out[col_name] = self._eval_expr(item.expr, row)
            result.append(out)
        return result

    # ── GROUP BY + aggregates ────────────────────────────────────────────

    def _has_aggregates(self, items: List[SelectItem]) -> bool:
        for item in items:
            if self._expr_has_aggregate(item.expr):
                return True
        return False

    def _expr_has_aggregate(self, expr) -> bool:
        if isinstance(expr, FunctionCall) and is_aggregate(expr.name):
            return True
        if isinstance(expr, BinaryOp):
            return (self._expr_has_aggregate(expr.left)
                    or self._expr_has_aggregate(expr.right))
        return False

    def _apply_group_by(self, rows: List[dict], ast: SelectStatement) -> List[dict]:
        # Build groups
        groups: Dict[tuple, List[dict]] = {}
        for row in rows:
            key = tuple(self._eval_expr(g, row) for g in ast.group_by)
            groups.setdefault(key, []).append(row)

        if not ast.group_by:
            # No GROUP BY but has aggregates — treat all rows as one group
            groups = {(): rows}

        result = []
        for key, group_rows in groups.items():
            out = {}
            for item in ast.select_items:
                col_name = item.alias or self._expr_name(item.expr)
                out[col_name] = self._eval_aggregate_expr(
                    item.expr, group_rows, ast.group_by, key
                )
            # Apply HAVING
            if ast.having is not None:
                # Evaluate HAVING in the context of the aggregate row
                if not self._eval_having(ast.having, group_rows, ast.group_by, key):
                    continue
            result.append(out)
        return result

    def _eval_aggregate_expr(
        self, expr, group_rows: List[dict], group_by: list, key: tuple
    ) -> Any:
        if isinstance(expr, FunctionCall) and is_aggregate(expr.name):
            return self._eval_aggregate_function(expr, group_rows)
        if isinstance(expr, FieldRef):
            # This is a group-by column — use the key value
            for i, g in enumerate(group_by):
                if isinstance(g, FieldRef) and g.dotted == expr.dotted:
                    return key[i]
            # Fallback: take value from first row
            return self._resolve_field(expr, group_rows[0])
        if isinstance(expr, BinaryOp):
            left = self._eval_aggregate_expr(expr.left, group_rows, group_by, key)
            right = self._eval_aggregate_expr(expr.right, group_rows, group_by, key)
            return self._apply_binary_op(expr.op, left, right)
        if isinstance(expr, Literal):
            return expr.value
        if isinstance(expr, FunctionCall) and not is_aggregate(expr.name):
            # Scalar function on aggregated data — evaluate args as aggregates
            fn = get_scalar(expr.name)
            args = [
                self._eval_aggregate_expr(a, group_rows, group_by, key)
                for a in expr.args
            ]
            return fn(*args)
        return self._eval_expr(expr, group_rows[0] if group_rows else {})

    def _eval_aggregate_function(self, expr: FunctionCall, rows: List[dict]) -> Any:
        fn = get_aggregate(expr.name)
        if expr.args and isinstance(expr.args[0], Star):
            values = list(range(len(rows)))  # placeholder for COUNT(*)
            return fn(values, distinct=expr.distinct)
        if expr.args:
            values = [self._eval_expr(expr.args[0], r) for r in rows]
        else:
            values = list(range(len(rows)))
        return fn(values, distinct=expr.distinct)

    def _eval_having(
        self, expr, group_rows: List[dict], group_by: list, key: tuple
    ) -> bool:
        """Evaluate a HAVING expression in aggregate context."""
        val = self._eval_aggregate_expr(expr, group_rows, group_by, key)
        return bool(val)

    # ── Expression evaluation ────────────────────────────────────────────

    def _eval_expr(self, expr, row: dict) -> Any:
        if isinstance(expr, Literal):
            return expr.value

        if isinstance(expr, FieldRef):
            return self._resolve_field(expr, row)

        if isinstance(expr, Star):
            return row

        if isinstance(expr, BinaryOp):
            left = self._eval_expr(expr.left, row)
            right = self._eval_expr(expr.right, row)
            return self._apply_binary_op(expr.op, left, right)

        if isinstance(expr, LogicalOp):
            left = self._eval_expr(expr.left, row)
            if expr.op == "AND":
                if not left:
                    return False
                return bool(self._eval_expr(expr.right, row))
            elif expr.op == "OR":
                if left:
                    return True
                return bool(self._eval_expr(expr.right, row))

        if isinstance(expr, UnaryOp):
            val = self._eval_expr(expr.operand, row)
            if expr.op == "NOT":
                return not val
            if expr.op == "-":
                return -val if val is not None else None

        if isinstance(expr, InList):
            val = self._eval_expr(expr.expr, row)
            lst = [self._eval_expr(v, row) for v in expr.values]
            result = val in lst
            return not result if expr.negated else result

        if isinstance(expr, IsNull):
            val = self._eval_expr(expr.expr, row)
            result = val is None
            return not result if expr.negated else result

        if isinstance(expr, BetweenExpr):
            val = self._eval_expr(expr.expr, row)
            low = self._eval_expr(expr.low, row)
            high = self._eval_expr(expr.high, row)
            if val is None or low is None or high is None:
                return False
            result = low <= val <= high
            return not result if expr.negated else result

        if isinstance(expr, FunctionCall):
            if is_aggregate(expr.name):
                # Aggregates in non-group context — treat whole "row" as single
                # This shouldn't normally happen outside GROUP BY
                return self._eval_aggregate_function(expr, [row])
            fn = get_scalar(expr.name)
            args = [self._eval_expr(a, row) for a in expr.args]
            return fn(*args)

        raise ExecutionError(f"Cannot evaluate expression: {type(expr).__name__}")

    # ── Field resolution (dot notation) ──────────────────────────────────

    def _resolve_field(self, ref: FieldRef, row: dict) -> Any:
        """
        Resolve a dotted field reference against a row dict.
        Tries multiple strategies:
          1. Exact dotted key match (e.g. 'u.name' as a single key from a join)
          2. Walk nested dicts part by part
          3. First part as table alias, rest as nested path
        """
        dotted = ref.dotted
        # Strategy 1: direct key lookup
        if dotted in row:
            return row[dotted]

        # Strategy 2: nested walk
        parts = ref.parts
        current: Any = row
        for part in parts:
            if isinstance(current, dict):
                if part in current:
                    current = current[part]
                else:
                    # Try the remaining dotted path
                    remaining = ".".join(parts[parts.index(part):])
                    if remaining in row:
                        return row[remaining]
                    return None
            else:
                return None
        return current

    # ── Binary operator evaluation ───────────────────────────────────────

    def _apply_binary_op(self, op: str, left: Any, right: Any) -> Any:
        # NULL propagation for comparisons
        if left is None or right is None:
            if op in ("=", "!=", "<", ">", "<=", ">="):
                if op == "=" and left is None and right is None:
                    return True
                if op == "!=" and (left is None) != (right is None):
                    return True
                return False
            if op in ("+", "-", "*", "/", "%"):
                return None

        if op == "=":
            return left == right
        if op == "!=":
            return left != right
        if op == "<":
            return left < right
        if op == ">":
            return left > right
        if op == "<=":
            return left <= right
        if op == ">=":
            return left >= right
        if op == "+":
            return left + right
        if op == "-":
            return left - right
        if op == "*":
            return left * right
        if op == "/":
            if right == 0:
                return None
            return left / right
        if op == "%":
            if right == 0:
                return None
            return left % right
        if op == "LIKE":
            return self._match_like(str(left), str(right))
        if op == "NOT LIKE":
            return not self._match_like(str(left), str(right))

        raise ExecutionError(f"Unknown operator: {op}")

    @staticmethod
    def _match_like(value: str, pattern: str) -> bool:
        """SQL LIKE: % = any chars, _ = single char."""
        regex = "^"
        for ch in pattern:
            if ch == "%":
                regex += ".*"
            elif ch == "_":
                regex += "."
            else:
                regex += re.escape(ch)
        regex += "$"
        return bool(re.match(regex, value, re.IGNORECASE))

    # ── ORDER BY ─────────────────────────────────────────────────────────

    def _apply_order_by(
        self, rows: List[dict], order_items: List[OrderItem]
    ) -> List[dict]:
        def sort_key(row):
            keys = []
            for item in order_items:
                val = self._eval_expr(item.expr, row)
                # Handle None — sort nulls last
                if val is None:
                    keys.append((1, ""))
                else:
                    keys.append((0, val))
            return keys

        # Multi-key sort: we need to handle DESC per-column.
        # Python's sort is stable, so we sort in reverse order of priority.
        result = list(rows)
        for item in reversed(order_items):
            def make_key(row, _item=item):
                val = self._eval_expr(_item.expr, row)
                if val is None:
                    return (1, "")
                return (0, val)
            result.sort(key=make_key, reverse=item.descending)
        return result

    # ── DISTINCT ─────────────────────────────────────────────────────────

    @staticmethod
    def _apply_distinct(rows: List[dict]) -> List[dict]:
        seen = set()
        result = []
        for row in rows:
            key = tuple(sorted((k, repr(v)) for k, v in row.items()))
            if key not in seen:
                seen.add(key)
                result.append(row)
        return result

    # ── Helpers ───────────────────────────────────────────────────────────

    @staticmethod
    def _expr_name(expr) -> str:
        """Derive a default column name from an expression."""
        if isinstance(expr, FieldRef):
            return expr.dotted
        if isinstance(expr, FunctionCall):
            args_str = ", ".join(
                Executor._expr_name(a) for a in expr.args
            )
            prefix = "DISTINCT " if expr.distinct else ""
            return f"{expr.name}({prefix}{args_str})"
        if isinstance(expr, Star):
            return "*"
        if isinstance(expr, BinaryOp):
            return (
                f"{Executor._expr_name(expr.left)} "
                f"{expr.op} "
                f"{Executor._expr_name(expr.right)}"
            )
        if isinstance(expr, Literal):
            return repr(expr.value)
        return "?"

    def _derive_columns(self, items: List[SelectItem], rows: List[dict]) -> List[str]:
        """Derive the column name list for the result set."""
        cols = []
        for item in items:
            if isinstance(item.expr, Star):
                # Get keys from first row
                if rows:
                    for k in rows[0]:
                        if not k.startswith("__") and k not in cols:
                            cols.append(k)
            else:
                name = item.alias or self._expr_name(item.expr)
                if name not in cols:
                    cols.append(name)
        return cols
