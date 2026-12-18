"""In-memory collection of entities plus relationship lookups."""

from __future__ import annotations

from dataclasses import dataclass, field

from .models import Project, Task, User
from .utils import normalize, utc_now

DATA_VERSION = 1


@dataclass
class TrackerState:
    """The complete persisted state of the tracker."""

    users: list[User] = field(default_factory=list)
    projects: list[Project] = field(default_factory=list)
    tasks: list[Task] = field(default_factory=list)
    version: int = DATA_VERSION

    def to_dict(self) -> dict:
        return {
            "version": DATA_VERSION,
            "users": [user.to_dict() for user in self.users],
            "projects": [project.to_dict() for project in self.projects],
            "tasks": [task.to_dict() for task in self.tasks],
        }

    @classmethod
    def from_dict(cls, raw: dict) -> TrackerState:
        if not isinstance(raw, dict):
            raise ValueError("The data file must contain a JSON object.")
        version = raw.get("version", DATA_VERSION)
        if version != DATA_VERSION:
            raise ValueError(f"Unsupported data version {version!r}; expected {DATA_VERSION}.")

        try:
            users = [User.from_dict(item) for item in raw.get("users", [])]
            projects = [Project.from_dict(item) for item in raw.get("projects", [])]
            tasks = [Task.from_dict(item) for item in raw.get("tasks", [])]
        except (TypeError, KeyError, AttributeError) as exc:
            raise ValueError(f"Malformed record in data file: {exc}") from exc

        return cls(users=users, projects=projects, tasks=tasks, version=DATA_VERSION)

    # --- basic lookups -------------------------------------------------
    def user_by_id(self, user_id: str) -> User | None:
        return next((user for user in self.users if user.id == user_id), None)

    def user_by_name(self, name: str) -> User | None:
        target = normalize(name)
        return next((user for user in self.users if normalize(user.name) == target), None)

    def project_by_id(self, project_id: str) -> Project | None:
        return next((project for project in self.projects if project.id == project_id), None)

    def task_by_id(self, task_id: str) -> Task | None:
        return next((task for task in self.tasks if task.id == task_id), None)

    def projects_with_title(self, title: str, owner_id: str | None = None) -> list[Project]:
        target = normalize(title)
        return [
            project
            for project in self.projects
            if normalize(project.title) == target
            and (owner_id is None or project.owner_id == owner_id)
        ]

    def tasks_with_title(self, title: str, project_id: str | None = None) -> list[Task]:
        target = normalize(title)
        return [
            task
            for task in self.tasks
            if normalize(task.title) == target
            and (project_id is None or task.project_id == project_id)
        ]

    # --- relationship helpers -----------------------------------------
    def projects_for(self, user_id: str) -> list[Project]:
        return [project for project in self.projects if project.owner_id == user_id]

    def tasks_for(self, project_id: str) -> list[Task]:
        return [task for task in self.tasks if task.project_id == project_id]

    def contributors_for(self, task_id: str) -> list[User]:
        task = self.task_by_id(task_id)
        if task is None:
            return []
        return [user for user_id in task.contributor_ids if (user := self.user_by_id(user_id))]

    def tasks_for_user(self, user_id: str) -> list[Task]:
        """Tasks a user contributes to, plus tasks in their own projects."""

        owned_project_ids = {project.id for project in self.projects_for(user_id)}
        return [
            task
            for task in self.tasks
            if user_id in task.contributor_ids or task.project_id in owned_project_ids
        ]

    # --- deletion helpers ---------------------------------------------
    def remove_task(self, task_id: str) -> None:
        self.tasks = [task for task in self.tasks if task.id != task_id]

    def remove_project(self, project_id: str) -> list[Task]:
        """Remove a project and return the tasks that were cascaded with it."""

        removed = self.tasks_for(project_id)
        self.tasks = [task for task in self.tasks if task.project_id != project_id]
        self.projects = [project for project in self.projects if project.id != project_id]
        return removed

    def remove_user(self, user_id: str) -> tuple[list[Project], list[Task]]:
        """Remove a user, their projects/tasks, and all contribution links."""

        removed_projects = self.projects_for(user_id)
        removed_tasks: list[Task] = []
        for project in removed_projects:
            removed_tasks.extend(self.remove_project(project.id))
        self.users = [user for user in self.users if user.id != user_id]
        for task in self.tasks:
            if user_id in task.contributor_ids:
                task.contributor_ids = [
                    contributor_id
                    for contributor_id in task.contributor_ids
                    if contributor_id != user_id
                ]
                touch(task)
        return removed_projects, removed_tasks


def touch(task: Task) -> None:
    """Update a task's modification timestamp."""

    task.updated_at = utc_now()
