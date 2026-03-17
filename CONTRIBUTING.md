# Contributing to JsonSQL

Thanks for your interest in contributing.

## How to contribute

1. Fork the repository and create a feature branch.
2. Keep changes focused and small.
3. Add or update tests when behavior changes.
4. Update documentation when user-facing behavior changes.
5. Open a pull request with a clear description.

## Development setup

```bash
python -m venv .venv
# Windows PowerShell
. .venv/Scripts/Activate.ps1
python -m pip install -U pip
python -m pip install -e .
```

## Running the project

```bash
python jsonsql.py sample_data.json "SELECT * FROM users"
python -m jsonsql sample_data.json "SELECT * FROM users"
```

## Pull request checklist

- Code is readable and intentionally scoped
- Public behavior changes are documented in [USAGE.md](USAGE.md)
- New files and metadata are included when relevant
- No unrelated refactors in the same PR

## Reporting bugs

Open an issue with:

- The command/query you ran
- Input JSON shape (or a minimal redacted sample)
- Expected behavior and actual behavior
- Python version and OS
