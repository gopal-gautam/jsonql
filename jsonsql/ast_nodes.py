"""
AST node definitions for parsed SQL queries.

Every node is a plain dataclass so the executor can pattern-match on type.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any, List, Optional


# ── Expressions ──────────────────────────────────────────────────────────────

@dataclass
class Star:
    """Represents SELECT * — optionally qualified (e.g. u.*)"""
    table_alias: Optional[str] = None


@dataclass
class FieldRef:
    """
    A dotted field reference like ``address.city`` or ``u.name``.
    Parts are stored as a list: ['address', 'city'].
    """
    parts: List[str] = field(default_factory=list)

    @property
    def dotted(self) -> str:
        return ".".join(self.parts)

    def __repr__(self) -> str:
        return f"FieldRef({self.dotted!r})"


@dataclass
class Literal:
    """A constant value — number, string, boolean, or NULL."""
    value: Any


@dataclass
class FunctionCall:
    """A function invocation like COUNT(*), UPPER(name), etc."""
    name: str
    args: List[Any]           # each arg is an expression node
    distinct: bool = False    # COUNT(DISTINCT x)


@dataclass
class BinaryOp:
    """Binary operation: left OP right (arithmetic, comparison)."""
    left: Any
    op: str          # +, -, *, /, =, !=, <, >, <=, >=, LIKE, IN
    right: Any


@dataclass
class UnaryOp:
    """Unary operation: NOT expr, -expr."""
    op: str          # NOT, -
    operand: Any


@dataclass
class LogicalOp:
    """AND / OR combining two boolean expressions."""
    left: Any
    op: str          # AND, OR
    right: Any


@dataclass
class InList:
    """expr IN (val1, val2, ...)"""
    expr: Any
    values: List[Any]
    negated: bool = False


@dataclass
class IsNull:
    """expr IS [NOT] NULL"""
    expr: Any
    negated: bool = False


@dataclass
class BetweenExpr:
    """expr BETWEEN low AND high"""
    expr: Any
    low: Any
    high: Any
    negated: bool = False


@dataclass
class CaseExpr:
    """CASE WHEN ... THEN ... ELSE ... END"""
    operand: Any = None              # simple CASE <operand>
    when_clauses: List[tuple] = field(default_factory=list)  # [(condition, result)]
    else_result: Any = None


@dataclass
class Subquery:
    """A parenthesised sub-select (for future use)."""
    query: Any  # SelectStatement


# ── SELECT item ──────────────────────────────────────────────────────────────

@dataclass
class SelectItem:
    """One item in the SELECT list, with optional alias."""
    expr: Any                    # Star | FieldRef | FunctionCall | BinaryOp | …
    alias: Optional[str] = None


# ── FROM / JOIN ──────────────────────────────────────────────────────────────

class JoinType(Enum):
    INNER = auto()
    LEFT = auto()
    RIGHT = auto()
    CROSS = auto()


@dataclass
class TableRef:
    """A concrete table reference: ``users u``."""
    name: str
    alias: Optional[str] = None


@dataclass
class UnnestRef:
    """``UNNEST(field) AS alias`` — flattens an array column."""
    field: FieldRef
    alias: str


@dataclass
class JoinClause:
    """A single JOIN in the FROM list."""
    join_type: JoinType
    right: Any            # TableRef | UnnestRef
    condition: Any = None  # ON expression (None for CROSS JOIN UNNEST)


@dataclass
class OrderItem:
    """One ORDER BY element."""
    expr: Any
    descending: bool = False


# ── Statements ───────────────────────────────────────────────────────────────

@dataclass
class SelectStatement:
    """A full SELECT query."""
    select_items: List[SelectItem] = field(default_factory=list)
    from_table: Optional[TableRef] = None
    joins: List[JoinClause] = field(default_factory=list)
    where: Any = None
    group_by: List[Any] = field(default_factory=list)
    having: Any = None
    order_by: List[OrderItem] = field(default_factory=list)
    limit: Optional[int] = None
    offset: Optional[int] = None
    distinct: bool = False


@dataclass
class ShowTablesStatement:
    pass


@dataclass
class DescribeStatement:
    table: str


@dataclass
class ShowSchemaStatement:
    table: str


@dataclass
class CreateViewStatement:
    name: str
    query: SelectStatement


@dataclass
class ExitStatement:
    pass
