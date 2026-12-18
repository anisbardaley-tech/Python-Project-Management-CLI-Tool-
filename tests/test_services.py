"""Tests for the service layer (business rules and relationships)."""

from __future__ import annotations

import pytest

from project_tracker.models import Project
from project_tracker.services import ProjectTracker, TrackerError
from project_tracker.storage import JSONFileRepository


def test_add_and_find_users(tracker: ProjectTracker, data_file) -> None:
    assert tracker.list_users() == []
    alex = tracker.add_user("Alex", "alex@example.com")
    assert alex.name == "Alex"
    assert data_file.is_file()

    assert tracker.find_user("alex").id == alex.id
    assert tracker.find_user(alex.id).name == "Alex"

    with pytest.raises(TrackerError, match="already exists"):
        tracker.add_user("  ALEX ")
    with pytest.raises(TrackerError, match="No user found"):
        tracker.find_user("nobody")


def test_add_project_requires_owner_and_unique_title(tracker: ProjectTracker) -> None:
    alex = tracker.add_user("Alex")
    with pytest.raises(TrackerError, match="No user found"):
        tracker.add_project("ghost", "CLI Tool")

    project = tracker.add_project("alex", "CLI Tool", "  Learn  argparse ")
    assert project.owner_id == alex.id
    assert project.description == "Learn argparse"
    assert alex.projects(tracker.state) == [project]

    with pytest.raises(TrackerError, match="already exists"):
        tracker.add_project(alex.id, "cli tool")


def test_list_projects_filters_and_search(tracker: ProjectTracker) -> None:
    alex = tracker.add_user("Alex")
    sam = tracker.add_user("Sam")
    first = tracker.add_project(alex.id, "CLI Tool", "argparse practice")
    second = tracker.add_project(sam.id, "Website", "django frontend")
    tracker.update_project(second, status="archived")

    assert [p.id for p in tracker.list_projects()] == [first.id, second.id]
    assert [p.id for p in tracker.list_projects(user="alex")] == [first.id]
    assert [p.id for p in tracker.list_projects(query="ARGparse")] == [first.id]
    assert [p.id for p in tracker.list_projects(query="Sam")] == [second.id]
    assert [p.id for p in tracker.list_projects(status="archived")] == [second.id]
    assert len(tracker.list_projects(status="all")) == 2
    assert tracker.list_projects(query="nothing") == []

    with pytest.raises(TrackerError, match="Invalid status"):
        tracker.list_projects(status="deleted")


def test_find_project_reports_ambiguous_titles(tracker: ProjectTracker) -> None:
    alex = tracker.add_user("Alex")
    sam = tracker.add_user("Sam")
    first = tracker.add_project(alex.id, "Duplicate")
    # Normally titles are unique; inject a legacy duplicate to test resolution.
    duplicate = Project(id="p-legacy", owner_id=sam.id, title="duplicate")
    tracker.state.projects.append(duplicate)
    tracker._save()

    with pytest.raises(TrackerError, match="Multiple projects"):
        tracker.find_project("DUPLICATE")
    assert tracker.find_project("Duplicate", user="sam").id == duplicate.id
    assert tracker.find_project(first.id).id == first.id


def test_add_task_and_unique_titles_per_project(tracker: ProjectTracker) -> None:
    alex = tracker.add_user("Alex")
    first = tracker.add_project(alex.id, "CLI Tool")
    second = tracker.add_project(alex.id, "Website")
    task = tracker.add_task(first.id, "Implement add-task", contributors=["alex"])

    assert task.project_id == first.id
    assert task.contributor_ids == [alex.id]
    assert first.tasks(tracker.state) == [task]
    assert tracker.add_task(second.id, "Implement add-task").project_id == second.id

    with pytest.raises(TrackerError, match="already exists"):
        tracker.add_task(first.id, "implement add-task")
    with pytest.raises(TrackerError, match="No project found"):
        tracker.add_task("missing", "Some task")


def test_list_tasks_filters_by_project_user_status_and_query(tracker: ProjectTracker) -> None:
    alex = tracker.add_user("Alex")
    sam = tracker.add_user("Sam")
    project = tracker.add_project(alex.id, "CLI Tool")
    done = tracker.add_task(project.id, "Write docs", contributors=[sam.id])
    tracker.complete_task(done)
    pending = tracker.add_task(project.id, "Implement add-task", description="argparse")

    assert [t.id for t in tracker.list_tasks()] == [pending.id, done.id]
    assert [t.id for t in tracker.list_tasks(project=project.id)] == [pending.id, done.id]
    assert [t.id for t in tracker.list_tasks(user="sam")] == [done.id]
    assert [t.id for t in tracker.list_tasks(user="alex")] == [pending.id, done.id]
    assert [t.id for t in tracker.list_tasks(status="completed")] == [done.id]
    assert [t.id for t in tracker.list_tasks(status="pending")] == [pending.id]
    assert [t.id for t in tracker.list_tasks(query="ARGPARSE")] == [pending.id]
    assert [t.id for t in tracker.list_tasks(query="CLI Tool")] == [pending.id, done.id]
    assert [t.id for t in tracker.list_tasks(query="Sam")] == [done.id]

    with pytest.raises(TrackerError, match="Invalid status"):
        tracker.list_tasks(status="done")


