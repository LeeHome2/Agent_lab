import logging
import os
import signal
import socket
from threading import Event
from time import monotonic, sleep

from app.worker_queue import Claim, LeaseExpired, QueueUnavailable, RunCancelled, WorkerQueue

logger = logging.getLogger(__name__)
CANCELLATION_POLL_SECONDS = 0.25


def wait_for_mock(queue: WorkerQueue, claim: Claim) -> None:
    deadline = monotonic() + claim.payload.get("delay_ms", 0) / 1000
    while (remaining := deadline - monotonic()) > 0:
        sleep(min(remaining, CANCELLATION_POLL_SECONDS))
        if remaining <= CANCELLATION_POLL_SECONDS:
            return
        try:
            if queue.is_cancelled(claim):
                raise RunCancelled("Worker execution was cancelled")
        except QueueUnavailable:
            logger.debug("Cancellation check unavailable for run %s", claim.run_id)


def process_next(queue: WorkerQueue, worker_id: str) -> bool:
    claim = queue.claim(worker_id)
    if claim is None:
        return False

    try:
        wait_for_mock(queue, claim)
        if claim.payload.get("fail", False):
            queue.finish(claim, error="Mock failure requested")
            logger.info("Failed task %s", claim.task_id)
        else:
            queue.finish(claim, result={"echo": claim.payload})
            logger.info("Completed task %s", claim.task_id)
    except RunCancelled:
        logger.info("Stopped cancelled run %s", claim.run_id)
    except LeaseExpired:
        logger.warning("Discarded expired result for run %s", claim.run_id)
    return True


def run_worker(queue: WorkerQueue, worker_id: str, stop: Event) -> None:
    while not stop.is_set():
        try:
            if not process_next(queue, worker_id):
                stop.wait(0.25)
        except QueueUnavailable as exc:
            logger.warning("%s", exc)
            stop.wait(1)


def configured_queue() -> WorkerQueue:
    backend = os.getenv("WORKER_QUEUE_BACKEND", "postgres")
    if backend == "http":
        from app.http_queue import HttpWorkerQueue

        return HttpWorkerQueue(os.environ["WORKER_API_URL"], os.environ["WORKER_API_TOKEN"])
    if backend == "postgres":
        from app.db import get_sessions
        from app.queue import PostgresQueue

        return PostgresQueue(get_sessions())
    raise ValueError("WORKER_QUEUE_BACKEND must be postgres or http")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    stop = Event()

    def request_stop(_signum, _frame):
        stop.set()

    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)
    worker_id = f"{socket.gethostname()}:{os.getpid()}"
    logger.info("Worker %s started", worker_id)
    run_worker(configured_queue(), worker_id, stop)


if __name__ == "__main__":
    main()
