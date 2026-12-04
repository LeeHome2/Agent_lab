from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.distributed_queue import database_time
from app.models import Run, SceneEventClock, Status, Task, WorkerCredential, WorkerNode
from app.queue import abandon_run


def prepare_restored_database(session: Session) -> dict[str, int]:
    """Fence restored execution while every API and Worker remains quiescent."""
    nodes = session.scalars(select(WorkerNode).order_by(WorkerNode.id).with_for_update()).all()
    tasks = session.scalars(
        select(Task).where(Task.status == Status.RUNNING).order_by(Task.id).with_for_update()
    ).all()
    now = database_time(session)
    for node in nodes:
        node.last_seen_at = None
    revoked = session.execute(
        update(WorkerCredential).where(WorkerCredential.revoked_at.is_(None)).values(revoked_at=now)
    ).rowcount
    for task in tasks:
        run = session.scalars(
            select(Run).where(Run.task_id == task.id, Run.status == Status.RUNNING)
        ).one()
        run.lease_expires_at = now
        abandon_run(session, task, run, now)
    clock = session.get(SceneEventClock, True, with_for_update=True)
    clock.cursor_epoch = uuid4()
    return {"revoked_credentials": revoked, "abandoned_runs": len(tasks)}
