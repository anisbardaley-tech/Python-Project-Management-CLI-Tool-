# Concepts Used

This project is a **Python-only** command-line application. CSS and JavaScript
are not used because the interface is a terminal CLI, not a web page. JSON is
used as a data format for persistence; it is not a programming language.

All source files are ASCII-only. The CLI prints plain `OK`/`Error:` prefixes and
uses ASCII table borders, so there are no emojis or decorative Unicode symbols
in either the source or normal output.

## Python concepts

### Modules and packages

- `project_tracker/` is a package; `main.py` and `python -m project_tracker`
  are thin entry points.
- Responsibilities are split into modules: `models.py`, `state.py`,
  `storage.py`, `services.py`, `cli.py` and `utils.py`.

### Classes, objects and relationships

- `User`, `Project` and `Task` are dataclasses with `to_dict()` / `from_dict()`
  methods for serialization.
- Relationships are stored as IDs:
  - `Project.owner_id` points to one `User` (one-to-many user -> projects).
  - `Task.project_id` points to one `Project` (one-to-many project -> tasks).
  - `Task.contributor_ids` points to many `User` objects (many-to-many).
- `TrackerState` resolves those IDs into objects and handles cascade deletion.

### Functions, type hints and validation

- Type hints such as `list[User]`, `str | None` and `dict` document interfaces.
- `clean_text()`, `normalize()` and `validate_status()` centralize input rules.
- `TrackerError` and `StorageError` report invalid commands and bad data.

### File I/O and persistence

- `pathlib.Path` builds data-file paths and creates parent directories.
- `json.dump()` / `json.loads()` write and read the local data file.
- `tempfile.mkstemp()` plus `os.replace()` provide atomic writes: the old file
  stays intact until the complete new file is ready.
- A `version` field allows the loader to reject unsupported data formats.

### Command-line interface

- `argparse` defines subcommands, required options, aliases and help text.
- Global `--data`, `--json` and `--no-color` options are parsed before the
  command.
- `main()` returns an integer exit code: `0` for success, `1` for handled
  errors.

### Dates and searching

- `datetime.now(timezone.utc)` creates ISO-8601 timestamps for creation,
  modification and completion.
- Filtering and case-insensitive search use `casefold()` and `in` checks.
- Results are sorted with `key=` functions.

### Optional packages

- `rich` renders tables when installed. A `try`/`except ImportError` block
  falls back to plain-text tables, so the CLI still works without it.

### Testing

- `pytest` fixtures provide temporary data files and fresh `ProjectTracker`
  instances.
- `tmp_path` keeps tests away from real data.
- `capsys` captures stdout/stderr for CLI assertions.
- `monkeypatch` sets environment variables and simulates missing `rich`.
- Tests cover models, persistence, business rules, error cases and full CLI
  workflows.

## External tooling

- `pip` / `pipenv`: dependency management (`requirements.txt`, `Pipfile`,
  `pyproject.toml`).
- `pytest`: test runner.
- `rich`: optional Python package for terminal tables.
