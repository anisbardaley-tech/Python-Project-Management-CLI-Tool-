"""JSON file persistence for the tracker state."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from .state import TrackerState


class StorageError(Exception):
    """Raised when the data file cannot be read or written."""


class JSONFileRepository:
    """Load and atomically save :class:`TrackerState` in a local JSON file."""

    def __init__(self, path: str | Path = "project_tracker.json") -> None:
        self.path = Path(path).expanduser()

    def exists(self) -> bool:
        return self.path.is_file()

    def load(self) -> TrackerState:
        """Return persisted state, or an empty state when no file exists yet."""

        if not self.exists():
            return TrackerState()
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except OSError as exc:
            raise StorageError(f"Could not read data file '{self.path}': {exc}") from exc
        except json.JSONDecodeError as exc:
            raise StorageError(
                f"Data file '{self.path}' is not valid JSON: {exc.msg} "
                f"(line {exc.lineno}, column {exc.colno})."
            ) from exc

        try:
            return TrackerState.from_dict(raw)
        except (ValueError, TypeError) as exc:
            raise StorageError(f"Data file '{self.path}' is invalid: {exc}") from exc

    def save(self, state: TrackerState) -> None:
        """Write state to disk, replacing the old file only after a full write."""

        temp_path: str | None = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            descriptor, temp_path = tempfile.mkstemp(
                prefix=f".{self.path.name}.", suffix=".tmp", dir=self.path.parent
            )
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                json.dump(state.to_dict(), handle, indent=2, ensure_ascii=False)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_path, self.path)
            temp_path = None
        except (OSError, TypeError, ValueError) as exc:
            raise StorageError(f"Could not save data file '{self.path}': {exc}") from exc
        finally:
            if temp_path is not None:
                try:
                    os.unlink(temp_path)
                except OSError:
                    pass
