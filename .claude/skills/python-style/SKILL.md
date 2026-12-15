---
name: python-style
description: Python coding standards based on PEP 8, type hints, Ruff, and pytest. Use when writing or reviewing Python code.
---

# Python style

Sources: https://peps.python.org/pep-0008/ and https://peps.python.org/pep-0484/
**Precedence**: the repo's CLAUDE.md and `pyproject.toml` (ruff/black/mypy settings) win.

- **Tooling**: use what the repo uses, e.g. `uv run` if there is a `uv.lock`. Default checks: `ruff format`, `ruff check`, and `mypy` or `pyright` if configured.
- **Naming**: `snake_case` for functions and variables, `PascalCase` for classes, `UPPER_CASE` for constants, `_leading` for private.
- **Types**: annotate public functions; prefer built-in generics (`list[str]`, `X | None`). Use `dataclasses` for plain data.
- **Errors**: raise specific exceptions; never use bare `except:`. Catch only what you can handle, and chain with `raise ... from err`.
- **Resources**: use `with` for files, locks, and connections.
- **Imports**: standard library, then third-party, then local; absolute imports; no `from x import *`.
- **Pitfalls**: no mutable default arguments; use `pathlib` over `os.path`; use f-strings for formatting, but `%s` args for logging.
- **Docs**: docstrings on public modules, classes, and functions (PEP 257).
- **Tests**: `pytest`, plain `assert`, `@pytest.mark.parametrize` for tables, and fixtures over setup methods.
