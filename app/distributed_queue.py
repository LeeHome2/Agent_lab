from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session

from app.models import Run, Status, Task, WorkerCredential, WorkerNode, WorkerProject
from app.queue import (
    DATA_LAB, LEASE_DURATION, LEASE_EXPIRED_ERROR, PROVIDER_PROBE, TEDOORI_OHOUSE,
    PostgresQueue, lease_deadline, start_run,
)
from app.worker_queue import Claim, QueueUnavailable
from app.development_contract import DEVELOPMENT
from app.tekken_contract import TEKKEN_REPLAY

OFFLINE_AFTER = timedelta(seconds=45)
MOCK = "mock"


def database_time(session: Session) -> datetime:
    return session.scalar(select(func.clock_timestamp()))


def report_presence(session: Session, node: WorkerNode) -> None:
    node.last_seen_at = database_time(session)


def claim_mock(session: Session, node: WorkerNode, instance_id: UUID, request_id: UUID) -> Claim | None:
    PostgresQueue.recover_expired_run(session)
    now = database_time(session)
    node.last_seen_at = now
    previous = session.scalar(select(Run).where(Run.node_id == node.id, Run.claim_request_id == request_id))
    if previous is not None:
        if previous.instance_id != instance_id:
            raise ValueError("Claim request belongs to another Worker instance.")
        if previous.status != Status.RUNNING or lease_deadline(previous) <= now:
            return None
        task = session.scalar(select(Task).where(Task.id == previous.task_id).with_for_update(skip_locked=True))
        if task is None:
            raise QueueUnavailable("Claim is being updated; retry the same request.")
        session.refresh(previous)
        if (previous.status != Status.RUNNING or task.status != Status.RUNNING
                or lease_deadline(previous) <= database_time(session)):
            return None
        return Claim(task.id, previous.id, task.payload, previous.lease_token)
    if session.scalar(select(exists().where(Run.node_id == node.id, Run.status == Status.RUNNING))):
        return None
    task = session.scalar(
        select(Task).where(
            Task.status == Status.QUEUED, Task.required_capability == MOCK,
            exists().where(WorkerProject.project_id == Task.project_id, WorkerProject.node_id == node.id),
        ).order_by(Task.created_at, Task.id).with_for_update(skip_locked=True).limit(1)
    )
    if task is None:
        return None
    run = start_run(
        session, task, f"node:{node.id}", renewable=True,
        node_id=node.id, instance_id=instance_id, request_id=request_id,
    )
    return Claim(task.id, run.id, task.payload, run.lease_token)


def check_running(session: Session, claim: Claim) -> bool:
    task, run = PostgresQueue.lock_claim(session, claim)
    if run.status == Status.CANCELLED:
        return True
    PostgresQueue.require_active_lease(task, run, database_time(session))
    return False


def renew_mock(session: Session, node: WorkerNode, claim: Claim) -> datetime:
    task, run = PostgresQueue.lock_claim(session, claim)
    now = database_time(session)
    PostgresQueue.require_active_lease(task, run, now)
    run.lease_expires_at = now + LEASE_DURATION
    node.last_seen_at = now
    return run.lease_expires_at


def routing_status(session: Session, task: Task) -> dict:
    capability = task.required_capability
    if capability is None or task.status != Status.QUEUED:
        return {"required_capability": capability, "waiting_reason": None}
    if capability == PROVIDER_PROBE:
        return {"required_capability": capability, "waiting_reason": "awaiting_local_probe"}
    if capability == DATA_LAB:
        return {"required_capability": capability, "waiting_reason": "awaiting_local_data_lab"}
    if capability == TEDOORI_OHOUSE:
        return {"required_capability": capability, "waiting_reason": "awaiting_local_ohouse"}
    if capability == TEKKEN_REPLAY:
        return {"required_capability": capability, "waiting_reason": "awaiting_local_tekken"}
    if capability == DEVELOPMENT:
        return {"required_capability": capability, "waiting_reason": "awaiting_development_worker"}
    now = database_time(session)
    eligible = (
        select(WorkerNode.last_seen_at)
        .join(WorkerProject, WorkerProject.node_id == WorkerNode.id)
        .where(
            WorkerProject.project_id == task.project_id, WorkerNode.disabled_at.is_(None),
            exists().where(
                WorkerCredential.node_id == WorkerNode.id, WorkerCredential.revoked_at.is_(None),
                WorkerCredential.expires_at > now,
            ),
        )
    )
    seen = session.scalars(eligible).all()
    reason = "awaiting_claim"
    if not seen:
        reason = "no_eligible_worker"
    elif not any(value is not None and value > now - OFFLINE_AFTER for value in seen):
        reason = "eligible_workers_offline"
    return {"required_capability": capability, "waiting_reason": reason}


def operational_status(session: Session) -> dict:
    now = database_time(session)
    rows = session.execute(select(WorkerNode.id, WorkerNode.last_seen_at, WorkerNode.disabled_at)).all()
    oldest = session.scalar(select(func.min(Task.updated_at)).where(
        Task.status == Status.QUEUED, Task.required_capability == MOCK,
    ))
    recovered = session.scalar(select(func.count()).select_from(Run).where(
        Run.node_id.is_not(None), Run.error == LEASE_EXPIRED_ERROR,
    ))
    return {
        "nodes": [{
            "node_id": row.id, "disabled": row.disabled_at is not None,
            "heartbeat_age_seconds": None if row.last_seen_at is None else max(0, int((now - row.last_seen_at).total_seconds())),
        } for row in rows],
        "oldest_queue_wait_seconds": None if oldest is None else max(0, int((now - oldest).total_seconds())),
        "recovered_attempts": recovered,
    }
