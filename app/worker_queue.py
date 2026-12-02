from dataclasses import dataclass
from typing import Protocol
from uuid import UUID


class LeaseExpired(Exception):
    """The worker no longer owns this run."""


class RunCancelled(Exception):
    """The active run was cancelled before it finished."""


class QueueUnavailable(Exception):
    """The worker can try contacting the queue again."""


@dataclass(frozen=True)
class Claim:
    task_id: UUID
    run_id: UUID
    payload: dict


class WorkerQueue(Protocol):
    def claim(self, worker_id: str) -> Claim | None: ...

    def is_cancelled(self, claim: Claim) -> bool: ...

    def finish(
        self, claim: Claim, *, result: dict | None = None, error: str | None = None
    ) -> None: ...
