# Project Tracker CLI

A Python 3.10+ command-line tool for a simulated team of developers. It manages
users, the projects assigned to them, and the tasks inside those projects. Data
is persisted locally as JSON, so every command survives a restart.

## Features

- Create/list/show/delete users, projects and tasks.
- Assign projects to users (one-to-many) and contributors to tasks
  (many-to-many).
- Search projects by owner, title, description or status.
- Search/filter tasks by project, contributor, status or keyword.
- Mark tasks complete and edit project/task details.
- Pretty tables via **rich** (ASCII-only borders), or `--json` for scripts and
  tests.
- Atomic JSON file writes (a temporary file is replaced only after a complete
  write), plus clear errors for missing records or corrupt data files.
- ASCII-only source and output: no emojis or decorative Unicode symbols.

## Install

```bash
python -m pip install -r requirements.txt
# or, with pipenv:
pipenv install
pipenv install --dev
pipenv run python -m project_tracker --help
```

`rich` is optional at runtime: if it is not installed, tables fall back to
plain text.

## Run

```bash
python -m project_tracker add-user --name "Alex"
python -m project_tracker add-project --user "Alex" --title "CLI Tool"
python -m project_tracker add-task --project "CLI Tool" --title "Implement add-task"
python -m project_tracker show-user "Alex"
python -m project_tracker list-tasks --project "CLI Tool"
python -m project_tracker complete-task --project "CLI Tool" --title "Implement add-task"
```

`python main.py ...` works as a shortcut. Names and titles are matched
case-insensitively; IDs (`u-...`, `p-...`, `t-...`) are always accepted and are
needed when titles are ambiguous.

### Global options (before the command)

| Option | Purpose |
| --- | --- |
| `--data PATH` | Use a different JSON file |
| `--json` | Print JSON instead of tables |
| `--no-color` | Disable colored output |

The data file defaults to `$PROJECT_TRACKER_DATA`, then `./project_tracker.json`.

## Commands

| Command | Description |
| --- | --- |
| `add-user --name NAME [--email EMAIL]` | Create a user |
| `list-users` / `users` | List users and their project counts |
| `show-user USER` | Show a user and assigned projects |
| `add-project --user USER --title TITLE [--description TEXT]` | Assign a project to a user |
| `list-projects [--user USER] [--search TERM] [--status active\|archived\|all]` | List/search projects |
| `show-project PROJECT` | Show a project and its tasks |
| `edit-project PROJECT [--title T] [--description D] [--status S]` | Edit a project |
| `add-task --project PROJECT --title TITLE [--description D] [--contributor USER]` | Add a task (`--contributor` repeatable) |
| `list-tasks [--project P] [--user U] [--status pending\|completed\|all] [--search TERM]` | List/search tasks |
| `show-task TASK [--project PROJECT]` | Show task details |
| `complete-task [--id ID] [--title TITLE] [--project PROJECT]` | Mark a task complete |
| `edit-task TASK [--project P] [--title T] [--description D]` | Edit a task |
| `assign-contributor --task TASK --user USER [--project P]` | Add a contributor |
| `unassign-contributor --task TASK --user USER [--project P]` | Remove a contributor |
| `delete-task TASK [--project P]` | Delete a task |
| `delete-project PROJECT` | Delete a project and its tasks |
| `delete-user USER` | Delete a user, their projects/tasks and contribution links |
| `stats` | Show record counts |

Deletes are immediate (no confirmation prompt) and report what was cascaded.

### Example JSON output

```bash
python -m project_tracker --data demo.json --json add-user --name "Alex"
# {"action": "add-user", "user": {"id": "u-...", "name": "Alex", ...}}
```

## Design

```
project_tracker/
  models.py     User, Project, Task dataclasses + relationships/timestamps
  state.py      TrackerState collection and relationship lookups/deletion
  storage.py    JSONFileRepository: load, validate, atomic save
  services.py   ProjectTracker: validation, business rules, persistence
  cli.py        argparse commands, rich/plain/JSON rendering, error handling
  __main__.py   python -m project_tracker entry point
tests/          pytest suite (models, storage, services, CLI integration)
main.py         thin wrapper entry point
```

Relationships are stored as IDs, which keeps the JSON format simple and avoids
circular references: `Project.owner_id -> User.id`, `Task.project_id ->
Project.id`, and `Task.contributor_ids -> User.id`. The service layer resolves
these through `TrackerState`.

The data file looks like:

```json
{
  "version": 1,
  "users": [{"id": "u-...", "name": "Alex", "email": "", "created_at": "..."}],
  "projects": [{"id": "p-...", "owner_id": "u-...", "title": "CLI Tool", "status": "active"}],
  "tasks": [{"id": "t-...", "project_id": "p-...", "title": "Implement add-task",
             "completed": false, "contributor_ids": []}]
}
```

## Test and debug

```bash
python -m pytest
# with verbose output:
python -m pytest -v
```

Tests use temporary data files, so they never touch your real tracker data.
Common error cases covered include duplicate names/titles, missing records,
ambiguous titles, invalid statuses, corrupt JSON and unsupported data versions.
CLI failures print an error and return exit code `1`; success returns `0`.

See [CONCEPTS.md](CONCEPTS.md) for the Python concepts demonstrated by this
project. The project is Python-only: CSS and JavaScript are not used because
this is a command-line application.
