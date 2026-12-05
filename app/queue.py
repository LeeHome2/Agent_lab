from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy import exists, func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.models import Event, Run, Status, Task
from app.tekken_contract import TEKKEN_REPLAY
from app.worker_queue import Claim, LeaseExpired, QueueUnavailable, RunCancelled


LEASE_DURATION = timedelta(seconds=30)
MAX_ATTEMPTS = 3
PROVIDER_PROBE = "provider_probe"
DATA_LAB = "data_lab"
TEDOORI_OHOUSE = "tedoori_ohouse"
LEASE_EXPIRED_ERROR = "Worker execution lease expired"


def lease_deadline(run: Run) -> datetime:
    return run.lease_expires_at or run.started_at + LEASE_DURATION


def lease_was_lost(run: Run) -> bool:
    return (
        run.error == LEASE_EXPIRED_ERROR
        and run.finished_at is not None
        and run.finished_at >= lease_deadline(run)
    )


def transition(
    task: Task, status: Status, *, run_id: UUID | None = None, at: datetime | None = None
) -> Event:
    task.status = status
    task.updated_at = at if at is not None else datetime.now(timezone.utc)
    return Event(task_id=task.id, run_id=run_id, status=status)


class PostgresQueue:
    def __init__(self, sessions: sessionmaker):
        self.sessions = sessions

    def claim(self, worker_id: str, *, renewable: bool = True) -> Claim | None:
        return self._claim(worker_id, Task.required_capability.is_(None), renewable=renewable)

    def claim_probe(self, project_id: UUID) -> Claim | None:
        return self._claim(
            "local-provider-probe",
            Task.required_capability == PROVIDER_PROBE,
            Task.project_id == project_id,
            renewable=True,
        )

    def claim_data_lab(self, project_id: UUID) -> Claim | None:
        return self._claim(
            "local-data-lab", Task.required_capability == DATA_LAB, Task.project_id == project_id, renewable=True,
        )

    def claim_ohouse(self, project_id: UUID) -> Claim | None:
        return self._claim(
            "local-tedoori-ohouse", Task.required_capability == TEDOORI_OHOUSE,
            Task.project_id == project_id, renewable=True,
        )

    def claim_tekken(self, project_id: UUID, worker_id: str) -> Claim | None:
        return self.claim_local_project(project_id, worker_id, TEKKEN_REPLAY)

    def claim_local_project(self, project_id: UUID, worker_id: str, capability: str) -> Claim | None:
        return self._claim(worker_id, Task.required_capability == capability,
                           Task.project_id == project_id, renewable=True)

    def claim_subscription_probe(self, project_id: UUID, task_id: UUID) -> Claim | None:
        return self._claim(
            "local-subscription-probe",
            Task.required_capability == PROVIDER_PROBE,
            Task.project_id == project_id,
            Task.id == task_id,
            ~exists().where(Run.task_id == Task.id),
            renewable=True,
        )

    def _claim(self, worker_id: str, *filters, renewable: bool) -> Claim | None:
        with self.sessions.begin() as session:
            self.recover_expired_run(session)
            task = session.scalar(
                select(Task)
                .where(Task.status == Status.QUEUED, *filters)
                .order_by(Task.created_at, Task.id)
                .with_for_update(skip_locked=True)
                .limit(1)
            )
            if task is None:
                return None

            run = start_run(session, task, worker_id, renewable=renewable)
            return Claim(task.id, run.id, task.payload, run.lease_token)

    @staticmethod
    def recover_expired_run(session: Session) -> bool:
        now = session.scalar(select(func.clock_timestamp()))
        deadline = func.coalesce(Run.lease_expires_at, Run.started_at + LEASE_DURATION)
        candidate = session.execute(
            select(Task, Run.id)
            .join(Run, Run.task_id == Task.id)
            .where(Task.status == Status.RUNNING, Run.status == Status.RUNNING, deadline <= now)
            .order_by(deadline, Run.id)
            .with_for_update(of=Task, skip_locked=True)
            .limit(1)
        ).first()
        if candidate is None:
            return False

        task, run_id = candidate
        run = session.get(Run, run_id)
        # Read the run again after acquiring the task lock to avoid a stale join result.
        if run.status != Status.RUNNING or lease_deadline(run) > now:
            return False
        abandon_run(session, task, run, now)
        return True

    @staticmethod
    def lock_claim(session: Session, claim: Claim) -> tuple[Task, Run]:
        task = session.get(Task, claim.task_id, with_for_update=True)
        run = session.get(Run, claim.run_id)
        if (task is None or run is None or run.task_id != task.id or run.lease_token != claim.lease_token
                or (run.node_id, run.instance_id) != (claim.node_id, claim.instance_id)):
            raise ValueError("Claim does not match a task, run and lease owner.")
        return task, run

    @staticmethod
    def require_active_lease(task: Task, run: Run, now: datetime) -> None:
        if run.status == Status.CANCELLED:
            raise RunCancelled("Worker execution was cancelled")
        if lease_was_lost(run) or (
            run.status == Status.RUNNING and lease_deadline(run) <= now
        ):
            raise LeaseExpired(LEASE_EXPIRED_ERROR)
        if task.status != Status.RUNNING or run.status != Status.RUNNING:
            raise ValueError("Task and run must both be running.")

    def renew(self, claim: Claim) -> datetime:
        if claim.lease_token is None:
            raise ValueError("Claim does not have a renewable lease.")
        try:
            with self.sessions.begin() as session:
                task, run = self.lock_claim(session, claim)
                now = session.scalar(select(func.clock_timestamp()))
                self.require_active_lease(task, run, now)
                run.lease_expires_at = now + LEASE_DURATION
                return run.lease_expires_at
        except OperationalError as exc:
            raise QueueUnavailable("Lease renewal database connection failed") from exc

    def is_cancelled(self, claim: Claim) -> bool:
        with self.sessions() as session:
            status = session.scalar(
                select(Run.status).where(Run.id == claim.run_id, Run.task_id == claim.task_id, Run.node_id.is_(None))
            )
        if status is None:
            raise ValueError("Claim does not match a task and run.")
        return status == Status.CANCELLED

    def finish(
        self, claim: Claim, *, result: dict | None = None, error: str | None = None
    ) -> None:
        with self.sessions.begin() as session:
            finish_run(session, claim, result=result, error=error)


