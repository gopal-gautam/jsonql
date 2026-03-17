"""
Recursive-descent SQL parser.

Consumes a token list and produces AST nodes defined in ast_nodes.py.
"""

from __future__ import annotations

from typing import Any, List, Optional

from jsonsql.ast_nodes import (
    BetweenExpr,
    BinaryOp,
    CreateViewStatement,
    DescribeStatement,
    ExitStatement,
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
from jsonsql.errors import ParseError
from jsonsql.tokenizer import Token, TokenType, tokenize


class Parser:
    def __init__(self, tokens: List[Token]):
        self._tokens = tokens
        self._pos = 0

    # ── Helpers ──────────────────────────────────────────────────────────

    def _current(self) -> Token:
        return self._tokens[self._pos]

    def _peek(self, offset: int = 0) -> Token:
        idx = self._pos + offset
        if idx < len(self._tokens):
            return self._tokens[idx]
        return self._tokens[-1]  # EOF

    def _advance(self) -> Token:
        tok = self._tokens[self._pos]
        self._pos += 1
        return tok

    def _expect(self, ttype: TokenType) -> Token:
        tok = self._current()
        if tok.type != ttype:
            raise ParseError(
                f"Expected {ttype.name} but got {tok.type.name} "
                f"({tok.value!r}) at position {tok.pos}"
            )
        return self._advance()

    def _match(self, *ttypes: TokenType) -> Optional[Token]:
        if self._current().type in ttypes:
            return self._advance()
        return None

    def _check(self, *ttypes: TokenType) -> bool:
        return self._current().type in ttypes

    def _at_end(self) -> bool:
        return self._current().type in (TokenType.EOF, TokenType.SEMICOLON)

    # ── Top-level dispatch ───────────────────────────────────────────────

    def parse(self) -> Any:
        tok = self._current()
        if tok.type == TokenType.SELECT:
            stmt = self._parse_select()
        elif tok.type == TokenType.SHOW:
            stmt = self._parse_show()
        elif tok.type == TokenType.DESCRIBE:
            stmt = self._parse_describe()
        elif tok.type == TokenType.CREATE:
            stmt = self._parse_create_view()
        elif tok.type == TokenType.EXIT:
            self._advance()
            stmt = ExitStatement()
        else:
            raise ParseError(
                f"Expected SELECT, SHOW, DESCRIBE, CREATE, or EXIT "
                f"but got {tok.type.name} ({tok.value!r})"
            )
        self._match(TokenType.SEMICOLON)
        return stmt

    # ── SHOW / DESCRIBE ──────────────────────────────────────────────────

    def _parse_show(self):
        self._expect(TokenType.SHOW)
        if self._match(TokenType.TABLES):
            return ShowTablesStatement()
        if self._match(TokenType.SCHEMA):
            name = self._expect(TokenType.IDENTIFIER).value
            return ShowSchemaStatement(table=name)
        raise ParseError("Expected TABLES or SCHEMA after SHOW")

    def _parse_describe(self):
        self._expect(TokenType.DESCRIBE)
        name = self._expect(TokenType.IDENTIFIER).value
        return DescribeStatement(table=name)

    # ── CREATE VIEW ──────────────────────────────────────────────────────

    def _parse_create_view(self):
        self._expect(TokenType.CREATE)
        self._expect(TokenType.VIEW)
        name = self._expect(TokenType.IDENTIFIER).value
        self._expect(TokenType.AS)
        query = self._parse_select()
        return CreateViewStatement(name=name, query=query)

    # ── SELECT ───────────────────────────────────────────────────────────

    def _parse_select(self) -> SelectStatement:
        self._expect(TokenType.SELECT)

        distinct = bool(self._match(TokenType.DISTINCT))
        select_items = self._parse_select_list()

        from_table: Optional[TableRef] = None
        joins: List[JoinClause] = []
        where = None
        group_by: List[Any] = []
        having = None
        order_by: List[OrderItem] = []
        limit: Optional[int] = None
        offset: Optional[int] = None

        if self._match(TokenType.FROM):
            from_table = self._parse_table_ref()
            while self._check(
                TokenType.JOIN, TokenType.INNER, TokenType.LEFT,
                TokenType.RIGHT, TokenType.CROSS,
            ):
                joins.append(self._parse_join())

        if self._match(TokenType.WHERE):
            where = self._parse_expression()

        if self._match(TokenType.GROUP):
            self._expect(TokenType.BY)
            group_by = self._parse_expression_list()

        if self._match(TokenType.HAVING):
            having = self._parse_expression()

        if self._match(TokenType.ORDER):
            self._expect(TokenType.BY)
            order_by = self._parse_order_list()

        if self._match(TokenType.LIMIT):
            limit = int(self._expect(TokenType.NUMBER).value)

        if self._match(TokenType.OFFSET):
            offset = int(self._expect(TokenType.NUMBER).value)

        return SelectStatement(
            select_items=select_items,
            from_table=from_table,
            joins=joins,
            where=where,
            group_by=group_by,
            having=having,
            order_by=order_by,
            limit=limit,
            offset=offset,
            distinct=distinct,
        )

    # ── Select list ──────────────────────────────────────────────────────

    def _parse_select_list(self) -> List[SelectItem]:
        items = [self._parse_select_item()]
        while self._match(TokenType.COMMA):
            items.append(self._parse_select_item())
        return items

    def _parse_select_item(self) -> SelectItem:
        # Handle *
        if self._check(TokenType.STAR):
            self._advance()
            alias = self._parse_optional_alias()
            return SelectItem(expr=Star(), alias=alias)

        # Handle alias.* (e.g. u.*)
        if (self._check(TokenType.IDENTIFIER)
                and self._peek(1).type == TokenType.DOT
                and self._peek(2).type == TokenType.STAR):
            table_alias = self._advance().value
            self._advance()  # dot
            self._advance()  # star
            return SelectItem(expr=Star(table_alias=table_alias), alias=None)

        expr = self._parse_expression()
        alias = self._parse_optional_alias()
        return SelectItem(expr=expr, alias=alias)

    def _parse_optional_alias(self) -> Optional[str]:
        if self._match(TokenType.AS):
            return self._expect(TokenType.IDENTIFIER).value
        # Implicit alias: identifier right after expression, but only if it's
        # not a keyword that starts a new clause
        if (self._check(TokenType.IDENTIFIER)
                and self._current().value.upper() not in (
                    "FROM", "WHERE", "GROUP", "HAVING", "ORDER",
                    "LIMIT", "OFFSET", "JOIN", "INNER", "LEFT",
                    "RIGHT", "CROSS", "ON", "AND", "OR",
                )):
            return self._advance().value
        return None

    # ── FROM / JOIN ──────────────────────────────────────────────────────

    def _parse_table_ref(self) -> TableRef:
        name = self._expect(TokenType.IDENTIFIER).value
        alias = None
        if (self._check(TokenType.IDENTIFIER)
                and self._current().value.upper() not in (
                    "WHERE", "GROUP", "HAVING", "ORDER", "LIMIT", "OFFSET",
                    "JOIN", "INNER", "LEFT", "RIGHT", "CROSS", "ON",
                )):
            alias = self._advance().value
        elif self._match(TokenType.AS):
            alias = self._expect(TokenType.IDENTIFIER).value
        return TableRef(name=name, alias=alias)

    def _parse_join(self) -> JoinClause:
        join_type = JoinType.INNER  # default

        if self._match(TokenType.CROSS):
            join_type = JoinType.CROSS
            self._expect(TokenType.JOIN)
        elif self._match(TokenType.LEFT):
            join_type = JoinType.LEFT
            self._match(TokenType.JOIN)  # LEFT JOIN or just LEFT
        elif self._match(TokenType.RIGHT):
            join_type = JoinType.RIGHT
            self._match(TokenType.JOIN)
        elif self._match(TokenType.INNER):
            join_type = JoinType.INNER
            self._match(TokenType.JOIN)
        else:
            self._expect(TokenType.JOIN)

        # Check for UNNEST(field) AS alias
        if self._check(TokenType.UNNEST):
            return self._parse_unnest_join(join_type)

        right = self._parse_table_ref()
        condition = None
        if self._match(TokenType.ON):
            condition = self._parse_expression()

        return JoinClause(join_type=join_type, right=right, condition=condition)

    def _parse_unnest_join(self, join_type: JoinType) -> JoinClause:
        self._expect(TokenType.UNNEST)
        self._expect(TokenType.LPAREN)
        field = self._parse_field_ref()
        self._expect(TokenType.RPAREN)
        self._expect(TokenType.AS)
        alias = self._expect(TokenType.IDENTIFIER).value
        return JoinClause(
            join_type=join_type,
            right=UnnestRef(field=field, alias=alias),
        )

    # ── ORDER BY ─────────────────────────────────────────────────────────

    def _parse_order_list(self) -> List[OrderItem]:
        items = [self._parse_order_item()]
        while self._match(TokenType.COMMA):
            items.append(self._parse_order_item())
        return items

    def _parse_order_item(self) -> OrderItem:
        expr = self._parse_expression()
        descending = False
        if self._match(TokenType.DESC):
            descending = True
        elif self._match(TokenType.ASC):
            descending = False
        return OrderItem(expr=expr, descending=descending)

    # ── Expressions (precedence climbing) ────────────────────────────────

    def _parse_expression(self) -> Any:
        return self._parse_or()

    def _parse_or(self) -> Any:
        left = self._parse_and()
        while self._match(TokenType.OR):
            right = self._parse_and()
            left = LogicalOp(left=left, op="OR", right=right)
        return left

    def _parse_and(self) -> Any:
        left = self._parse_not()
        while self._match(TokenType.AND):
            right = self._parse_not()
            left = LogicalOp(left=left, op="AND", right=right)
        return left

    def _parse_not(self) -> Any:
        if self._match(TokenType.NOT):
            operand = self._parse_not()
            return UnaryOp(op="NOT", operand=operand)
        return self._parse_comparison()

    def _parse_comparison(self) -> Any:
        left = self._parse_addition()

        # IS [NOT] NULL
        if self._check(TokenType.IS):
            self._advance()
            negated = bool(self._match(TokenType.NOT))
            self._expect(TokenType.NULL)
            return IsNull(expr=left, negated=negated)

        # [NOT] BETWEEN low AND high
        not_prefix = False
        if self._check(TokenType.NOT) and self._peek(1).type == TokenType.BETWEEN:
            self._advance()
            not_prefix = True
        if self._match(TokenType.BETWEEN):
            low = self._parse_addition()
            self._expect(TokenType.AND)
            high = self._parse_addition()
            return BetweenExpr(expr=left, low=low, high=high, negated=not_prefix)

        # [NOT] IN (...)
        not_prefix = False
        if self._check(TokenType.NOT) and self._peek(1).type == TokenType.IN:
            self._advance()
            not_prefix = True
        if self._match(TokenType.IN):
            self._expect(TokenType.LPAREN)
            values = self._parse_expression_list()
            self._expect(TokenType.RPAREN)
            return InList(expr=left, values=values, negated=not_prefix)

        # [NOT] LIKE pattern
        not_prefix = False
        if self._check(TokenType.NOT) and self._peek(1).type == TokenType.LIKE:
            self._advance()
            not_prefix = True
        if self._match(TokenType.LIKE):
            pattern = self._parse_addition()
            op = "NOT LIKE" if not_prefix else "LIKE"
            return BinaryOp(left=left, op=op, right=pattern)

        # Standard comparisons
        op_map = {
            TokenType.EQ: "=",
            TokenType.NEQ: "!=",
            TokenType.LT: "<",
            TokenType.GT: ">",
            TokenType.LTE: "<=",
            TokenType.GTE: ">=",
        }
        for ttype, op_str in op_map.items():
            if self._match(ttype):
                right = self._parse_addition()
                return BinaryOp(left=left, op=op_str, right=right)

        return left

    def _parse_addition(self) -> Any:
        left = self._parse_multiplication()
        while self._check(TokenType.PLUS, TokenType.MINUS):
            op = "+" if self._current().type == TokenType.PLUS else "-"
            self._advance()
            right = self._parse_multiplication()
            left = BinaryOp(left=left, op=op, right=right)
        return left

    def _parse_multiplication(self) -> Any:
        left = self._parse_unary()
        while self._check(TokenType.STAR, TokenType.SLASH, TokenType.PERCENT):
            tok = self._advance()
            op = {"*": "*", "/": "/", "%": "%"}.get(tok.value, tok.value)
            # Map token types
            if tok.type == TokenType.STAR:
                op = "*"
            elif tok.type == TokenType.SLASH:
                op = "/"
            elif tok.type == TokenType.PERCENT:
                op = "%"
            right = self._parse_unary()
            left = BinaryOp(left=left, op=op, right=right)
        return left

    def _parse_unary(self) -> Any:
        if self._match(TokenType.MINUS):
            operand = self._parse_unary()
            return UnaryOp(op="-", operand=operand)
        return self._parse_primary()

    def _parse_primary(self) -> Any:
        tok = self._current()

        # Parenthesized expression
        if tok.type == TokenType.LPAREN:
            self._advance()
            expr = self._parse_expression()
            self._expect(TokenType.RPAREN)
            return expr

        # NULL literal
        if tok.type == TokenType.NULL:
            self._advance()
            return Literal(value=None)

        # Boolean literals
        if tok.type == TokenType.TRUE:
            self._advance()
            return Literal(value=True)
        if tok.type == TokenType.FALSE:
            self._advance()
            return Literal(value=False)

        # Number literal
        if tok.type == TokenType.NUMBER:
            self._advance()
            val = float(tok.value) if "." in tok.value else int(tok.value)
            return Literal(value=val)

        # String literal
        if tok.type == TokenType.STRING:
            self._advance()
            return Literal(value=tok.value)

        # STAR (appears in COUNT(*) etc.)
        if tok.type == TokenType.STAR:
            self._advance()
            return Star()

        # Identifier — could be function call or field ref
        if tok.type == TokenType.IDENTIFIER:
            return self._parse_identifier_or_function()

        raise ParseError(
            f"Unexpected token {tok.type.name} ({tok.value!r}) at position {tok.pos}"
        )

    def _parse_identifier_or_function(self) -> Any:
        name_tok = self._advance()
        name = name_tok.value

        # Function call: NAME(
        if self._check(TokenType.LPAREN):
            self._advance()
            func_name = name.upper()

            distinct = False
            args: List[Any] = []

            if self._check(TokenType.RPAREN):
                pass  # no args
            elif self._check(TokenType.STAR):
                args.append(Star())
                self._advance()
            else:
                if self._match(TokenType.DISTINCT):
                    distinct = True
                args = self._parse_expression_list()

            self._expect(TokenType.RPAREN)
            return FunctionCall(name=func_name, args=args, distinct=distinct)

        # Dotted field reference: a.b.c
        parts = [name]
        while self._match(TokenType.DOT):
            if self._check(TokenType.IDENTIFIER):
                parts.append(self._advance().value)
            elif self._check(TokenType.STAR):
                # This handles t.* in expressions (shouldn't usually appear
                # outside select list, but be lenient)
                self._advance()
                return Star(table_alias=name)
            else:
                raise ParseError(
                    f"Expected identifier after '.' at position {self._current().pos}"
                )

        return FieldRef(parts=parts)

    def _parse_field_ref(self) -> FieldRef:
        """Parse a dotted field reference specifically."""
        parts = [self._expect(TokenType.IDENTIFIER).value]
        while self._match(TokenType.DOT):
            parts.append(self._expect(TokenType.IDENTIFIER).value)
        return FieldRef(parts=parts)

    def _parse_expression_list(self) -> List[Any]:
        exprs = [self._parse_expression()]
        while self._match(TokenType.COMMA):
            exprs.append(self._parse_expression())
        return exprs


def parse_sql(sql: str) -> Any:
    """Tokenize + parse a SQL string into an AST node."""
    tokens = tokenize(sql)
    parser = Parser(tokens)
    return parser.parse()
