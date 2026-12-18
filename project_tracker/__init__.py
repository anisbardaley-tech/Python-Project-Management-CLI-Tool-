"""Simulated multi-user project tracker with a command-line interface."""

from .services import ProjectTracker, TrackerError
from .storage import JSONFileRepository, StorageError

__all__ = [
    "ProjectTracker",
    "TrackerError",
    "JSONFileRepository",
    "StorageError",
]

__version__ = "1.0.0"
