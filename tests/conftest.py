"""Shared pytest fixtures."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from project_tracker.services import ProjectTracker  # noqa: E402


@pytest.fixture
def data_file(tmp_path: Path) -> Path:
    return tmp_path / "nested" / "tracker.json"


@pytest.fixture
def tracker(data_file: Path) -> ProjectTracker:
    return ProjectTracker.from_path(str(data_file))
