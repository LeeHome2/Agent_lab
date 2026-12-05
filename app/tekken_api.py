"""Project-scoped loopback endpoints for the Windows replay Worker."""

import os
from secrets import compare_digest
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select

from app.models import Run, Status, Task
from app.queue import PostgresQueue
from app.tekken_contract import TEKKEN_REPLAY
from app.worker_api import bearer, claim_errors, get_worker_queue
from app.worker_messages import ClaimRequest, ClaimResponse, FinishRequest, HeartbeatRequest, HeartbeatResponse
from app.worker_queue import Claim

router = APIRouter(prefix="/worker/tekken", tags=["Tekken Worker"])
Queue = Annotated[PostgresQueue, Depends(get_worker_queue)]


def tekken_project(
    request: Request, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
) -> UUID:
    return require_scoped_project("TEKKEN", request, credentials)


def require_scoped_project(prefix: str, request: Request, credentials: HTTPAuthorizationCredentials | None) -> UUID:
    secret = os.getenv(f"{prefix}_WORKER_TOKEN")
    project = os.getenv(f"{prefix}_WORKER_PROJECT")
    if not secret or not project or request.url.hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise HTTPException(status_code=404, detail="Worker API unavailable")
    if credentials is None or not compare_digest(credentials.credentials.encode(), secret.encode()):
        raise HTTPException(status_code=401, detail="Invalid scoped Worker token")
    try:
        return UUID(project)
    except ValueError as exc:
        raise HTTPException(status_code=503, detail="Invalid Worker project configuration") from exc


ProjectScope = Annotated[UUID, Depends(tekken_project)]


def get_run(queue: PostgresQueue, project: UUID, task_id: UUID, run_id: UUID,
            capability: str = TEKKEN_REPLAY) -> str:
    with queue.sessions() as session:
        status = session.scalar(
            select(Run.status).join(Task, Task.id == Run.task_id).where(
                Run.id == run_id, Run.task_id == task_id, Task.project_id == project,
                Task.required_capability == capability,
            )
        )
    if status is None:
        raise HTTPException(status_code=409, detail="invalid_claim")
    return status


@router.post("/claim", response_model=ClaimResponse)
def claim_replay(body: ClaimRequest, queue: Queue, project: ProjectScope):
    with claim_errors():
        claim = queue.claim_tekken(project, "tekken:" + body.worker_id[:150])
    return claim if claim else Response(status_code=204)


@router.get("/runs/{run_id}/cancellation")
def replay_cancellation(run_id: UUID, task_id: UUID, queue: Queue, project: ProjectScope):
    return {"cancelled": get_run(queue, project, task_id, run_id) == Status.CANCELLED}


@router.post("/runs/{run_id}/heartbeat", response_model=HeartbeatResponse)
def renew_replay(run_id: UUID, body: HeartbeatRequest, queue: Queue, project: ProjectScope):
    get_run(queue, project, body.task_id, run_id)
    with claim_errors():
        return HeartbeatResponse(lease_expires_at=queue.renew(Claim(body.task_id, run_id, {}, body.lease_token)))


@router.post("/runs/{run_id}/finish", status_code=204)
def finish_replay(run_id: UUID, body: FinishRequest, queue: Queue, project: ProjectScope):
    get_run(queue, project, body.task_id, run_id)
    with claim_errors():
        queue.finish(Claim(body.task_id, run_id, {}, body.lease_token), result=body.result, error=body.error)
    return Response(status_code=204)
