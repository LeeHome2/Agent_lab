from collections.abc import Sequence
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Event, Status, Task

EventType = Literal["task.queued", "task.cancelled", "run.started", "run.completed", "run.failed", "run.cancelled"]
EVENT_TYPES: dict[str, EventType] = {
    Status.QUEUED: "task.queued",
    Status.CANCELLED: "task.cancelled",
    Status.RUNNING: "run.started",
    Status.COMPLETED: "run.completed",
    Status.FAILED: "run.failed",
}


class SceneEvent(BaseModel):
    schemaVersion: Literal[1] = 1
    source: Literal["core"] = "core"
    eventId: UUID
    eventType: EventType
    projectId: UUID
    taskId: UUID
    runId: UUID | None = None
    occurredAt: datetime


class SceneReplay(BaseModel):
    schemaVersion: Literal[1] = 1
    cursor: str
    hasMore: bool
    events: list[SceneEvent]


class SnapshotRequired(Exception):
    """The resume cursor needs to be replaced with a fresh scene snapshot."""


def cursor_for(scope: str, event_id: UUID | None) -> str:
    return f"{scope}:{event_id.hex if event_id else '-'}"


def scoped_events(columns: Sequence, project_ids: list[UUID]):
    return select(*columns).select_from(Event).join(Task, Task.id == Event.task_id).where(Task.project_id.in_(project_ids))


def latest_scene_event(project_ids: list[UUID]):
    return scoped_events((Event.stream_id,), project_ids).order_by(Event.stream_position.desc()).limit(1).scalar_subquery()


def read_replay(db: Session, scope: str, project_ids: list[UUID], after: str, limit: int) -> SceneReplay:
    prefix, separator, marker = after.partition(":")
    if not separator or prefix != scope:
        raise SnapshotRequired
    start = None
    if marker != "-":
        try:
            event_id = UUID(hex=marker)
        except ValueError as exc:
            raise SnapshotRequired from exc
        start = db.scalar(scoped_events((Event.stream_position,), project_ids).where(Event.stream_id == event_id))
        if start is None:
            raise SnapshotRequired

    query = scoped_events((Event, Task.project_id), project_ids)
    if start is not None:
        query = query.where(Event.stream_position > start)
    rows = db.execute(query.order_by(Event.stream_position).limit(limit + 1)).all()
    events = []
    for event, project_id in rows[:limit]:
        event_type = "run.cancelled" if event.status == Status.CANCELLED and event.run_id else EVENT_TYPES[event.status]
        events.append(SceneEvent(
            eventId=event.stream_id, eventType=event_type, projectId=project_id, taskId=event.task_id,
            runId=event.run_id, occurredAt=event.created_at,
        ))
    return SceneReplay(
        cursor=cursor_for(scope, events[-1].eventId) if events else after,
        hasMore=len(rows) > limit,
        events=events,
    )
