"""Argparse-based command-line interface for the project tracker."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .services import PROJECT_STATUSES, ProjectTracker, TrackerError
from .storage import StorageError

try:  # ``rich`` is optional: the CLI falls back to plain text without it.
    from rich import box as rich_box
    from rich.console import Console
    from rich.table import Table

    RICH_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised only without rich installed
    Console = None  # type: ignore[assignment]
    Table = None  # type: ignore[assignment]
    rich_box = None  # type: ignore[assignment]
    RICH_AVAILABLE = False

DEFAULT_DATA_FILE = "project_tracker.json"


class Renderer:
    """Print human-friendly tables or machine-readable JSON."""

    def __init__(self, as_json: bool = False, no_color: bool = False) -> None:
        self.as_json = as_json
        self.console = (
            Console(no_color=no_color, highlight=False, markup=False)
            if RICH_AVAILABLE and not as_json
            else None
        )
        self.error_console = (
            Console(stderr=True, no_color=no_color, highlight=False, markup=False)
            if RICH_AVAILABLE
            else None
        )

    def emit(self, payload: dict | list) -> None:
        print(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False))

    def success(self, message: str) -> None:
        if self.console:
            self.console.print("OK", style="bold green", end=" ")
            self.console.print(message)
        else:
            print(f"OK: {message}")

    def error(self, message: str) -> None:
        if self.as_json:
            print(json.dumps({"error": message}, sort_keys=True), file=sys.stderr)
        elif self.error_console:
            self.error_console.print("Error:", style="bold red", end=" ")
            self.error_console.print(message)
        else:
            print(f"Error: {message}", file=sys.stderr)

    def table(self, title: str, columns: list[str], rows: list[list[object]]) -> None:
        if self.as_json:
            return
        if self.console and Table is not None:
            table = Table(title=title, header_style="bold cyan", box=rich_box.ASCII)
            for column in columns:
                table.add_column(column)
            for row in rows:
                table.add_row(*[str(value) for value in row])
            self.console.print(table)
            return

        widths = [len(str(column)) for column in columns]
        for row in rows:
            for index, value in enumerate(row):
                widths[index] = max(widths[index], len(str(value)))
        print(f"\n{title}")
        print("-" * (sum(widths) + 3 * (len(widths) - 1)))
        print("  ".join(str(column).ljust(widths[i]) for i, column in enumerate(columns)))
        print("-" * (sum(widths) + 3 * (len(widths) - 1)))
        if not rows:
            print("(none)")
        for row in rows:
            print("  ".join(str(value).ljust(widths[i]) for i, value in enumerate(row)))
        print()


def _result(renderer: Renderer, payload: dict, message: str) -> None:
    if renderer.as_json:
        renderer.emit(payload)
    else:
        renderer.success(message)


# --- command handlers ---------------------------------------------------

def cmd_add_user(args: argparse.Namespace, tracker: ProjectTracker, renderer: Renderer) -> None:
    user = tracker.add_user(args.name, args.email)
    _result(
        renderer,
        {"action": "add-user", "user": tracker.user_view(user)},
        f"Created user '{user.name}' ({user.id}).",
    )


def cmd_list_users(args: argparse.Namespace, tracker: ProjectTracker, renderer: Renderer) -> None:
    users = tracker.list_users()
    if renderer.as_json:
        renderer.emit({"users": [tracker.user_view(user) for user in users]})
        return
    rows = [
        [user.id, user.name, user.email or "-", len(user.projects(tracker.state)), user.created_at]
        for user in users
    ]
    renderer.table("Users", ["ID", "Name", "Email", "Projects", "Created"], rows)


def cmd_show_user(args: argparse.Namespace, tracker: ProjectTracker, renderer: Renderer) -> None:
    user = tracker.find_user(args.identifier)
    projects = user.projects(tracker.state)
    if renderer.as_json:
        renderer.emit(
            {
                "user": tracker.user_view(user),
                "projects": [tracker.project_view(p) for p in projects],
            }
        )
        return
    renderer.table(
        f"Projects assigned to {user.name}",
        ["ID", "Title", "Status", "Tasks", "Done"],
        [
            [p.id, p.title, p.status, len(p.tasks(tracker.state)),
             sum(1 for task in p.tasks(tracker.state) if task.completed)]
            for p in projects
        ],
    )


def cmd_add_project(args: argparse.Namespace, tracker: ProjectTracker, renderer: Renderer) -> None:
    project = tracker.add_project(args.user, args.title, args.description)
    _result(
        renderer,
        {"action": "add-project", "project": tracker.project_view(project)},
        f"Created project '{project.title}' ({project.id}) for '{tracker.owner_name(project)}'.",
    )


def cmd_list_projects(args: argparse.Namespace, tracker: ProjectTracker, renderer: Renderer) -> None:
    projects = tracker.list_projects(user=args.user, query=args.search, status=args.status)
    if renderer.as_json:
        renderer.emit({"projects": [tracker.project_view(p) for p in projects]})
        return
    renderer.table(
        "Projects",
        ["ID", "Title", "Owner", "Status", "Tasks", "Done"],
        [
            [p.id, p.title, tracker.owner_name(p), p.status,
             len(p.tasks(tracker.state)),
             sum(1 for task in p.tasks(tracker.state) if task.completed)]
            for p in projects
        ],
    )


def cmd_show_project(args: argparse.Namespace, tracker: ProjectTracker, renderer: Renderer) -> None:
    project = tracker.find_project(args.identifier)
    tasks = project.tasks(tracker.state)
    if renderer.as_json:
        renderer.emit(
            {
                "project": tracker.project_view(project),
                "tasks": [tracker.task_view(task) for task in tasks],
            }
        )
        return
    renderer.table(
        f"Project: {project.title}",
        ["ID", "Task", "Status", "Contributors"],
        [
            [task.id, task.title,
             "done" if task.completed else "pending",
             ", ".join(user.name for user in task.contributors(tracker.state)) or "-"]
            for task in tasks
        ],
    )


def cmd_edit_project(args: argparse.Namespace, tracker: ProjectTracker, renderer: Renderer) -> None:
    project = tracker.find_project(args.identifier)
    project = tracker.update_project(
        project, title=args.title, description=args.description, status=args.status
    )
    _result(
        renderer,
        {"action": "edit-project", "project": tracker.project_view(project)},
        f"Updated project '{project.title}' ({project.id}).",
    )


def cmd_add_task(args: argparse.Namespace, tracker: ProjectTracker, renderer: Renderer) -> None:
    task = tracker.add_task(
        args.project, args.title, args.description, args.contributor or []
    )
    _result(
        renderer,
        {"action": "add-task", "task": tracker.task_view(task)},
        f"Created task '{task.title}' ({task.id}) in '{tracker.project_title(task)}'.",
    )


def cmd_list_tasks(args: argparse.Namespace, tracker: ProjectTracker, renderer: Renderer) -> None:
    tasks = tracker.list_tasks(
        project=args.project, user=args.user, status=args.status, query=args.search
    )
    if renderer.as_json:
        renderer.emit({"tasks": [tracker.task_view(task) for task in tasks]})
        return
    renderer.table(
        "Tasks",
        ["ID", "Title", "Project", "Status", "Contributors"],
        [
            [task.id, task.title, tracker.project_title(task),
             "done" if task.completed else "pending",
             ", ".join(user.name for user in task.contributors(tracker.state)) or "-"]
            for task in tasks
        ],
    )


def cmd_show_task(args: argparse.Namespace, tracker: ProjectTracker, renderer: Renderer) -> None:
    task = tracker.find_task(args.identifier, project=args.project)
    if renderer.as_json:
        renderer.emit({"task": tracker.task_view(task)})
        return
    renderer.table(
        f"Task: {task.title}",
        ["Field", "Value"],
        [
            ["ID", task.id],
            ["Project", tracker.project_title(task)],
            ["Status", "done" if task.completed else "pending"],
            ["Description", task.description or "-"],
            ["Contributors", ", ".join(u.name for u in task.contributors(tracker.state)) or "-"],
            ["Created", task.created_at],
            ["Completed", task.completed_at or "-"],
        ],
    )


def cmd_complete_task(args: argparse.Namespace, tracker: ProjectTracker, renderer: Renderer) -> None:
    identifier = args.id or args.title
    if not identifier:
        raise TrackerError("Provide --id, or --title (optionally with --project).")
    task = tracker.find_task(identifier, project=args.project)
    already_done = task.completed
    task = tracker.complete_task(task)
    message = (
        f"Task '{task.title}' was already complete."
        if already_done
        else f"Completed task '{task.title}' ({task.id})."
    )
    _result(renderer, {"action": "complete-task", "task": tracker.task_view(task)}, message)


def cmd_edit_task(args: argparse.Namespace, tracker: ProjectTracker, renderer: Renderer) -> None:
    task = tracker.find_task(args.identifier, project=args.project)
    task = tracker.update_task(task, title=args.title, description=args.description)
    _result(
        renderer,
        {"action": "edit-task", "task": tracker.task_view(task)},
        f"Updated task '{task.title}' ({task.id}).",
    )


def cmd_assign_contributor(
    args: argparse.Namespace, tracker: ProjectTracker, renderer: Renderer
) -> None:
    task = tracker.find_task(args.task, project=args.project)
    user = tracker.add_contributor(task, args.user)
    _result(
        renderer,
        {"action": "assign-contributor", "task": tracker.task_view(task)},
        f"Assigned '{user.name}' to task '{task.title}'.",
    )


def cmd_unassign_contributor(
    args: argparse.Namespace, tracker: ProjectTracker, renderer: Renderer
) -> None:
    task = tracker.find_task(args.task, project=args.project)
    user = tracker.remove_contributor(task, args.user)
    _result(
        renderer,
        {"action": "unassign-contributor", "task": tracker.task_view(task)},
        f"Unassigned '{user.name}' from task '{task.title}'.",
    )


def cmd_delete_user(args: argparse.Namespace, tracker: ProjectTracker, renderer: Renderer) -> None:
    user = tracker.find_user(args.identifier)
    projects, tasks = tracker.delete_user(user)
    _result(
        renderer,
        {
            "action": "delete-user",
            "deleted_projects": [p.id for p in projects],
            "deleted_tasks": [t.id for t in tasks],
        },
        f"Deleted '{user.name}' plus {len(projects)} project(s) and {len(tasks)} task(s).",
    )


def cmd_delete_project(
    args: argparse.Namespace, tracker: ProjectTracker, renderer: Renderer
) -> None:
    project = tracker.find_project(args.identifier)
    tasks = tracker.delete_project(project)
    _result(
        renderer,
        {"action": "delete-project", "deleted_tasks": [task.id for task in tasks]},
        f"Deleted project '{project.title}' plus {len(tasks)} task(s).",
    )


def cmd_delete_task(args: argparse.Namespace, tracker: ProjectTracker, renderer: Renderer) -> None:
    task = tracker.find_task(args.identifier, project=args.project)
    tracker.delete_task(task)
    _result(
        renderer,
        {"action": "delete-task", "task_id": task.id},
        f"Deleted task '{task.title}' ({task.id}).",
    )


def cmd_stats(args: argparse.Namespace, tracker: ProjectTracker, renderer: Renderer) -> None:
    stats = tracker.stats()
    if renderer.as_json:
        renderer.emit(stats)
        return
    renderer.table(
        "Tracker statistics",
        ["Metric", "Value"],
        [[key.replace("_", " ").title(), value] for key, value in stats.items()],
    )


COMMAND_HANDLERS = {
    "add-user": cmd_add_user,
    "list-users": cmd_list_users,
    "show-user": cmd_show_user,
    "add-project": cmd_add_project,
    "list-projects": cmd_list_projects,
    "show-project": cmd_show_project,
    "edit-project": cmd_edit_project,
    "add-task": cmd_add_task,
    "list-tasks": cmd_list_tasks,
    "show-task": cmd_show_task,
    "complete-task": cmd_complete_task,
    "edit-task": cmd_edit_task,
    "assign-contributor": cmd_assign_contributor,
    "unassign-contributor": cmd_unassign_contributor,
    "delete-user": cmd_delete_user,
    "delete-project": cmd_delete_project,
    "delete-task": cmd_delete_task,
    "stats": cmd_stats,
}

ALIASES = {"users": "list-users", "projects": "list-projects", "tasks": "list-tasks"}


# --- parser -------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="project-tracker",
        description="Manage users, projects and tasks from the command line.",
    )
    parser.add_argument(
        "--data",
        metavar="PATH",
        help="JSON data file (default: $PROJECT_TRACKER_DATA or " + DEFAULT_DATA_FILE + ")",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON instead of tables.")
    parser.add_argument("--no-color", action="store_true", help="Disable colored output.")
    subparsers = parser.add_subparsers(dest="command", metavar="COMMAND")

    p = subparsers.add_parser("add-user", help="Create a user.")
    p.add_argument("--name", required=True)
    p.add_argument("--email", default="")

    p = subparsers.add_parser("list-users", aliases=["users"], help="List all users.")
    p = subparsers.add_parser("show-user", help="Show a user and their projects.")
    p.add_argument("identifier", help="User id or name.")

    p = subparsers.add_parser("add-project", help="Add a project for a user.")
    p.add_argument("--user", required=True, help="User id or name.")
    p.add_argument("--title", required=True)
    p.add_argument("--description", default="")

    p = subparsers.add_parser(
        "list-projects", aliases=["projects"], help="List/search projects."
    )
    p.add_argument("--user", help="Only projects owned by this user.")
    p.add_argument("--search", help="Case-insensitive search term.")
    p.add_argument("--status", help="Filter: active, archived or all.")

    p = subparsers.add_parser("show-project", help="Show a project and its tasks.")
    p.add_argument("identifier", help="Project id or title.")

    p = subparsers.add_parser("edit-project", help="Edit a project.")
    p.add_argument("identifier", help="Project id or title.")
    p.add_argument("--title")
    p.add_argument("--description")
    p.add_argument("--status", help=f"One of: {', '.join(PROJECT_STATUSES)}.")

    p = subparsers.add_parser("add-task", help="Add a task to a project.")
    p.add_argument("--project", required=True, help="Project id or title.")
    p.add_argument("--title", required=True)
    p.add_argument("--description", default="")
    p.add_argument(
        "--contributor",
        action="append",
        default=[],
        metavar="USER",
        help="Assign a contributor (repeatable).",
    )

    p = subparsers.add_parser(
        "list-tasks", aliases=["tasks"], help="List/search tasks."
    )
    p.add_argument("--project", help="Only tasks in this project.")
    p.add_argument("--user", help="Only tasks this user contributes to or owns.")
    p.add_argument("--status", help="Filter: pending, completed or all.")
    p.add_argument("--search", help="Case-insensitive search term.")

    p = subparsers.add_parser("show-task", help="Show task details.")
    p.add_argument("identifier", help="Task id or title.")
    p.add_argument("--project", help="Disambiguate by project.")

    p = subparsers.add_parser("complete-task", help="Mark a task complete.")
    p.add_argument("--id", help="Task id.")
    p.add_argument("--title", help="Task title (use with --project if ambiguous).")
    p.add_argument("--project", help="Disambiguate by project.")

    p = subparsers.add_parser("edit-task", help="Edit a task.")
    p.add_argument("identifier", help="Task id or title.")
    p.add_argument("--project", help="Disambiguate by project.")
    p.add_argument("--title")
    p.add_argument("--description")

    for name, help_text in (
        ("assign-contributor", "Assign a user to a task."),
        ("unassign-contributor", "Remove a user from a task."),
    ):
        p = subparsers.add_parser(name, help=help_text)
        p.add_argument("--task", required=True, help="Task id or title.")
        p.add_argument("--user", required=True, help="User id or name.")
        p.add_argument("--project", help="Disambiguate by project.")

    p = subparsers.add_parser("delete-user", help="Delete a user and their data.")
    p.add_argument("identifier", help="User id or name.")

    p = subparsers.add_parser("delete-project", help="Delete a project and its tasks.")
    p.add_argument("identifier", help="Project id or title.")

    p = subparsers.add_parser("delete-task", help="Delete a task.")
    p.add_argument("identifier", help="Task id or title.")
    p.add_argument("--project", help="Disambiguate by project.")

    subparsers.add_parser("stats", help="Show record counts.")

    return parser


def main(argv: list[str] | None = None, data_file: str | None = None) -> int:
    """Run the CLI and return a process exit code."""

    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0

    renderer = Renderer(as_json=args.json, no_color=args.no_color)
    path = (
        args.data
        or data_file
        or os.environ.get("PROJECT_TRACKER_DATA")
        or str(Path(DEFAULT_DATA_FILE))
    )
    try:
        tracker = ProjectTracker.from_path(path)
        handler = COMMAND_HANDLERS.get(ALIASES.get(args.command, args.command))
        if handler is None:  # pragma: no cover - parser only produces known commands
            parser.print_help()
            return 0
        handler(args, tracker, renderer)
    except (TrackerError, StorageError) as exc:
        renderer.error(str(exc))
        return 1
    return 0
