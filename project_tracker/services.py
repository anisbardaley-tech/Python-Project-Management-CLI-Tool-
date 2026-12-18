"""Business logic for managing users, projects and tasks."""

from __future__ import annotations

from collections.abc import Iterable

from .models import Project, Task, User, validate_status
from .state import TrackerState
from .storage import JSONFileRepository
from .utils import clean_text, new_id, normalize, utc_now

PROJECT_STATUSES = ("active", "archived")
TASK_STATUSES = ("pending", "completed")


class TrackerError(Exception):
    """Raised for invalid commands or requested resources that do not exist."""


class ProjectTracker:
    """Coordinates validation, relationships and persistence of tracker data."""

    def __init__(self, repository: JSONFileRepository) -> None:
        self.repository = repository
        self.state: TrackerState = repository.load()

    @classmethod
    def from_path(cls, path: str) -> ProjectTracker:
        return cls(JSONFileRepository(path))

    @property
    def data_file(self):
        return self.repository.path

    def _save(self) -> None:
        self.repository.save(self.state)

    @staticmethod
    def _identifier(value: str, label: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise TrackerError(f"{label} is required.")
        return value.strip()

    @staticmethod
    def _text(value: str, label: str) -> str:
        try:
            return clean_text(value, label)
        except ValueError as exc:
            raise TrackerError(str(exc)) from exc

    # --- users ---------------------------------------------------------
    def add_user(self, name: str, email: str = "") -> User:
        name = self._text(name, "name")
        if self.state.user_by_name(name):
            raise TrackerError(f"User '{name}' already exists.")
        try:
            email = clean_text(email, "email") if email else ""
        except ValueError as exc:
            raise TrackerError(str(exc)) from exc
        user = User(id=new_id("u"), name=name, email=email)
        self.state.users.append(user)
        self._save()
        return user

    def list_users(self) -> list[User]:
        return sorted(self.state.users, key=lambda user: (normalize(user.name), user.id))

    def find_user(self, identifier: str) -> User:
        identifier = self._identifier(identifier, "User")
        user = self.state.user_by_id(identifier) or self.state.user_by_name(identifier)
        if user is None:
            raise TrackerError(f"No user found matching '{identifier}'.")
        return user

    def user_view(self, user: User) -> dict:
        data = user.to_dict()
        data["project_count"] = len(user.projects(self.state))
        return data

    # --- projects ------------------------------------------------------
    def add_project(self, user_identifier: str, title: str, description: str = "") -> Project:
        owner = self.find_user(user_identifier)
        title = self._text(title, "title")
        if self.state.projects_with_title(title):
            raise TrackerError(f"Project '{title}' already exists. Use a different title.")
        description = self._text(description, "description") if description else ""
        project = Project(
            id=new_id("p"), owner_id=owner.id, title=title, description=description
        )
        self.state.projects.append(project)
        self._save()
        return project

    def list_projects(
        self, user: str | None = None, query: str | None = None, status: str | None = None
    ) -> list[Project]:
        projects = list(self.state.projects)
        if user:
            owner = self.find_user(user)
            projects = [project for project in projects if project.owner_id == owner.id]

        if query and query.strip():
            needle = normalize(query)
            projects = [
                project
                for project in projects
                if needle in normalize(project.title)
                or needle in normalize(project.description)
                or needle in normalize(self.owner_name(project))
            ]

        if status and status.strip():
            value = self._filter_status(status, PROJECT_STATUSES)
            if value != "all":
                projects = [project for project in projects if project.status == value]

        return sorted(projects, key=lambda project: (normalize(project.title), project.id))

    def find_project(self, identifier: str, user: str | None = None) -> Project:
        identifier = self._identifier(identifier, "Project")
        owner = self.find_user(user) if user else None
        project = self.state.project_by_id(identifier)
        if project is not None and (owner is None or project.owner_id == owner.id):
            return project

        matches = self.state.projects_with_title(
            identifier, owner_id=owner.id if owner else None
        )
        if not matches:
            raise TrackerError(f"No project found matching '{identifier}'.")
        if len(matches) > 1:
            raise TrackerError(
                f"Multiple projects match '{identifier}'. Use --id to select one."
            )
        return matches[0]

    def update_project(
        self,
        project: Project,
        title: str | None = None,
        description: str | None = None,
        status: str | None = None,
    ) -> Project:
        changed = False
        if title is not None:
            title = self._text(title, "title")
            clash = [
                item
                for item in self.state.projects_with_title(title)
                if item.id != project.id
            ]
            if clash:
                raise TrackerError(f"Project '{title}' already exists.")
            if title != project.title:
                project.title = title
                changed = True
        if description is not None:
            description = self._text(description, "description") if description else ""
            if description != project.description:
                project.description = description
                changed = True
        if status is not None:
            try:
                status = validate_status(status, PROJECT_STATUSES)
            except ValueError as exc:
                raise TrackerError(str(exc)) from exc
            if status != project.status:
                project.status = status
                changed = True
        if changed:
            project.updated_at = utc_now()
            self._save()
        return project

    def project_view(self, project: Project) -> dict:
        tasks = project.tasks(self.state)
        data = project.to_dict()
        data["owner_name"] = self.owner_name(project)
        data["task_count"] = len(tasks)
        data["completed_task_count"] = sum(1 for task in tasks if task.completed)
        return data

    def delete_project(self, project: Project) -> list[Task]:
        removed_tasks = self.state.remove_project(project.id)
        self._save()
        return removed_tasks

    # --- tasks ---------------------------------------------------------
    def add_task(
        self,
        project_identifier: str,
        title: str,
        description: str = "",
        contributors: Iterable[str] = (),
    ) -> Task:
        project = self.find_project(project_identifier)
        title = self._text(title, "title")
        if self.state.tasks_with_title(title, project_id=project.id):
            raise TrackerError(
                f"Task '{title}' already exists in project '{project.title}'."
            )
        description = self._text(description, "description") if description else ""
        task = Task(
            id=new_id("t"),
            project_id=project.id,
            title=title,
            description=description,
        )
        for identifier in contributors:
            contributor = self.find_user(identifier)
            if contributor.id not in task.contributor_ids:
                task.contributor_ids.append(contributor.id)
        self.state.tasks.append(task)
        self._save()
        return task

    def list_tasks(
        self,
        project: str | None = None,
        user: str | None = None,
        status: str | None = None,
        query: str | None = None,
    ) -> list[Task]:
        tasks = list(self.state.tasks)
        if project:
            selected = self.find_project(project)
            tasks = [task for task in tasks if task.project_id == selected.id]
        if user:
            contributor = self.find_user(user)
            visible_ids = {item.id for item in self.state.tasks_for_user(contributor.id)}
            tasks = [task for task in tasks if task.id in visible_ids]

        if status and status.strip():
            value = self._filter_status(status, TASK_STATUSES)
            if value != "all":
                wanted = value == "completed"
                tasks = [task for task in tasks if task.completed is wanted]

        if query and query.strip():
            needle = normalize(query)
            tasks = [
                task
                for task in tasks
                if needle in normalize(task.title)
                or needle in normalize(task.description)
                or needle in normalize(self.project_title(task))
                or any(
                    needle in normalize(user.name)
                    for user in task.contributors(self.state)
                )
            ]

        return sorted(
            tasks,
            key=lambda task: (task.completed, normalize(task.title), task.id),
        )

    def find_task(self, identifier: str, project: str | None = None) -> Task:
        identifier = self._identifier(identifier, "Task")
        selected_project = self.find_project(project) if project else None
        task = self.state.task_by_id(identifier)
        if task is not None and (
            selected_project is None or task.project_id == selected_project.id
        ):
            return task

        matches = self.state.tasks_with_title(
            identifier, project_id=selected_project.id if selected_project else None
        )
        if not matches:
            raise TrackerError(f"No task found matching '{identifier}'.")
        if len(matches) > 1:
            raise TrackerError(
                f"Multiple tasks match '{identifier}'. Use --id to select one."
            )
        return matches[0]

    def complete_task(self, task: Task) -> Task:
        if not task.completed:
            task.completed = True
            task.completed_at = utc_now()
            task.updated_at = task.completed_at
            self._save()
        return task

    def update_task(
        self, task: Task, title: str | None = None, description: str | None = None
    ) -> Task:
        changed = False
        if title is not None:
            title = self._text(title, "title")
            clash = [
                item
                for item in self.state.tasks_with_title(title, project_id=task.project_id)
                if item.id != task.id
            ]
            if clash:
                raise TrackerError(f"Task '{title}' already exists in this project.")
            if title != task.title:
                task.title = title
                changed = True
        if description is not None:
            description = self._text(description, "description") if description else ""
            if description != task.description:
                task.description = description
                changed = True
        if changed:
            task.updated_at = utc_now()
            self._save()
        return task

    def add_contributor(self, task: Task, user_identifier: str) -> User:
        user = self.find_user(user_identifier)
        if user.id in task.contributor_ids:
            raise TrackerError(f"'{user.name}' is already assigned to task '{task.title}'.")
        task.contributor_ids.append(user.id)
        task.updated_at = utc_now()
        self._save()
        return user

    def remove_contributor(self, task: Task, user_identifier: str) -> User:
        user = self.find_user(user_identifier)
        if user.id not in task.contributor_ids:
            raise TrackerError(f"'{user.name}' is not assigned to task '{task.title}'.")
        task.contributor_ids.remove(user.id)
        task.updated_at = utc_now()
        self._save()
        return user

    def task_view(self, task: Task) -> dict:
        data = task.to_dict()
        data["project_title"] = self.project_title(task)
        data["contributors"] = [user.name for user in task.contributors(self.state)]
        return data

    def delete_task(self, task: Task) -> None:
        self.state.remove_task(task.id)
        self._save()

    # --- maintenance ---------------------------------------------------
    def delete_user(self, user: User) -> tuple[list[Project], list[Task]]:
        projects, tasks = self.state.remove_user(user.id)
        self._save()
        return projects, tasks

    def stats(self) -> dict:
        return {
            "users": len(self.state.users),
            "projects": len(self.state.projects),
            "tasks": len(self.state.tasks),
            "completed_tasks": sum(1 for task in self.state.tasks if task.completed),
            "pending_tasks": sum(1 for task in self.state.tasks if not task.completed),
            "data_file": str(self.data_file),
        }

    # --- internal helpers ----------------------------------------------
    def owner_name(self, project: Project) -> str:
        owner = project.owner(self.state)
        return owner.name if owner else "(deleted user)"

    def project_title(self, task: Task) -> str:
        project = task.project(self.state)
        return project.title if project else "(deleted project)"

    @staticmethod
    def _filter_status(value: str, allowed: tuple[str, ...]) -> str:
        try:
            return validate_status(value, allowed + ("all",))
        except ValueError as exc:
            raise TrackerError(str(exc)) from exc
