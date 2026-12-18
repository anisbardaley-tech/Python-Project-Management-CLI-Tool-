"""Tests for in-memory state operations and deletions."""

from __future__ import annotations

import pytest

from project_tracker.models import Project, Task, User
from project_tracker.state import TrackerState


def make_state() -> tuple[TrackerState, User, User, Project, Task, Task]:
    alex = User(id="u-1", name="Alex")
    sam = User(id="u-2", name="Sam")
    project = Project(id="p-1", owner_id=alex.id, title="CLI Tool")
    other = Project(id="p-2", owner_id=sam.id, title="Other")
    task = Task(id="t-1", project_id=project.id, title="Build", contributor_ids=[sam.id])
    foreign = Task(id="t-2", project_id=other.id, title="Review", contributor_ids=[alex.id])
    state = TrackerState(
        users=[alex, sam], projects=[project, other], tasks=[task, foreign]
    )
    return state, alex, sam, project, task, foreign


def test_lookups_are_case_insensitive() -> None:
    state, *_ = make_state()
    assert state.user_by_name("  aLeX ") is not None
    assert state.projects_with_title("cli tool")[0].id == "p-1"
    assert state.tasks_with_title("BUILD", project_id="p-1")[0].id == "t-1"
    assert state.user_by_id("missing") is None


def test_remove_project_cascades_tasks_only() -> None:
    state, _, _, project, _, foreign = make_state()
    removed = state.remove_project(project.id)

    assert [task.id for task in removed] == ["t-1"]
    assert [task.id for task in state.tasks] == ["t-2"]
    assert [p.id for p in state.projects] == ["p-2"]
    assert foreign in state.tasks


def test_remove_user_cascades_projects_and_contribution_links() -> None:
    state, alex, _, _, _, foreign = make_state()
    projects, tasks = state.remove_user(alex.id)

    assert [p.id for p in projects] == ["p-1"]
    assert [t.id for t in tasks] == ["t-1"]
    assert [user.id for user in state.users] == ["u-2"]
    assert [p.id for p in state.projects] == ["p-2"]
    assert [t.id for t in state.tasks] == ["t-2"]
    assert alex.id not in foreign.contributor_ids


def test_from_dict_validates_version_and_structure() -> None:
    with pytest.raises(ValueError, match="Unsupported data version"):
        TrackerState.from_dict({"version": 99})
    with pytest.raises(ValueError, match="JSON object"):
        TrackerState.from_dict([])
    with pytest.raises(ValueError, match="Malformed record"):
        TrackerState.from_dict({"users": [{"name": "No id"}]})


def test_to_dict_round_trip() -> None:
    state, *_ = make_state()
    assert TrackerState.from_dict(state.to_dict()).to_dict() == state.to_dict()
