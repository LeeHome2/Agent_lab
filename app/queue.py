from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.models import Event, Run, Status, Task
from app.worker_queue import Claim, LeaseExpired, RunCancelled


LEASE_DURATION = timedelta(seconds=30)
MAX_ATTEMPTS = 3
LEASE_EXPIRED_ERROR = "Worker execution lease expired"


def transition(
    task: Task, status: Status, *, run_id: UUID | None = None, at: datetime | None = None
) -> Event:
    task.status = status
    task.updated_at = at if at is not None else datetime.now(timezone.utc)
    return Event(task_id=task.id, run_id=run_id, status=status)


class PostgresQueue:
    def __init__(self, sessions: sessionmaker):
        self.sessions = sessions

    def claim(self, worker_id: str) -> Claim | None:
        with self.sessions.begin() as session:
            self._recover_expired_run(session)
            task = session.scalar(
                select(Task)
                .where(Task.status == Status.QUEUED)
                .order_by(Task.created_at, Task.id)
                .with_for_update(skip_locked=True)
                .limit(1)
            )
            if task is None:
                return None

            last_attempt = session.scalar(
                select(func.max(Run.attempt)).where(Run.task_id == task.id)
            )
            run = Run(
                task_id=task.id,
                attempt=(last_attempt or 0) + 1,
                worker_id=worker_id,
                status=Status.RUNNING,
                started_at=session.scalar(select(func.clock_timestamp())),
            )
            session.add(run)
            session.flush()
            session.add(transition(task, Status.RUNNING, run_id=run.id, at=run.started_at))
            return Claim(task.id, run.id, task.payload)

    def _recover_expired_run(self, session: Session) -> None:
        now = session.scalar(select(func.clock_timestamp()))
        cutoff = now - LEASE_DURATION
        candidate = session.execute(
            select(Task, Run.id)
            .join(Run, Run.task_id == Task.id)
            .where(Task.status == Status.RUNNING, Run.status == Status.RUNNING, Run.started_at <= cutoff)
            .order_by(Run.started_at, Run.id)
            .with_for_update(of=Task, skip_locked=True)
            .limit(1)
        ).first()
        if candidate is None:
            return

        task, run_id = candidate
        run = session.get(Run, run_id)
        # Read the run again after acquiring the task lock to avoid a stale join result.
        if run.status != Status.RUNNING:
            return

        run.status = Status.FAILED
        run.finished_at = now
        run.error = LEASE_EXPIRED_ERROR
        session.add(transition(task, Status.FAILED, run_id=run.id, at=now))
        if run.attempt < MAX_ATTEMPTS:
            session.add(transition(task, Status.QUEUED, at=now))

    def is_cancelled(self, claim: Claim) -> bool:
        with self.sessions() as session:
            status = session.scalar(
                select(Run.status).where(Run.id == claim.run_id, Run.task_id == claim.task_id)
            )
        if status is None:
            raise ValueError("Claim does not match a task and run.")
        return status == Status.CANCELLED

    def finish(
        self, claim: Claim, *, result: dict | None = None, error: str | None = None
    ) -> None:
        if (result is None) == (error is None):
            raise ValueError("Provide exactly one of result or error.")
        target = Status.FAILED if error is not None else Status.COMPLETED

        with self.sessions.begin() as session:
            task = session.get(Task, claim.task_id, with_for_update=True)
            run = session.get(Run, claim.run_id)
            if task is None or run is None or run.task_id != task.id:
                raise ValueError("Claim does not match a task and run.")
            if run.status == target and run.result == result and run.error == error:
                return
            if run.status == Status.CANCELLED:
                raise RunCancelled("Worker execution was cancelled")
            if run.error == LEASE_EXPIRED_ERROR:
                raise LeaseExpired(LEASE_EXPIRED_ERROR)
            if task.status != Status.RUNNING or run.status != Status.RUNNING:
                raise ValueError("Task and run must both be running.")

            now = session.scalar(select(func.clock_timestamp()))
            if run.started_at + LEASE_DURATION <= now:
                raise LeaseExpired(LEASE_EXPIRED_ERROR)

            event = transition(task, target, run_id=run.id, at=now)
            run.status = target
            run.finished_at = now
            run.result = result
            run.error = error
            session.add(event)
