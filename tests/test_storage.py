"""Tests for JSON file persistence."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from project_tracker.models import Project, User
from project_tracker.state import TrackerState
from project_tracker.storage import JSONFileRepository, StorageError


def test_missing_file_loads_empty_state(data_file: Path) -> None:
    repository = JSONFileRepository(data_file)
    assert not repository.exists()
    assert repository.load() == TrackerState()


def test_save_creates_parents_and_round_trips(data_file: Path) -> None:
    repository = JSONFileRepository(data_file)
    state = TrackerState(
        users=[User(id="u-1", name="Alex")],
        projects=[Project(id="p-1", owner_id="u-1", title="CLI Tool")],
    )

    repository.save(state)

    assert repository.exists()
    assert data_file.is_file()
    assert repository.load() == state
    raw = json.loads(data_file.read_text(encoding="utf-8"))
    assert raw["version"] == 1
    assert raw["users"][0]["name"] == "Alex"


def test_save_is_atomic_without_temp_leftovers(data_file: Path) -> None:
    repository = JSONFileRepository(data_file)
    repository.save(TrackerState())
    repository.save(TrackerState(users=[User(id="u-1", name="Alex")]))

    leftovers = [p.name for p in data_file.parent.iterdir() if ".tmp" in p.name]
    assert leftovers == []
    assert [user.name for user in repository.load().users] == ["Alex"]


def test_corrupt_json_raises_storage_error(data_file: Path) -> None:
    data_file.parent.mkdir(parents=True, exist_ok=True)
    data_file.write_text("{ not json", encoding="utf-8")

    with pytest.raises(StorageError, match="not valid JSON"):
        JSONFileRepository(data_file).load()


def test_invalid_payload_raises_storage_error(data_file: Path) -> None:
    data_file.parent.mkdir(parents=True, exist_ok=True)
    data_file.write_text(json.dumps({"version": 2}), encoding="utf-8")

    with pytest.raises(StorageError, match="Unsupported data version"):
        JSONFileRepository(data_file).load()


def test_save_failure_reports_storage_error(tmp_path: Path) -> None:
    target = tmp_path / "not-a-directory" / "data.json"
    (tmp_path / "not-a-directory").write_text("blocked", encoding="utf-8")

    with pytest.raises(StorageError, match="Could not save"):
        JSONFileRepository(target).save(TrackerState())
