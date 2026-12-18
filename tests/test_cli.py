"""End-to-end CLI tests using temporary data files."""

from __future__ import annotations

import json
from pathlib import Path

from project_tracker import cli
from project_tracker.storage import JSONFileRepository


def run(data_file: Path, *args: str) -> int:
    return cli.main(["--data", str(data_file), *args])


def read_json(capsys) -> dict:
    return json.loads(capsys.readouterr().out)


def test_lab_example_workflow_persists_every_step(data_file: Path, capsys) -> None:
    assert run(data_file, "--json", "add-user", "--name", "Alex") == 0
    alex = read_json(capsys)["user"]

    assert run(
        data_file, "--json", "add-project", "--user", "Alex", "--title", "CLI Tool"
    ) == 0
    project = read_json(capsys)["project"]
    assert project["owner_name"] == "Alex"

    assert run(
        data_file,
        "--json",
        "add-task",
        "--project",
        "CLI Tool",
        "--title",
        "Implement add-task",
    ) == 0
    task = read_json(capsys)["task"]
    assert task["project_title"] == "CLI Tool"
    assert task["completed"] is False

    assert run(data_file, "--json", "show-user", "alex") == 0
    shown = read_json(capsys)
    assert shown["user"]["id"] == alex["id"]
    assert [p["id"] for p in shown["projects"]] == [project["id"]]

    assert run(data_file, "--json", "list-projects", "--user", "ALEX") == 0
    assert [p["id"] for p in read_json(capsys)["projects"]] == [project["id"]]

    assert run(
        data_file, "--json", "complete-task", "--project", "cli tool", "--title", "implement add-task"
    ) == 0
    assert read_json(capsys)["task"]["id"] == task["id"]

    repository = JSONFileRepository(data_file)
    saved = repository.load()
    assert [u.name for u in saved.users] == ["Alex"]
    assert [p.title for p in saved.projects] == ["CLI Tool"]
    assert saved.tasks[0].completed is True


def test_human_readable_tables_and_aliases(data_file: Path, capsys) -> None:
    assert run(data_file, "add-user", "--name", "Alex") == 0
    capsys.readouterr()
    assert run(data_file, "add-project", "--user", "Alex", "--title", "CLI Tool") == 0
    capsys.readouterr()
    assert run(data_file, "add-task", "--project", "CLI Tool", "--title", "Build") == 0
    capsys.readouterr()

    assert run(data_file, "users") == 0
    out = capsys.readouterr().out
    assert "Alex" in out and "Projects" in out

    assert run(data_file, "projects", "--search", "cli") == 0
    out = capsys.readouterr().out
    assert "CLI Tool" in out

    assert run(data_file, "tasks", "--status", "pending") == 0
    out = capsys.readouterr().out
    assert "Build" in out and "pending" in out

    assert run(data_file, "stats") == 0
    out = capsys.readouterr().out
    assert "Completed Tasks" in out


def test_search_edit_contributors_and_deletes(data_file: Path, capsys) -> None:
    run(data_file, "--json", "add-user", "--name", "Alex")
    capsys.readouterr()
    run(data_file, "--json", "add-user", "--name", "Sam")
    capsys.readouterr()
    run(data_file, "--json", "add-project", "--user", "Alex", "--title", "CLI Tool")
    capsys.readouterr()
    run(
        data_file, "--json", "add-task", "--project", "CLI Tool", "--title", "Build",
        "--contributor", "sam",
    )
    task = read_json(capsys)["task"]

    assert run(data_file, "--json", "list-tasks", "--user", "Sam", "--search", "build") == 0
    assert [t["id"] for t in read_json(capsys)["tasks"]] == [task["id"]]

    assert run(
        data_file, "--json", "edit-task", task["id"], "--title", "Build CLI", "--description", "Use argparse"
    ) == 0
    assert read_json(capsys)["task"]["title"] == "Build CLI"

    assert run(data_file, "--json", "unassign-contributor", "--task", task["id"], "--user", "sam") == 0
    assert read_json(capsys)["task"]["contributors"] == []

    assert run(data_file, "--json", "assign-contributor", "--task", task["id"], "--user", "alex") == 0
    assert read_json(capsys)["task"]["contributors"] == ["Alex"]

    assert run(data_file, "--json", "edit-project", "CLI Tool", "--title", "CLI App", "--status", "archived") == 0
    edited = read_json(capsys)["project"]
    assert edited["title"] == "CLI App" and edited["status"] == "archived"

    assert run(data_file, "--json", "delete-project", "CLI App") == 0
    assert read_json(capsys)["deleted_tasks"] == [task["id"]]

    assert run(data_file, "--json", "delete-user", "Alex") == 0
    capsys.readouterr()
    assert run(data_file, "--json", "list-users") == 0
    assert [u["name"] for u in read_json(capsys)["users"]] == ["Sam"]


def test_error_codes_and_messages(data_file: Path, capsys) -> None:
    assert run(data_file, "--json", "add-user", "--name", "Alex") == 0
    capsys.readouterr()

    assert run(data_file, "--json", "add-user", "--name", " ALEX ") == 1
    assert "already exists" in capsys.readouterr().err

    assert run(data_file, "--json", "show-project", "missing") == 1
    assert "No project found" in capsys.readouterr().err

    assert run(data_file, "--json", "complete-task") == 1
    assert "Provide --id" in capsys.readouterr().err

    assert run(data_file, "--json", "add-user", "--name", "Sam") == 0
    capsys.readouterr()
    assert run(data_file, "--json", "add-project", "--user", "Sam", "--title", "P") == 0
    capsys.readouterr()
    assert run(data_file, "--json", "add-project", "--user", "Alex", "--title", "P") == 1
    assert "already exists" in capsys.readouterr().err

    assert run(data_file, "--json", "add-user", "--name", " ") == 1
    assert "cannot be empty" in capsys.readouterr().err


def test_corrupt_data_file_reports_error(data_file: Path, capsys) -> None:
    data_file.parent.mkdir(parents=True, exist_ok=True)
    data_file.write_text("{broken", encoding="utf-8")

    assert run(data_file, "--json", "list-users") == 1
    assert "not valid JSON" in capsys.readouterr().err


def test_environment_variable_and_no_command(data_file: Path, capsys, monkeypatch) -> None:
    monkeypatch.setenv("PROJECT_TRACKER_DATA", str(data_file))
    assert cli.main(["add-user", "--name", "Env User"]) == 0
    capsys.readouterr()
    assert [user.name for user in JSONFileRepository(data_file).load().users] == ["Env User"]

    assert cli.main([]) == 0
    assert "usage: project-tracker" in capsys.readouterr().out


def test_literal_brackets_in_names_are_not_treated_as_markup(data_file: Path, capsys) -> None:
    assert run(data_file, "add-user", "--name", "[bold]Alex") == 0
    assert "[bold]Alex" in capsys.readouterr().out


def test_plain_text_fallback_renderer(data_file: Path, capsys, monkeypatch) -> None:
    monkeypatch.setattr(cli, "RICH_AVAILABLE", False)
    monkeypatch.setattr(cli, "Console", None)
    renderer = cli.Renderer()

    renderer.table("Fallback", ["Name"], [["Alex"]])
    out = capsys.readouterr().out
    assert "Fallback" in out and "Alex" in out

    renderer.table("Empty", ["Name"], [])
    assert "(none)" in capsys.readouterr().out

    renderer.error("plain failure")
    assert "Error: plain failure" in capsys.readouterr().err

    assert run(data_file, "add-user", "--name", "Alex") == 0
    assert "Created user" in capsys.readouterr().out
