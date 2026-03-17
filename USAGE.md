# JsonSQL — Usage Guide

Query JSON files using SQL syntax. Treats JSON arrays as tables, supports
nested field access, JOINs, aggregates, UNNEST, views, and more.

**Zero dependencies** — pure Python 3.8+.

---

## Table of Contents

1. [Quick Start](#quick-start)
2. [CLI Reference](#cli-reference)
3. [Interactive Shell](#interactive-shell)
4. [Using as a Python Library](#using-as-a-python-library)
5. [JSON Format Support](#json-format-support)
6. [SQL Features](#sql-features)
7. [Built-in Functions](#built-in-functions)
8. [Creating Plugins](#creating-plugins)
9. [Architecture Overview](#architecture-overview)

---

## Quick Start

```bash
# One-shot query on a multi-collection JSON file
python jsonsql.py data.json "SELECT name, age FROM users WHERE age > 30"

# Query a plain JSON array (auto-detected, default table name is 'data')
python jsonsql.py people.json "SELECT * FROM data"

# Give the array a custom table name
python jsonsql.py people.json --table people "SELECT * FROM people"

# Interactive shell
python jsonsql.py data.json
```

---

## CLI Reference

```
usage: jsonsql [-h] [--table NAME] [--format {table,json,csv,raw}]
               [--plugins [DIR ...]]
               file [query]
```

### Positional Arguments

| Argument | Description |
|----------|-------------|
| `file`   | Path to the JSON file to query |
| `query`  | SQL query to execute (optional — omit for interactive shell) |

### Optional Flags

| Flag | Short | Description |
|------|-------|-------------|
| `--table NAME` | `-t` | Table name for JSON files that are a top-level array. Defaults to `data`. |
| `--format FMT` | `-f` | Output format: `table` (default), `json`, `csv`, `raw` |
| `--plugins DIR [DIR ...]` | | Extra directories containing plugin modules |

### Examples

```bash
# Table output (default)
python jsonsql.py data.json "SELECT name, age FROM users"

# CSV output
python jsonsql.py data.json -f csv "SELECT name, age FROM users"

# JSON output
python jsonsql.py data.json -f json "SELECT name, age FROM users"

# Raw JSON (compact, no pretty-print)
python jsonsql.py data.json -f raw "SELECT name, age FROM users"

# Array JSON with custom table name
python jsonsql.py employees.json -t employees "SELECT * FROM employees WHERE active = true"

# Load plugins from a custom directory
python jsonsql.py data.json --plugins ./my_plugins "SELECT CUSTOM_FN(name) FROM users"
```

You can also use the module form:

```bash
python -m jsonsql data.json "SELECT * FROM users"
```

---

## Interactive Shell

Launch the shell by omitting the query argument:

```bash
python jsonsql.py data.json
```

You will see:

```
JsonSQL v1.0 — loaded 2 table(s): users, orders

Commands:
  SHOW TABLES             List available tables
  DESCRIBE <table>        Show fields and types
  SHOW SCHEMA <table>     Same as DESCRIBE
  SELECT ...              Run a SQL query
  CREATE VIEW <n> AS ...  Create a virtual view
  EXIT                    Quit the shell

Tip: end queries with ; or press Enter on single-line commands.

jsonsql>
```

### Shell Features

- **Arrow key history** — press Up/Down to cycle through previous queries
  (requires the `readline` module, included on Linux/macOS, available via
  `pyreadline3` on Windows).
- **Multi-line queries** — if a line does not end with `;`, the shell waits
  for more input.  The prompt changes to `      ->`.
- **Meta-commands** — `SHOW TABLES`, `DESCRIBE table`, and `EXIT` execute
  immediately without needing a `;`.

### Shell Session Example

```sql
jsonsql> SHOW TABLES
table_name | row_count
-----------+----------
users      | 7
orders     | 6
(2 rows)

jsonsql> DESCRIBE users
field           | type
----------------+---------
id              | integer
name            | string
age             | integer
department      | string
address.city    | string
address.country | string
skills          | array
(7 rows)

jsonsql> SELECT name, age FROM users
      -> WHERE age >= 30
      -> ORDER BY age DESC;
name | age
-----+----
David| 50
Mike | 45
Alex | 35
Anna | 32
(4 rows)

jsonsql> CREATE VIEW seniors AS SELECT * FROM users WHERE age >= 40;
status
-------------------------------
View `seniors` created.

jsonsql> SELECT name FROM seniors;
name
-----
Mike
David
(2 rows)

jsonsql> EXIT
Bye!
```

---

## Using as a Python Library

### Installation

Copy the `jsonsql/` package directory into your project, or add it to your
`PYTHONPATH`.

### Basic Usage

```python
from jsonsql import JsonSQLEngine

# Load from a file
engine = JsonSQLEngine("data.json")

# Formatted table string
print(engine.query("SELECT name, age FROM users WHERE age > 30"))

# Raw dict result (for programmatic use)
result = engine.query_raw("SELECT name, age FROM users")
# result = {"columns": ["name", "age"], "rows": [{"name": "Anna", "age": 32}, ...]}
```

### Querying a Top-Level Array File

```python
# File contains: [{"id": 1, "name": "Alice"}, ...]
engine = JsonSQLEngine("people.json", table_name="people")
print(engine.query("SELECT * FROM people"))
```

### Querying In-Memory Data

```python
from jsonsql import JsonSQLEngine

# Pass a dict with named collections
data = {
    "products": [
        {"id": 1, "name": "Widget", "price": 9.99},
        {"id": 2, "name": "Gadget", "price": 24.99},
    ]
}
engine = JsonSQLEngine(data)
print(engine.query("SELECT name, price FROM products WHERE price < 20"))

# Pass a plain list — give it a table name
items = [{"x": 1}, {"x": 2}, {"x": 3}]
engine = JsonSQLEngine(items, table_name="items")
print(engine.query("SELECT * FROM items WHERE x > 1"))
```

### Output Formats

```python
engine = JsonSQLEngine("data.json")

# Default: table
print(engine.query("SELECT * FROM users"))

# Override per-query
print(engine.query("SELECT * FROM users", output_format="json"))
print(engine.query("SELECT * FROM users", output_format="csv"))

# Or set default at construction time
engine = JsonSQLEngine("data.json", output_format="json")
```

### Working with Raw Results

```python
engine = JsonSQLEngine("data.json")
result = engine.query_raw("SELECT name, age FROM users")

for row in result["rows"]:
    print(f"{row['name']} is {row['age']} years old")

# Also available after query()
engine.query("SELECT * FROM users")
print(engine.raw_result["columns"])  # ['id', 'name', 'age', ...]
```

### Available Tables

```python
engine = JsonSQLEngine("data.json")
print(engine.tables)  # ['users', 'orders']
```

### Error Handling

```python
from jsonsql import JsonSQLEngine
from jsonsql.errors import (
    JsonSQLError,       # base class
    ParseError,         # SQL syntax errors
    ExecutionError,     # runtime errors
    TableNotFoundError, # unknown table
    FieldNotFoundError, # unknown field (with "Did you mean?" suggestions)
    FunctionNotFoundError,
)

engine = JsonSQLEngine("data.json")

try:
    engine.query("SELECT ages FROM users")
except FieldNotFoundError as e:
    print(e)  # Unknown field `ages` in table `users`. Did you mean `age`?
except JsonSQLError as e:
    print(f"Query failed: {e}")
```

### Views (Session-Scoped)

```python
engine = JsonSQLEngine("data.json")

# Create a view
engine.query("CREATE VIEW adults AS SELECT * FROM users WHERE age >= 18")

# Query the view
print(engine.query("SELECT name FROM adults ORDER BY name"))
```

---

## JSON Format Support

JsonSQL handles multiple JSON structures automatically:

### 1. Dict of Arrays (Multi-Table)

The most common format. Each top-level key with an array value becomes a table.

```json
{
  "users":  [{"id": 1, "name": "John"}, ...],
  "orders": [{"id": 101, "user_id": 1, "total": 250}, ...]
}
```

```sql
SELECT * FROM users;
SELECT * FROM orders;
SELECT u.name, o.total FROM users u JOIN orders o ON u.id = o.user_id;
```

### 2. Plain Array (Single Table)

A JSON file that is just an array of objects. Use `--table` (CLI) or
`table_name=` (Python) to name it. Defaults to `data`.

```json
[
  {"id": 1, "name": "Alice", "score": 95},
  {"id": 2, "name": "Bob",   "score": 82}
]
```

```bash
python jsonsql.py scores.json -t scores "SELECT * FROM scores"
python jsonsql.py scores.json "SELECT * FROM data"   # default name
```

### 3. Flat Object (Single Row)

A JSON file with a single object (no arrays) becomes a one-row table.

```json
{"version": "1.2.3", "build": 42, "debug": true}
```

```bash
python jsonsql.py config.json "SELECT * FROM data"
```

### 4. Array of Scalars

```json
[10, 20, 30, 40, 50]
```

Each scalar is wrapped as `{"value": <x>}`:

```bash
python jsonsql.py numbers.json "SELECT value FROM data WHERE value > 25"
```

---

## SQL Features

### SELECT with Aliases

```sql
SELECT name AS full_name, age FROM users;
SELECT DISTINCT department FROM users;
```

### WHERE Clause

```sql
-- Comparison operators
SELECT * FROM users WHERE age > 30;
SELECT * FROM users WHERE age >= 18 AND age <= 65;
SELECT * FROM users WHERE name != 'John';

-- LIKE (% = any chars, _ = single char)
SELECT * FROM users WHERE name LIKE 'A%';
SELECT * FROM users WHERE name NOT LIKE '%son';

-- IN
SELECT * FROM users WHERE department IN ('Engineering', 'Marketing');

-- BETWEEN
SELECT * FROM users WHERE age BETWEEN 25 AND 35;

-- IS NULL / IS NOT NULL
SELECT * FROM users WHERE phone IS NULL;
SELECT * FROM users WHERE phone IS NOT NULL;

-- Boolean logic
SELECT * FROM users WHERE age > 30 AND department = 'Engineering';
SELECT * FROM users WHERE age > 50 OR department = 'Sales';
SELECT * FROM users WHERE NOT (age < 18);
```

### Nested Field Access (Dot Notation)

```sql
SELECT name, address.city, address.country FROM users;
SELECT * FROM users WHERE address.country = 'Australia';
```

### UNNEST (Array Flattening)

```sql
-- Expand an array field into rows
SELECT name, skill
FROM users
CROSS JOIN UNNEST(skills) AS skill;

-- Expand nested object arrays
SELECT o.id, i.product, i.qty
FROM orders o
CROSS JOIN UNNEST(o.items) AS i;
```

### JOINs

```sql
-- INNER JOIN
SELECT u.name, o.total
FROM users u
JOIN orders o ON u.id = o.user_id;

-- LEFT JOIN
SELECT u.name, o.total
FROM users u
LEFT JOIN orders o ON u.id = o.user_id;

-- CROSS JOIN
SELECT u.name, o.id
FROM users u
CROSS JOIN orders o;
```

### Aggregates and GROUP BY

```sql
SELECT COUNT(*) AS total_users FROM users;
SELECT department, COUNT(*) AS total, AVG(age) AS avg_age
FROM users GROUP BY department;
```

### HAVING

```sql
SELECT department, COUNT(*) AS total
FROM users
GROUP BY department
HAVING COUNT(*) > 1;
```

### ORDER BY

```sql
SELECT name, age FROM users ORDER BY age DESC;
SELECT name, age FROM users ORDER BY department ASC, age DESC;
```

### LIMIT and OFFSET

```sql
SELECT * FROM users LIMIT 5;
SELECT * FROM users LIMIT 10 OFFSET 20;
```

### Computed Columns

```sql
SELECT name, age, age + 5 AS age_in_5_years FROM users;
SELECT name, age * 12 AS age_in_months FROM users;
```

### CREATE VIEW

```sql
CREATE VIEW adult_users AS SELECT * FROM users WHERE age >= 18;
SELECT name FROM adult_users ORDER BY name;
```

### Comments

```sql
-- This is a comment
SELECT name FROM users; -- inline comments work too
```

---

## Built-in Functions

### Aggregate Functions

| Function | Description |
|----------|-------------|
| `COUNT(*)` | Count all rows |
| `COUNT(field)` | Count non-NULL values |
| `COUNT(DISTINCT field)` | Count unique non-NULL values |
| `SUM(field)` | Sum of numeric values |
| `AVG(field)` | Average of numeric values |
| `MIN(field)` | Minimum value |
| `MAX(field)` | Maximum value |
| `GROUP_CONCAT(field)` | Concatenate values (from example plugin) |

### String Functions

| Function | Example | Description |
|----------|---------|-------------|
| `UPPER(s)` | `UPPER(name)` → `"JOHN"` | Uppercase |
| `LOWER(s)` | `LOWER(name)` → `"john"` | Lowercase |
| `LENGTH(s)` | `LENGTH(name)` → `4` | String length |
| `TRIM(s)` | `TRIM(name)` | Strip whitespace |
| `LTRIM(s)` | `LTRIM(name)` | Strip leading whitespace |
| `RTRIM(s)` | `RTRIM(name)` | Strip trailing whitespace |
| `SUBSTR(s, start, len)` | `SUBSTR(name, 1, 3)` → `"Joh"` | Substring (1-based) |
| `REPLACE(s, old, new)` | `REPLACE(name, 'o', '0')` | String replace |
| `CONCAT(a, b, ...)` | `CONCAT(first, ' ', last)` | Concatenate strings |
| `REVERSE(s)` | `REVERSE(name)` → `"nhoJ"` | Reverse (example plugin) |

### Numeric Functions

| Function | Description |
|----------|-------------|
| `ABS(x)` | Absolute value |
| `ROUND(x, n)` | Round to *n* decimal places |
| `CEIL(x)` | Ceiling |
| `FLOOR(x)` | Floor |

### Null-Handling Functions

| Function | Description |
|----------|-------------|
| `COALESCE(a, b, ...)` | First non-NULL argument |
| `IFNULL(val, default)` | *val* if not NULL, else *default* |

### JSON Functions

| Function | Example | Description |
|----------|---------|-------------|
| `JSON_EXTRACT(obj, path)` | `JSON_EXTRACT(meta, '$.a.b')` | Extract nested value |
| `JSON_TYPE(val)` | `JSON_TYPE(skills)` → `"list"` | Python type name |
| `JSON_LENGTH(val)` | `JSON_LENGTH(skills)` → `3` | Length of array/object |
| `JSON_KEYS(obj)` | `JSON_KEYS(address)` | Keys of a dict |

### Type Conversion

| Function | Description |
|----------|-------------|
| `CAST_INT(x)` | Convert to integer |
| `CAST_FLOAT(x)` | Convert to float |
| `CAST_STR(x)` | Convert to string |

---

## Creating Plugins

The plugin system lets you add custom functions and output formatters without
modifying the core code.

### Plugin Structure

A plugin is a Python file with a `register(registry)` function:

```python
# my_plugin.py

def register(registry):
    """Called once when JsonSQL loads plugins."""

    # Add a scalar function (called once per row)
    registry.add_scalar("DOUBLE", lambda x: x * 2 if x is not None else None)

    # Add an aggregate function (receives list of column values)
    def median(values, distinct=False):
        nums = sorted(v for v in values if v is not None)
        if distinct:
            nums = sorted(set(nums))
        if not nums:
            return None
        mid = len(nums) // 2
        if len(nums) % 2 == 0:
            return (nums[mid - 1] + nums[mid]) / 2
        return nums[mid]

    registry.add_aggregate("MEDIAN", median)

    # Add a custom output formatter
    def format_markdown(result):
        cols = result.get("columns", [])
        rows = result.get("rows", [])
        if not cols:
            return "(no results)"
        lines = []
        lines.append("| " + " | ".join(cols) + " |")
        lines.append("| " + " | ".join("---" for _ in cols) + " |")
        for row in rows:
            vals = [str(row.get(c, "")) for c in cols]
            lines.append("| " + " | ".join(vals) + " |")
        return "\n".join(lines)

    registry.add_formatter("markdown", format_markdown)
```

### Plugin Registry API

The `registry` object passed to `register()` exposes three methods:

| Method | Signature | Description |
|--------|-----------|-------------|
| `add_scalar` | `(name: str, fn: Callable)` | Register a per-row function |
| `add_aggregate` | `(name: str, fn: Callable)` | Register a group function |
| `add_formatter` | `(name: str, fn: Callable)` | Register an output format |

### Scalar Function Signature

```python
def my_func(arg1, arg2=None, ...):
    """Receives evaluated expression values, returns a single value."""
    return result
```

Called as: `SELECT MY_FUNC(field1, field2) FROM table`

### Aggregate Function Signature

```python
def my_agg(values: list, distinct: bool = False):
    """
    Receives a list of all values in the group.
    `distinct` is True when called as MY_AGG(DISTINCT field).
    Must return a single value.
    """
    return result
```

Called as: `SELECT MY_AGG(field) FROM table GROUP BY other_field`

### Formatter Function Signature

```python
def my_formatter(result: dict) -> str:
    """
    Receives: {"columns": ["col1", "col2"], "rows": [{"col1": v, ...}, ...]}
    Must return a formatted string.
    """
    return formatted_output
```

Used as: `python jsonsql.py data.json -f markdown "SELECT * FROM users"`

### Loading Plugins

**Built-in plugins** — drop `.py` files into `jsonsql/plugins/`.  They are
auto-discovered on engine startup.

**External plugins** — pass directories via CLI or constructor:

```bash
python jsonsql.py data.json --plugins ./my_plugins ./shared_plugins "SELECT ..."
```

```python
engine = JsonSQLEngine("data.json", plugin_dirs=["./my_plugins"])
```

### Full Example: Statistics Plugin

```python
# stats_plugin.py
import math

def register(registry):
    def stdev(values, distinct=False):
        nums = [v for v in values if v is not None]
        if distinct:
            nums = list(set(nums))
        if len(nums) < 2:
            return None
        mean = sum(nums) / len(nums)
        variance = sum((x - mean) ** 2 for x in nums) / (len(nums) - 1)
        return math.sqrt(variance)

    def variance(values, distinct=False):
        nums = [v for v in values if v is not None]
        if distinct:
            nums = list(set(nums))
        if len(nums) < 2:
            return None
        mean = sum(nums) / len(nums)
        return sum((x - mean) ** 2 for x in nums) / (len(nums) - 1)

    registry.add_aggregate("STDEV", stdev)
    registry.add_aggregate("VARIANCE", variance)
    registry.add_scalar("SQRT", lambda x: math.sqrt(x) if x is not None and x >= 0 else None)
    registry.add_scalar("LOG", lambda x: math.log(x) if x is not None and x > 0 else None)
    registry.add_scalar("POW", lambda x, n: math.pow(x, n) if x is not None else None)
```

Usage:

```sql
SELECT department, AVG(age), STDEV(age) AS age_stdev
FROM users
GROUP BY department;
```

---

## Architecture Overview

```
┌─────────────────────────────────────────────────┐
│                   CLI / Shell                    │
│                   (cli.py)                       │
└──────────────────────┬──────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────┐
│               JsonSQLEngine                      │
│               (engine.py)                        │
│  - Loads JSON (dict, list, file)                │
│  - Normalises to {name: [rows]} dict            │
│  - Orchestrates parse → execute → format        │
└──────┬──────────────┬───────────────┬───────────┘
       │              │               │
       ▼              ▼               ▼
┌────────────┐ ┌─────────────┐ ┌─────────────┐
│  Tokenizer │ │  Executor   │ │  Formatter  │
│ (tokenizer)│ │ (executor)  │ │ (formatter) │
│            │ │             │ │             │
│ SQL string │ │ AST → rows  │ │ rows → str  │
│  → tokens  │ │             │ │             │
└─────┬──────┘ └──────┬──────┘ └──────┬──────┘
      │               │               │
      ▼               │               │
┌────────────┐        │               │
│   Parser   │        │               │
│  (parser)  │        │               │
│            │        │               │
│ tokens →   │        │               │
│   AST      │        │               │
└────────────┘        │               │
                      ▼               │
              ┌──────────────┐        │
              │  Functions   │        │
              │ (functions)  │        │
              │              │        │
              │ Scalar &     │        │
              │ Aggregate    │        │
              │ registry     │◄───────┤
              └──────┬───────┘        │
                     │                │
                     ▼                │
              ┌──────────────┐        │
              │   Plugins    │────────┘
              │  (plugins/)  │
              │              │
              │ Auto-loaded  │
              │ on startup   │
              └──────────────┘
```

### Key Design Decisions

1. **Everything is a dict of arrays** — the engine normalises any JSON input
   into `{table_name: [row_dicts]}` before querying.  This single mental model
   powers all features.

2. **Pluggable registries** — functions and formatters are looked up by name
   from global dicts.  Plugins just call `register_*()` to add entries.

3. **Clean AST boundary** — the parser produces pure dataclass AST nodes
   (`ast_nodes.py`).  The executor pattern-matches on node types.  This makes
   it straightforward to add new syntax: define a node, teach the parser to
   emit it, teach the executor to handle it.

4. **Dot notation everywhere** — nested JSON access uses `address.city` style
   both in user-facing SQL and internally in row dicts (joined tables get
   `alias.field` keys).

5. **Graceful NULL handling** — missing keys return `None` instead of crashing.
   NULL propagation follows SQL conventions in comparisons and arithmetic.
