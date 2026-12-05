"""Independent queue lease supervision for the synthetic subprocess path."""

from contextlib import contextmanager
from threading import Event, Lock, Thread
from time import monotonic
from typing import Iterator

from app.worker_queue import Claim, LeaseExpired, QueueUnavailable, RunCancelled, WorkerQueue


class ProbeLease:
    def __init__(
        self, queue: WorkerQueue, claim: Claim, *,
        duration: float = 30, heartbeat: float = 10, retry: float = 1, poll: float = 0.25,
    ):
        if claim.lease_token is None:
            raise ValueError("A renewable claim is required.")
        if not 0 < heartbeat < duration or not 0 < retry < duration or not 0 < poll < duration:
            raise ValueError("Control intervals must fit within a lease.")
        self.queue = queue
        self.claim = claim
        self.duration = duration
        self.heartbeat = heartbeat
        self.retry = retry
        self.poll = poll
        self.ready = Event()
        self.stop = Event()
        self.lock = Lock()
        self.deadline: float | None = None
        self.lost = False

    def active(self) -> bool:
        with self.lock:
            if self.stop.is_set() or (self.deadline is not None and monotonic() >= self.deadline):
                self.lost = True
            return self.deadline is not None and not self.lost

    def _lose(self) -> None:
        with self.lock:
            self.lost = True
        self.ready.set()

    def _monitor(self) -> None:
        heartbeat_at = 0.0
        try:
            while not self.stop.is_set():
                now = monotonic()
                if self.deadline is not None and not self.active():
                    return
                if now >= heartbeat_at:
                    try:
                        self.queue.renew(self.claim)
                    except QueueUnavailable:
                        heartbeat_at = monotonic() + self.retry
                    else:
                        # The database renews after the request starts. Use the earlier
                        # local timestamp so clock skew cannot extend ownership.
                        with self.lock:
                            if (
                                self.lost or self.stop.is_set()
                                or (self.deadline is not None and monotonic() >= self.deadline)
                                or monotonic() >= now + self.duration
                            ):
                                return
                            self.deadline = now + self.duration
                        self.ready.set()
                        heartbeat_at = now + self.heartbeat
                else:
                    try:
                        if self.queue.is_cancelled(self.claim):
                            return
                    except QueueUnavailable:
                        pass
                self.stop.wait(min(self.poll, max(0, heartbeat_at - monotonic())))
        except (LeaseExpired, RunCancelled, ValueError):
            return
        finally:
            self._lose()

    @contextmanager
    def supervised(self, *, startup_timeout: float = 5) -> Iterator[bool]:
        from app.worker_sampling import sample_worker

        control = Thread(target=self._monitor, name="probe-lease", daemon=True)
        control.start()
        try:
            self.ready.wait(startup_timeout)
            with sample_worker(self.queue, run_id=self.claim.run_id):
                yield self.active()
        finally:
            self.stop.set()
            self._lose()
            control.join(timeout=self.poll)
