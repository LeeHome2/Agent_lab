import logging
import os
import signal
import socket
from pathlib import Path
from random import uniform
from threading import Event
from time import monotonic, sleep

from app.worker_queue import Claim, LeaseExpired, QueueUnavailable, RunCancelled, WorkerQueue

logger = logging.getLogger(__name__)
CANCELLATION_POLL_SECONDS = 0.25
HEARTBEAT_SECONDS = 10
HEARTBEAT_RETRY_SECONDS = 1


def wait_for_mock(queue: WorkerQueue, claim: Claim) -> None:
    started = monotonic()
    deadline = started + claim.payload.get("delay_ms", 0) / 1000
    heartbeat_at = started + HEARTBEAT_SECONDS if claim.lease_token else float("inf")
    while (now := monotonic()) < deadline:
        if heartbeat_at <= now:
            try:
                queue.renew(claim)
            except QueueUnavailable:
                logger.debug("Heartbeat unavailable for run %s", claim.run_id)
                heartbeat_at = monotonic() + HEARTBEAT_RETRY_SECONDS
            else:
                heartbeat_at = monotonic() + HEARTBEAT_SECONDS
        else:
            sleep(min(deadline - now, CANCELLATION_POLL_SECONDS, heartbeat_at - now))
            if monotonic() >= deadline:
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


def run_worker(queue: WorkerQueue, worker_id: str, stop: Event, *, distributed: bool = False) -> None:
    retry_delay = 1
    while not stop.is_set():
        try:
            worked = process_next(queue, worker_id)
            retry_delay = 1
            if not worked:
                stop.wait(uniform(2, 3) if distributed else 0.25)
        except QueueUnavailable as exc:
            logger.warning("%s", exc)
            stop.wait(retry_delay * uniform(0.8, 1.2) if distributed else 1)
            retry_delay = min(25, retry_delay * 2)


def configured_queue() -> WorkerQueue:
    backend = os.getenv("WORKER_QUEUE_BACKEND", "postgres")
    if backend == "http":
        from app.http_queue import HttpWorkerQueue

        return HttpWorkerQueue(os.environ["WORKER_API_URL"], os.environ["WORKER_API_TOKEN"])
    if backend == "distributed":
        from app.distributed_http import DistributedHttpQueue

        return DistributedHttpQueue(os.environ["WORKER_GATEWAY_URL"], Path(os.environ["WORKER_CREDENTIAL_FILE"]),
                                    Path(os.environ["WORKER_CA_FILE"]))
    if backend == "postgres":
        from app.db import get_sessions
        from app.queue import PostgresQueue

        return PostgresQueue(get_sessions())
    raise ValueError("WORKER_QUEUE_BACKEND must be postgres, http or distributed")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    stop = Event()

    def request_stop(_signum, _frame):
        stop.set()

    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)
    worker_id = f"{socket.gethostname()}:{os.getpid()}"
    logger.info("Worker %s started", worker_id)
    from app.worker_sampling import sample_worker

    queue = configured_queue()
    with sample_worker(queue, worker_id=worker_id):
        run_worker(queue, worker_id, stop, distributed=os.getenv("WORKER_QUEUE_BACKEND") == "distributed")


if __name__ == "__main__":
    main()
