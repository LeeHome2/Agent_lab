"""Best-effort process samples, independent of queue and lease writes."""

import logging
from contextlib import contextmanager
from pathlib import Path
from threading import Event, Thread
from time import monotonic, process_time
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from app.models import Run, WorkerSample
from app.queue import PostgresQueue

SAMPLE_SECONDS = 5
logger = logging.getLogger(__name__)


def resident_bytes() -> int | None:
    try:
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) * 1024
    except (OSError, ValueError):
        pass
    return None


@contextmanager
def sample_worker(queue, *, worker_id: str | None = None, run_id: UUID | None = None):
    if not isinstance(queue, PostgresQueue):
        yield
        return

    stop = Event()

    def collect():
        previous = None
        failed = False
        while not stop.is_set():
            now, cpu = monotonic(), process_time()
            percent = None if previous is None else round(100 * (cpu - previous[1]) / (now - previous[0]), 1)
            previous = now, cpu
            try:
                with queue.sessions.begin() as session:
                    identity = worker_id
                    if identity is None:
                        run = session.get(Run, run_id)
                        if run is None or run.finished_at is not None:
                            return
                        identity = run.worker_id
                    values = dict(
                        worker_id=identity, run_id=run_id, sampled_at=func.clock_timestamp(),
                        cpu_percent=percent, rss_bytes=resident_bytes(),
                    )
                    statement = insert(WorkerSample).values(**values)
                    session.execute(statement.on_conflict_do_update(
                        index_elements=[WorkerSample.worker_id],
                        set_={field: getattr(statement.excluded, field) for field in values if field != "worker_id"},
                    ))
                failed = False
            except SQLAlchemyError:
                if not failed:
                    logger.warning("Worker process metrics temporarily unavailable")
                failed = True
            stop.wait(SAMPLE_SECONDS)

    monitor = Thread(target=collect, name="worker-sample", daemon=True)
    monitor.start()
    try:
        yield
    finally:
        stop.set()
        monitor.join(timeout=.25)