def start_run(
    session: Session, task: Task, worker_id: str, *, renewable: bool,
    node_id: UUID | None = None, instance_id: UUID | None = None, request_id: UUID | None = None,
) -> Run:
    last_attempt = session.scalar(select(func.max(Run.attempt)).where(Run.task_id == task.id))
    run = Run(
        task_id=task.id, attempt=(last_attempt or 0) + 1, worker_id=worker_id, status=Status.RUNNING,
        started_at=session.scalar(select(func.clock_timestamp())), lease_token=uuid4() if renewable else None,
        node_id=node_id, instance_id=instance_id, claim_request_id=request_id,
    )
    session.add(run)
    session.flush()
    session.add(transition(task, Status.RUNNING, run_id=run.id, at=run.started_at))
    return run


def finish_run(session: Session, claim: Claim, *, result: dict | None, error: str | None) -> None:
    if (result is None) == (error is None):
        raise ValueError("Provide exactly one of result or error.")
    target = Status.FAILED if error is not None else Status.COMPLETED
    task, run = PostgresQueue.lock_claim(session, claim)
    if run.status == target and run.result == result and run.error == error and not lease_was_lost(run):
        return
    now = session.scalar(select(func.clock_timestamp()))
    PostgresQueue.require_active_lease(task, run, now)
    run.status = target
    run.finished_at = now
    run.result = result
    run.error = error
    session.add(transition(task, target, run_id=run.id, at=now))


def abandon_run(session: Session, task: Task, run: Run, now: datetime) -> None:
    run.status = Status.FAILED
    run.finished_at = now
    run.error = LEASE_EXPIRED_ERROR
    session.add(transition(task, Status.FAILED, run_id=run.id, at=now))
    if run.attempt < MAX_ATTEMPTS:
        session.add(transition(task, Status.QUEUED, at=now))
