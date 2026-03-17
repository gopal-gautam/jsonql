# JsonSQL

Query JSON files using SQL syntax.

JsonSQL treats JSON arrays as SQL tables and supports filtering, joins, aggregation, nested field access, UNNEST, views, and plugin functions.

## Highlights

- Pure Python (no runtime dependencies)
- Works with dict-of-arrays JSON and top-level array JSON
- Dot-notation for nested fields (for example: `address.city`)
- Interactive shell and one-shot CLI modes
- Multiple output formats: `table`, `json`, `csv`, `raw`
- Plugin architecture for custom SQL functions

## Installation

### From source (current repository)

```bash
python -m pip install .
```

### Development install

```bash
python -m pip install -e .
```

## Quick Start

```bash
# Query a multi-collection JSON file
jsonsql sample_data.json "SELECT name, age FROM users WHERE age >= 30"

# Query a top-level JSON array (default table name is data)
jsonsql sample_array.json "SELECT * FROM data"

# Set a custom table name for top-level arrays
jsonsql sample_array.json --table people "SELECT name FROM people"

# Start interactive shell
jsonsql sample_data.json
```

You can also run without installing:

```bash
python jsonsql.py sample_data.json "SELECT * FROM users"
```

## Documentation

- Full usage guide: [USAGE.md](USAGE.md)

## Python API

```python
from jsonsql import JsonSQLEngine

engine = JsonSQLEngine("sample_data.json")
print(engine.query("SELECT name, age FROM users WHERE age > 30"))

result = engine.query_raw("SELECT name, age FROM users")
print(result["columns"])
print(result["rows"])
```

## Plugin Support

Pass one or more plugin directories with `--plugins`, or use `plugin_dirs` in the API.

```bash
jsonsql sample_data.json --plugins ./my_plugins "SELECT CUSTOM_FN(name) FROM users"
```

Example plugin: [jsonsql/plugins/example_plugin.py](jsonsql/plugins/example_plugin.py)

## Contributing

Please read [CONTRIBUTING.md](CONTRIBUTING.md) before opening pull requests.

## Security

To report vulnerabilities, see [SECURITY.md](SECURITY.md).

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE).
