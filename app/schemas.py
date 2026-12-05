from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool

from app.models import Status

RunStatus = Literal["running", "completed", "failed", "cancelled"]


class ProjectIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    name: str = Field(min_length=1, max_length=120)


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    created_at: datetime


class ProjectPage(BaseModel):
    items: list[ProjectOut]
    next_cursor: UUID | None


class TaskSummary(BaseModel):
    total: int
    queued: int
    running: int
    completed: int
    failed: int
    cancelled: int


class MockPayload(BaseModel):
    model_config = ConfigDict(extra="allow")

    fail: StrictBool = False
    delay_ms: int = Field(default=0, strict=True, ge=0, le=5000)


class TaskIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    payload: MockPayload = Field(default_factory=MockPayload)
    required_capability: Literal["mock", "provider_probe"] | None = None


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    title: str
    payload: dict
    status: Status
    created_at: datetime
    updated_at: datetime


class TaskListItem(BaseModel):
    id: UUID
    project_id: UUID
    title: str
    status: Status
    created_at: datetime
    updated_at: datetime
    last_run_id: UUID | None
    last_run_status: RunStatus | None
    attempt_count: int


class TaskPage(BaseModel):
    items: list[TaskListItem]
    next_cursor: UUID | None


class RetryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: UUID


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    task_id: UUID
    attempt: int
    worker_id: str
    status: RunStatus
    started_at: datetime
    finished_at: datetime | None
    result: dict | None
    error: str | None


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_id: UUID
    run_id: UUID | None
    status: Status
    created_at: datetime
