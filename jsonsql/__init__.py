"""
JsonSQL - Query JSON files using SQL syntax.

A pluggable engine that treats JSON arrays as tables, supports nested field
access via dot notation, UNNEST for array expansion, JOINs across collections,
aggregates, and more.
"""

__version__ = "1.0.0"

from jsonsql.engine import JsonSQLEngine  # noqa: F401
