import os
from collections.abc import Iterator
from contextlib import contextmanager
from secrets import compare_digest
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.db import get_sessions
from app.queue import PostgresQueue
from app.worker_messages import ClaimRequest, ClaimResponse, FinishRequest, HeartbeatRequest, HeartbeatResponse
from app.worker_queue import Claim, LeaseExpired, QueueUnavailable, RunCancelled, WorkerQueue

bearer = HTTPBearer(auto_error=False)


def require_worker_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> None:
    token = os.getenv("WORKER_API_TOKEN")
    if not token:
        raise HTTPException(status_code=404, detail="Worker API disabled")
    if credentials is None or not compare_digest(credentials.credentials.encode(), token.encode()):
        raise HTTPException(status_code=401, detail="Invalid worker token", headers={"WWW-Authenticate": "Bearer"})


def get_worker_queue() -> WorkerQueue:
    return PostgresQueue(get_sessions())


router = APIRouter(prefix="/worker", tags=["Worker"], dependencies=[Depends(require_worker_token)])
Queue = Annotated[WorkerQueue, Depends(get_worker_queue)]


@router.post(
    "/claim", response_model=ClaimResponse, response_model_exclude_none=True,
    responses={204: {"description": "Queue empty"}},
)
def claim_task(body: ClaimRequest, queue: Queue):
    claim = queue.claim(body.worker_id, renewable=body.renewable_lease)
    if claim is None:
        return Response(status_code=204)
    return claim


@router.get("/runs/{run_id}/cancellation")
def check_cancellation(run_id: UUID, task_id: UUID, queue: Queue) -> dict[str, bool]:
    claim = Claim(task_id=task_id, run_id=run_id, payload={})
    try:
        return {"cancelled": queue.is_cancelled(claim)}
    except ValueError as exc:
        raise HTTPException(status_code=409, detail="invalid_claim") from exc


@contextmanager
def claim_errors() -> Iterator[None]:
    try:
        yield
    except RunCancelled as exc:
        raise HTTPException(status_code=409, detail="run_cancelled") from exc
    except LeaseExpired as exc:
        raise HTTPException(status_code=409, detail="lease_expired") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail="invalid_claim") from exc
    except QueueUnavailable as exc:
        raise HTTPException(status_code=503, detail="queue_unavailable") from exc


@router.post("/runs/{run_id}/heartbeat", response_model=HeartbeatResponse)
def renew_run(run_id: UUID, body: HeartbeatRequest, queue: Queue):
    claim = Claim(body.task_id, run_id, {}, body.lease_token)
    with claim_errors():
        return HeartbeatResponse(lease_expires_at=queue.renew(claim))


@router.post("/runs/{run_id}/finish", status_code=204)
def finish_run(run_id: UUID, body: FinishRequest, queue: Queue):
    claim = Claim(body.task_id, run_id, {}, body.lease_token)
    with claim_errors():
        queue.finish(claim, result=body.result, error=body.error)
    return Response(status_code=204)
