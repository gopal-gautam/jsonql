"""
SQL tokenizer — splits a SQL string into a flat list of tokens.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum, auto
from typing import List

from jsonsql.errors import ParseError


class TokenType(Enum):
    # Keywords
    SELECT = auto()
    FROM = auto()
    WHERE = auto()
    AND = auto()
    OR = auto()
    NOT = auto()
    IN = auto()
    LIKE = auto()
    IS = auto()
    NULL = auto()
    BETWEEN = auto()
    CASE = auto()
    WHEN = auto()
    THEN = auto()
    ELSE = auto()
    END = auto()
    AS = auto()
    ON = auto()
    JOIN = auto()
    INNER = auto()
    LEFT = auto()
    RIGHT = auto()
    CROSS = auto()
    UNNEST = auto()
    ORDER = auto()
    BY = auto()
    ASC = auto()
    DESC = auto()
    LIMIT = auto()
    OFFSET = auto()
    GROUP = auto()
    HAVING = auto()
    DISTINCT = auto()
    TRUE = auto()
    FALSE = auto()
    CREATE = auto()
    VIEW = auto()
    SHOW = auto()
    TABLES = auto()
    DESCRIBE = auto()
    SCHEMA = auto()
    EXIT = auto()

    # Literals / identifiers
    NUMBER = auto()
    STRING = auto()
    IDENTIFIER = auto()

    # Symbols
    STAR = auto()        # *
    COMMA = auto()       # ,
    DOT = auto()         # .
    LPAREN = auto()      # (
    RPAREN = auto()      # )
    EQ = auto()          # =
    NEQ = auto()         # != or <>
    LT = auto()          # <
    GT = auto()          # >
    LTE = auto()         # <=
    GTE = auto()         # >=
    PLUS = auto()        # +
    MINUS = auto()       # -
    SLASH = auto()       # /
    PERCENT = auto()     # %
    SEMICOLON = auto()   # ;

    EOF = auto()


@dataclass
class Token:
    type: TokenType
    value: str
    pos: int  # character offset in source

    def __repr__(self) -> str:
        return f"Token({self.type.name}, {self.value!r})"


# Map keyword strings to token types
_KEYWORDS = {t.name: t for t in TokenType if t.value <= TokenType.EXIT.value}

# Regex patterns in priority order
_PATTERNS: List[tuple] = [
    # Whitespace (skip)
    (r"[ \t\r\n]+", None),
    # Single-line comment
    (r"--[^\n]*", None),
    # Multi-char operators
    (r"!=", TokenType.NEQ),
    (r"<>", TokenType.NEQ),
    (r"<=", TokenType.LTE),
    (r">=", TokenType.GTE),
    # Single-char operators
    (r"\*", TokenType.STAR),
    (r",", TokenType.COMMA),
    (r"\.", TokenType.DOT),
    (r"\(", TokenType.LPAREN),
    (r"\)", TokenType.RPAREN),
    (r"=", TokenType.EQ),
    (r"<", TokenType.LT),
    (r">", TokenType.GT),
    (r"\+", TokenType.PLUS),
    (r"-", TokenType.MINUS),
    (r"/", TokenType.SLASH),
    (r"%", TokenType.PERCENT),
    (r";", TokenType.SEMICOLON),
    # String literals (single-quoted)
    (r"'(?:[^'\\]|\\.)*'", TokenType.STRING),
    # Numbers (int and float)
    (r"\d+(?:\.\d+)?", TokenType.NUMBER),
    # Identifiers / keywords
    (r"[A-Za-z_][A-Za-z0-9_]*", TokenType.IDENTIFIER),
]

_COMPILED = [(re.compile(p), t) for p, t in _PATTERNS]


def tokenize(sql: str) -> List[Token]:
    tokens: List[Token] = []
    pos = 0
    length = len(sql)

    while pos < length:
        matched = False
        for regex, ttype in _COMPILED:
            m = regex.match(sql, pos)
            if m:
                text = m.group(0)
                if ttype is not None:
                    if ttype == TokenType.IDENTIFIER:
                        # Check if it's a keyword
                        kw = _KEYWORDS.get(text.upper())
                        if kw:
                            tokens.append(Token(kw, text, pos))
                        else:
                            tokens.append(Token(TokenType.IDENTIFIER, text, pos))
                    elif ttype == TokenType.STRING:
                        # Strip surrounding quotes
                        tokens.append(Token(ttype, text[1:-1], pos))
                    else:
                        tokens.append(Token(ttype, text, pos))
                pos = m.end()
                matched = True
                break

        if not matched:
            raise ParseError(
                f"Unexpected character {sql[pos]!r} at position {pos}"
            )

    tokens.append(Token(TokenType.EOF, "", pos))
    return tokens
