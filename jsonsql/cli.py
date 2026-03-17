"""
CLI entry point — supports both one-shot and interactive modes.

Usage:
    # Multi-collection JSON (dict of arrays)
    python -m jsonsql data.json "SELECT name FROM users"

    # Flat array JSON — auto-detected, uses default table name 'data'
    python -m jsonsql people.json "SELECT name FROM data"

    # Flat array JSON — supply a custom table name
    python -m jsonsql people.json --table people "SELECT name FROM people"

    # Interactive shell
    python -m jsonsql data.json

    # Output formats
    python -m jsonsql data.json "SELECT * FROM users" --format csv
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from jsonsql.engine import JsonSQLEngine
from jsonsql.errors import JsonSQLError


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="jsonsql",
        description=(
            "Query JSON files using SQL syntax.\n\n"
            "Supports both dict-of-arrays JSON (multiple tables) and\n"
            "plain arrays (single table, use --table to name it)."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "examples:\n"
            '  jsonsql data.json "SELECT * FROM users"\n'
            '  jsonsql people.json --table people "SELECT name FROM people"\n'
            '  jsonsql data.json --format csv "SELECT name, age FROM users"\n'
            "  jsonsql data.json                       # interactive shell\n"
        ),
    )
    p.add_argument("file", help="Path to JSON file")
    p.add_argument("query", nargs="?", default=None, help="SQL query to execute")
    p.add_argument(
        "--table", "-t",
        default=None,
        metavar="NAME",
        help=(
            "Table name for JSON files that are a top-level array. "
            "Defaults to 'data' if the file is a plain array."
        ),
    )
    p.add_argument(
        "--format", "-f",
        choices=["table", "json", "csv", "raw"],
        default="table",
        help="Output format (default: table)",
    )
    p.add_argument(
        "--plugins",
        nargs="*",
        default=None,
        metavar="DIR",
        help="Extra plugin directories to load",
    )
    return p


def main(argv=None) -> int:
    parser = build_parser()
    args, remaining = parser.parse_known_args(argv)

    # If argparse couldn't place the query positional (common when flags
    # appear between file and query), pick it up from remaining.
    if args.query is None and remaining:
        args.query = " ".join(remaining)
    elif args.query and remaining:
        # query was captured but there are leftover tokens — join them
        args.query = args.query + " " + " ".join(remaining)

    json_path = Path(args.file)
    if not json_path.exists():
        print(f"Error: File not found: {json_path}", file=sys.stderr)
        return 1

    try:
        engine = JsonSQLEngine(
            json_path,
            table_name=args.table,
            output_format=args.format,
            plugin_dirs=args.plugins,
        )
    except Exception as e:
        print(f"Error loading JSON: {e}", file=sys.stderr)
        return 1

    if args.query:
        return _run_query(engine, args.query, args.format)

    return _interactive(engine, args.format)


def _run_query(engine: JsonSQLEngine, sql: str, fmt: str) -> int:
    try:
        output = engine.query(sql, output_format=fmt)
        print(output)
        return 0
    except SystemExit:
        return 0
    except JsonSQLError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


def _interactive(engine: JsonSQLEngine, fmt: str) -> int:
    table_list = ", ".join(engine.tables)
    print(f"JsonSQL v1.0 — loaded {len(engine.tables)} table(s): {table_list}")
    print()
    print("Commands:")
    print("  SHOW TABLES             List available tables")
    print("  DESCRIBE <table>        Show fields and types")
    print("  SHOW SCHEMA <table>     Same as DESCRIBE")
    print("  SELECT ...              Run a SQL query")
    print("  CREATE VIEW <n> AS ...  Create a virtual view")
    print("  EXIT                    Quit the shell")
    print()
    print("Tip: end queries with ; or press Enter on single-line commands.")
    print()

    # Try readline for history / arrow-key support
    try:
        import readline  # noqa: F401 — import enables arrow keys + history
    except ImportError:
        pass

    buf = ""
    while True:
        try:
            prompt = "jsonsql> " if not buf else "      -> "
            line = input(prompt)
        except (EOFError, KeyboardInterrupt):
            print("\nBye!")
            return 0

        stripped = line.strip()
        if not stripped:
            continue

        buf += (" " if buf else "") + stripped

        # Execute when we see a semicolon or it's a complete single-line command
        if buf.rstrip().endswith(";") or _is_complete_command(buf):
            try:
                output = engine.query(buf, output_format=fmt)
                print(output)
                print()
            except SystemExit:
                print("Bye!")
                return 0
            except JsonSQLError as e:
                print(f"Error: {e}\n", file=sys.stderr)
            buf = ""


def _is_complete_command(sql: str) -> bool:
    upper = sql.strip().upper()
    return upper in ("EXIT", "SHOW TABLES") or upper.startswith("DESCRIBE ")


if __name__ == "__main__":
    sys.exit(main())
