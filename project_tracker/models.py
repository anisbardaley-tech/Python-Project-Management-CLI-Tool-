"""Domain entities for users, projects and tasks.

The entities are intentionally plain dataclasses. Relationships are expressed
with ids and resolved through :class:`~project_tracker.state.TrackerState`,
which keeps the objects serializable and free of circular references.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from .utils import clean_text, utc_now

if TYPE_CHECKING:  # pragma: no cover - imported only by type checkers
    from .state import TrackerState


@dataclass
class User:
    """A person who owns projects and may contribute to tasks."""

    id: str
    name: str
    email: str = ""
    created_at: str = field(default_factory=utc_now)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, raw: dict) -> User:
        return cls(
            id=str(raw["id"]),
            name=str(raw["name"]),
            email=str(raw.get("email", "")),
            created_at=str(raw.get("created_at", utc_now())),
        )

    def projects(self, state: TrackerState) -> list[Project]:
        """Projects owned by this user (one-to-many relationship)."""

        return state.projects_for(self.id)

    def __str__(self) -> str:
        return f"{self.name} ({self.id})"


@dataclass
class Project:
    """A project owned by exactly one user and containing many tasks."""

    id: str
    owner_id: str
    title: str
    description: str = ""
    status: str = "active"
    created_at: str = field(default_factory=utc_now)
    updated_at: str = field(default_factory=utc_now)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "owner_id": self.owner_id,
            "title": self.title,
            "description": self.description,
            "status": self.status,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, raw: dict) -> Project:
        return cls(
            id=str(raw["id"]),
            owner_id=str(raw["owner_id"]),
            title=str(raw["title"]),
            description=str(raw.get("description", "")),
            status=str(raw.get("status", "active")),
            created_at=str(raw.get("created_at", utc_now())),
            updated_at=str(raw.get("updated_at", raw.get("created_at", utc_now()))),
        )

    def owner(self, state: TrackerState) -> User | None:
        return state.user_by_id(self.owner_id)

    def tasks(self, state: TrackerState) -> list[Task]:
        """Tasks belonging to this project (one-to-many relationship)."""

        return state.tasks_for(self.id)

    def __str__(self) -> str:
        return f"{self.title} ({self.id})"


@dataclass
class Task:
    """A unit of work belonging to a project, with many possible contributors."""

    id: str
    project_id: str
    title: str
    description: str = ""
    completed: bool = False
    created_at: str = field(default_factory=utc_now)
    updated_at: str = field(default_factory=utc_now)
    completed_at: str = ""
    contributor_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "project_id": self.project_id,
            "title": self.title,
            "description": self.description,
            "completed": self.completed,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "completed_at": self.completed_at,
            "contributor_ids": list(self.contributor_ids),
        }

    @classmethod
    def from_dict(cls, raw: dict) -> Task:
        return cls(
            id=str(raw["id"]),
            project_id=str(raw["project_id"]),
            title=str(raw["title"]),
            description=str(raw.get("description", "")),
            completed=bool(raw.get("completed", False)),
            created_at=str(raw.get("created_at", utc_now())),
            updated_at=str(raw.get("updated_at", raw.get("created_at", utc_now()))),
            completed_at=str(raw.get("completed_at", "")),
            contributor_ids=[str(item) for item in raw.get("contributor_ids", [])],
        )

    def project(self, state: TrackerState) -> Project | None:
        return state.project_by_id(self.project_id)

    def contributors(self, state: TrackerState) -> list[User]:
        """Users assigned to this task (many-to-many relationship)."""

        return state.contributors_for(self.id)

    def __str__(self) -> str:
        status = "done" if self.completed else "pending"
        return f"{self.title} [{status}] ({self.id})"


def validate_status(status: str, allowed: tuple[str, ...]) -> str:
    """Validate a status value and return its lower-case form."""

    value = clean_text(status, "status").lower()
    if value not in allowed:
        choices = ", ".join(allowed)
        raise ValueError(f"Invalid status '{status}'. Choose from: {choices}.")
    return value
