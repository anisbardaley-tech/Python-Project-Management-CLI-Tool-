"""Tests for domain entities and their relationship helpers."""

from __future__ import annotations

import pytest

from project_tracker.models import Project, Task, User, validate_status
from project_tracker.state import TrackerState


def test_entity_dict_round_trip() -> None:
    user = User(id="u-1", name="Alex", email="alex@example.com")
    project = Project(id="p-1", owner_id=user.id, title="CLI Tool")
    task = Task(
        id="t-1",
        project_id=project.id,
        title="Implement add-task",
        contributor_ids=[user.id],
    )

    assert User.from_dict(user.to_dict()) == user
    assert Project.from_dict(project.to_dict()) == project
    assert Task.from_dict(task.to_dict()) == task


def test_from_dict_fills_defaults_and_copies_lists() -> None:
    raw = {"id": "t-1", "project_id": "p-1", "title": "Task"}
    task = Task.from_dict(raw)
    assert task.completed is False
    assert task.description == ""
    assert task.contributor_ids == []

    loaded = Task.from_dict(task.to_dict())
    loaded.contributor_ids.append("u-1")
    assert task.contributor_ids == []


def test_relationships_resolve_through_state() -> None:
    alex = User(id="u-1", name="Alex")
    sam = User(id="u-2", name="Sam")
    project = Project(id="p-1", owner_id=alex.id, title="CLI Tool")
    task = Task(id="t-1", project_id=project.id, title="Build", contributor_ids=[sam.id])
    state = TrackerState(users=[alex, sam], projects=[project], tasks=[task])

    assert alex.projects(state) == [project]
    assert project.owner(state) is alex
    assert project.tasks(state) == [task]
    assert task.project(state) is project
    assert task.contributors(state) == [sam]
    assert sam in [user for p in alex.projects(state) for t in p.tasks(state)
                   for user in t.contributors(state)]


def test_tasks_for_user_includes_contributions_and_ownership() -> None:
    owner = User(id="u-1", name="Owner")
    contributor = User(id="u-2", name="Contributor")
    project = Project(id="p-1", owner_id=owner.id, title="P")
    owned = Task(id="t-1", project_id=project.id, title="Owned")
    shared = Task(id="t-2", project_id=project.id, title="Shared", contributor_ids=[contributor.id])
    state = TrackerState(users=[owner, contributor], projects=[project], tasks=[owned, shared])

    assert state.tasks_for_user(owner.id) == [owned, shared]
    assert state.tasks_for_user(contributor.id) == [shared]


@pytest.mark.parametrize("value", ["active", "ARCHIVED", " completed "])
def test_validate_status_accepts_known_values(value: str) -> None:
    assert validate_status(value, ("active", "archived", "completed")) == value.strip().lower()


def test_validate_status_rejects_unknown_values() -> None:
    with pytest.raises(ValueError, match="Invalid status"):
        validate_status("unknown", ("active", "archived"))
    with pytest.raises(ValueError, match="cannot be empty"):
        validate_status("  ", ("active",))
