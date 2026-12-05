from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint,
    FetchedValue, Float, Identity, Index, Integer, LargeBinary, String, Text, UniqueConstraint, func, text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Status(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class Base(DeclarativeBase):
    pass


class Project(Base):
    __tablename__ = "projects"
    __table_args__ = (Index("ix_projects_created", "created_at", "id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'failed', 'cancelled')",
            name="task_status",
        ),
        CheckConstraint(
            "required_capability IN ('mock', 'provider_probe', 'data_lab', 'tedoori_ohouse', 'tekken_replay', 'development')",
            name="task_worker_capability",
        ),
        Index("ix_tasks_queue", "status", "created_at", "id"),
        Index("ix_tasks_project_created", "project_id", "created_at", "id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    payload: Mapped[dict] = mapped_column(JSONB)
    required_capability: Mapped[str | None] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(10), default=Status.QUEUED)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Run(Base):
    __tablename__ = "runs"
    __table_args__ = (
        CheckConstraint("status IN ('running', 'completed', 'failed', 'cancelled')", name="run_status"),
        CheckConstraint("attempt > 0", name="run_positive_attempt"),
        UniqueConstraint("task_id", "attempt", name="run_task_attempt"),
        UniqueConstraint("task_id", "id", name="run_task_id"),
        UniqueConstraint("node_id", "claim_request_id", name="run_worker_request"),
        CheckConstraint(
            "(node_id IS NULL AND instance_id IS NULL AND claim_request_id IS NULL) OR "
            "(node_id IS NOT NULL AND instance_id IS NOT NULL AND claim_request_id IS NOT NULL AND lease_token IS NOT NULL)",
            name="run_worker_owner",
        ),
        Index("ix_runs_worker_active", "node_id", unique=True,
              postgresql_where=text("node_id IS NOT NULL AND status = 'running'")),
        Index("ix_runs_active_started_at", "started_at", "id", postgresql_where=text("status = 'running'")),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    task_id: Mapped[UUID] = mapped_column(ForeignKey("tasks.id"))
    attempt: Mapped[int] = mapped_column(Integer)
    worker_id: Mapped[str] = mapped_column(String(160))
    node_id: Mapped[UUID | None] = mapped_column(ForeignKey("worker_nodes.id", name="run_worker_node"))
    instance_id: Mapped[UUID | None]
    claim_request_id: Mapped[UUID | None]
    status: Mapped[str] = mapped_column(String(10), default=Status.RUNNING)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    lease_token: Mapped[UUID | None]
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    result: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    error: Mapped[str | None] = mapped_column(Text)


class DevelopmentReview(Base):
    __tablename__ = "development_reviews"

    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id"), primary_key=True)
    decision: Mapped[str] = mapped_column(String(20))
    note: Mapped[str] = mapped_column(Text)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class WorkerSample(Base):
    __tablename__ = "worker_samples"

    worker_id: Mapped[str] = mapped_column(String(160), primary_key=True)
    run_id: Mapped[UUID | None] = mapped_column(ForeignKey("runs.id"))
    sampled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cpu_percent: Mapped[float | None] = mapped_column(Float)
    rss_bytes: Mapped[int | None] = mapped_column(BigInteger)


class WorkerNode(Base):
    __tablename__ = "worker_nodes"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    label: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    disabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class WorkerProject(Base):
    __tablename__ = "worker_projects"

    node_id: Mapped[UUID] = mapped_column(ForeignKey("worker_nodes.id"), primary_key=True)
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id"), primary_key=True, index=True)


class WorkerCredential(Base):
    __tablename__ = "worker_credentials"
    __table_args__ = (CheckConstraint("octet_length(secret_digest) = 32", name="worker_credential_digest"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    node_id: Mapped[UUID] = mapped_column(ForeignKey("worker_nodes.id"), index=True)
    secret_digest: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rotated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SceneEventClock(Base):
    __tablename__ = "scene_event_clock"
    __table_args__ = (CheckConstraint("singleton", name="scene_event_clock_singleton"),)

    singleton: Mapped[bool] = mapped_column(Boolean, primary_key=True)
    position: Mapped[int] = mapped_column(BigInteger)
    cursor_epoch: Mapped[UUID] = mapped_column(server_default=func.gen_random_uuid())


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (
        ForeignKeyConstraint(["task_id", "run_id"], ["runs.task_id", "runs.id"]),
        CheckConstraint(
            "(status = 'queued' AND run_id IS NULL) OR status = 'cancelled' OR "
            "(status IN ('running', 'completed', 'failed') AND run_id IS NOT NULL)",
            name="event_status_run",
        ),
        Index("ix_events_task_sequence", "task_id", "id"),
        Index("ix_events_stream_position", "stream_position", unique=True),
        Index("ix_events_stream_id", "stream_id", unique=True),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    stream_position: Mapped[int] = mapped_column(BigInteger, server_default=FetchedValue())
    stream_id: Mapped[UUID] = mapped_column(server_default=func.gen_random_uuid())
    task_id: Mapped[UUID] = mapped_column(ForeignKey("tasks.id"))
    run_id: Mapped[UUID | None]
    status: Mapped[str] = mapped_column(String(10))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
