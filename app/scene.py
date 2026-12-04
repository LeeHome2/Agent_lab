import os
from datetime import datetime
from functools import lru_cache
from hashlib import sha256
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, TypeAdapter
from sqlalchemy import case, func, select, true
from sqlalchemy.orm import Session

from app.models import Project, Run, SceneEventClock, Status, Task
from app.scene_events import cursor_for, latest_scene_event

Room = Literal["control", "workspace", "server", "lounge"]
SceneStatus = Literal["idle", "queued", "working", "completed", "failed", "cancelled"]


class SceneProject(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: UUID
    label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
    room_id: Room
    gallery_id: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9-]{0,39}$")] | None = None


class SceneSlot(BaseModel):
    id: str
    label: str
    roomId: Room
    status: SceneStatus
    projectId: UUID
    galleryId: str | None = None
    taskId: UUID | None = None
    runId: UUID | None = None
    updatedAt: datetime


class SceneState(BaseModel):
    schemaVersion: Literal[1] = 1
    source: Literal["live"] = "live"
    connection: Literal["connected"] = "connected"
    observedAt: datetime
    cursor: str
    agents: list[SceneSlot]


_projects_type = TypeAdapter(Annotated[list[SceneProject], Field(max_length=12)])


@lru_cache(maxsize=8)
def parse_scene_projects(raw: str) -> tuple[SceneProject, ...]:
    projects = _projects_type.validate_json(raw)
    if len({item.project_id for item in projects}) != len(projects):
        raise ValueError("Duplicate scene project")
    return tuple(projects)


def configured_scene_projects() -> tuple[SceneProject, ...]:
    return parse_scene_projects(os.environ.get("SCENE_PROJECTS", "[]"))


def scene_scope(configured: tuple[SceneProject, ...], epoch: UUID) -> str:
    return sha256(epoch.bytes + _projects_type.dump_json(list(configured))).hexdigest()[:32]


def read_scene(db: Session, configured: tuple[SceneProject, ...]) -> SceneState:
    project_ids = [item.project_id for item in configured]
    tick = select(
        func.statement_timestamp().label("observed_at"),
        latest_scene_event(project_ids).label("event_id"),
        select(SceneEventClock.cursor_epoch).scalar_subquery().label("cursor_epoch"),
    ).subquery()
    projects = (
        select(Project.id, Project.created_at)
        .where(Project.id.in_(project_ids))
        .subquery()
    )
    priority = case((Task.status == Status.RUNNING, 0), (Task.status == Status.QUEUED, 1), else_=2)
    activity = (
        select(Task.id, Task.status, Task.updated_at)
        .where(Task.project_id == projects.c.id)
        .order_by(priority, Task.updated_at.desc(), Task.id.desc())
        .limit(1)
        .correlate(projects)
        .lateral()
    )
    # A retry in the queue has no active attempt. Terminal and running states show their latest run.
    attempt = (
        select(Run.id)
        .where(Run.task_id == activity.c.id, activity.c.status != Status.QUEUED)
        .order_by(Run.attempt.desc())
        .limit(1)
        .correlate(activity)
        .lateral()
    )
    query = (
        select(
            tick.c.observed_at, tick.c.event_id, tick.c.cursor_epoch, projects.c.id.label("project_id"),
            projects.c.created_at,
            activity.c.id.label("task_id"), activity.c.status, activity.c.updated_at,
            attempt.c.id.label("run_id"),
        )
        .select_from(tick)
        .outerjoin(projects, true())
        .outerjoin(activity, true())
        .outerjoin(attempt, true())
    )
    rows = db.execute(query).all()
    by_project = {row.project_id: row for row in rows}
    slots = []
    for item in configured:
        row = by_project.get(item.project_id)
        if row is None:
            continue
        slots.append(SceneSlot(
            id=f"project:{item.project_id}",
            label=item.label,
            roomId=item.room_id,
            status="working" if row.status == Status.RUNNING else row.status or "idle",
            projectId=item.project_id,
            galleryId=item.gallery_id,
            taskId=row.task_id,
            runId=row.run_id,
            updatedAt=row.updated_at or row.created_at,
        ))
    return SceneState(
        observedAt=rows[0].observed_at, agents=slots,
        cursor=cursor_for(scene_scope(configured, rows[0].cursor_epoch), rows[0].event_id),
    )