def test_complete_task_is_idempotent(tracker: ProjectTracker) -> None:
    tracker.add_user("Alex")
    project = tracker.add_project("Alex", "P")
    task = tracker.add_task(project.id, "T")

    assert task.completed is False
    tracker.complete_task(task)
    assert task.completed is True
    assert task.completed_at
    timestamp = task.completed_at
    tracker.complete_task(task)
    assert task.completed_at == timestamp


def test_edit_project_and_task(tracker: ProjectTracker) -> None:
    alex = tracker.add_user("Alex")
    project = tracker.add_project(alex.id, "Old title")
    task = tracker.add_task(project.id, "Old task")

    tracker.update_project(project, title="New title", description="Details", status="archived")
    assert (project.title, project.description, project.status) == (
        "New title", "Details", "archived"
    )
    tracker.update_task(task, title="New task", description="More details")
    assert (task.title, task.description) == ("New task", "More details")

    other = tracker.add_project(alex.id, "Taken")
    with pytest.raises(TrackerError, match="already exists"):
        tracker.update_project(project, title="TAKEN")
    with pytest.raises(TrackerError, match="Invalid status"):
        tracker.update_project(project, status="unknown")
    tracker.add_task(project.id, "Taken task")
    with pytest.raises(TrackerError, match="already exists"):
        tracker.update_task(task, title="taken task")

    assert tracker.find_task(task.title, project=project.id).id == task.id
    assert other.title == "Taken"


def test_contributor_assignment_and_removal(tracker: ProjectTracker) -> None:
    alex = tracker.add_user("Alex")
    sam = tracker.add_user("Sam")
    pat = tracker.add_user("Pat")
    project = tracker.add_project(alex.id, "P")
    task = tracker.add_task(project.id, "T")

    tracker.add_contributor(task, "alex")
    tracker.add_contributor(task, sam.id)
    assert [user.id for user in task.contributors(tracker.state)] == [alex.id, sam.id]

    with pytest.raises(TrackerError, match="already assigned"):
        tracker.add_contributor(task, "ALEX")
    with pytest.raises(TrackerError, match="not assigned"):
        tracker.remove_contributor(task, pat.id)
    with pytest.raises(TrackerError, match="No user found"):
        tracker.remove_contributor(task, "nobody")

    tracker.remove_contributor(task, "Sam")
    assert task.contributor_ids == [alex.id]


def test_delete_cascades_and_persistence(tracker: ProjectTracker, data_file) -> None:
    alex = tracker.add_user("Alex")
    sam = tracker.add_user("Sam")
    project = tracker.add_project(alex.id, "CLI Tool")
    task = tracker.add_task(project.id, "Build", contributors=[sam.id])

    tracker.delete_task(task)
    assert tracker.state.tasks == []

    task = tracker.add_task(project.id, "Build")
    removed_tasks = tracker.delete_project(project)
    assert [item.id for item in removed_tasks] == [task.id]
    assert tracker.state.projects == []

    project = tracker.add_project(sam.id, "Other")
    other_task = tracker.add_task(project.id, "Review", contributors=[alex.id])
    removed_projects, removed_tasks = tracker.delete_user(tracker.find_user("ALEX"))
    assert removed_projects == []
    assert removed_tasks == []
    assert alex.id not in other_task.contributor_ids

    reloaded = ProjectTracker.from_path(str(data_file))
    assert [user.name for user in reloaded.list_users()] == ["Sam"]
    assert [p.title for p in reloaded.list_projects()] == ["Other"]
    assert [t.title for t in reloaded.list_tasks()] == ["Review"]


def test_stats(tracker: ProjectTracker) -> None:
    alex = tracker.add_user("Alex")
    project = tracker.add_project(alex.id, "P")
    tracker.add_task(project.id, "One")
    done = tracker.add_task(project.id, "Two")
    tracker.complete_task(done)

    stats = tracker.stats()
    assert stats["users"] == 1
    assert stats["projects"] == 1
    assert stats["tasks"] == 2
    assert stats["completed_tasks"] == 1
    assert stats["pending_tasks"] == 1
    assert stats["data_file"].endswith("tracker.json")


def test_repository_can_be_injected(tmp_path) -> None:
    repository = JSONFileRepository(tmp_path / "custom.json")
    tracker = ProjectTracker(repository)
    tracker.add_user("Alex")
    assert repository.load().users[0].name == "Alex"
