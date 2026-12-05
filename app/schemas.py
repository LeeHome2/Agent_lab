from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

from app.models import Status
from app.development_contract import DEVELOPMENT, DevelopmentPlan
from app.tekken_contract import TEKKEN_REPLAY, TekkenPayload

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
    required_capability: Literal["mock", "provider_probe", "data_lab", "tedoori_ohouse", "tekken_replay", "development"] | None = None

    @model_validator(mode="after")
    def operator_configured_payload(self):
        if self.required_capability in {"data_lab", "tedoori_ohouse"} and self.payload.model_fields_set:
            raise ValueError("This local worker takes operator input and requires an empty task payload.")
        if self.required_capability == TEKKEN_REPLAY:
            TekkenPayload.model_validate(self.payload.model_dump(exclude_unset=True))
        if self.required_capability == DEVELOPMENT:
            DevelopmentPlan.model_validate(self.payload.model_dump(exclude_unset=True))
        return self


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    title: str
    payload: dict
    required_capability: str | None = None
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
