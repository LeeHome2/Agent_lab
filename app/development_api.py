"""Claim development plans and record owner reviews on the loopback Lab."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from app.development_contract import DEVELOPMENT, DevelopmentResult, DevelopmentReviewIn
from app.models import DevelopmentReview, Run, Status, Task, WorkerSample
from app.tekken_api import Queue, get_run, require_scoped_project
from app.worker_api import bearer, claim_errors
from app.worker_messages import ClaimRequest, ClaimResponse, FinishRequest, HeartbeatRequest, HeartbeatResponse
from app.worker_queue import Claim

router = APIRouter(tags=["Development"])


def development_project(
    request: Request, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> UUID:
    return require_scoped_project("DEVELOPMENT", request, credentials)


Scope = Annotated[UUID, Depends(development_project)]


@router.post("/worker/development/claim", response_model=ClaimResponse)
def claim_plan(body: ClaimRequest, queue: Queue, project: Scope):
    identity = "dev:" + body.worker_id[:150]
    with claim_errors():
        with queue.sessions.begin() as db:
            sample = insert(WorkerSample).values(worker_id=identity, sampled_at=func.clock_timestamp())
            db.execute(sample.on_conflict_do_update(
                index_elements=[WorkerSample.worker_id], set_={"sampled_at": sample.excluded.sampled_at},
            ))
        claim = queue.claim_local_project(project, identity, DEVELOPMENT)
    return claim if claim else Response(status_code=204)


@router.get("/worker/development/runs/{run_id}/cancellation")
def development_cancellation(run_id: UUID, task_id: UUID, queue: Queue, project: Scope):
    return {"cancelled": get_run(queue, project, task_id, run_id, DEVELOPMENT) == Status.CANCELLED}


@router.post("/worker/development/runs/{run_id}/heartbeat", response_model=HeartbeatResponse)
def renew_development(run_id: UUID, body: HeartbeatRequest, queue: Queue, project: Scope):
    get_run(queue, project, body.task_id, run_id, DEVELOPMENT)
    with claim_errors():
        return HeartbeatResponse(lease_expires_at=queue.renew(Claim(body.task_id, run_id, {}, body.lease_token)))


@router.post("/worker/development/runs/{run_id}/finish", status_code=204)
def finish_development(run_id: UUID, body: FinishRequest, queue: Queue, project: Scope):
    get_run(queue, project, body.task_id, run_id, DEVELOPMENT)
    try:
        result = DevelopmentResult.model_validate(body.result).receipt() if body.result is not None else None
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail="Invalid development result") from exc
    with claim_errors():
        queue.finish(Claim(body.task_id, run_id, {}, body.lease_token), result=result, error=body.error)
    return Response(status_code=204)


@router.post("/development/runs/{run_id}/review", status_code=201)
def review_development(run_id: UUID, body: DevelopmentReviewIn, request: Request, queue: Queue):
    if request.url.hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise HTTPException(status_code=403, detail="Review requires a loopback host")
    with queue.sessions.begin() as db:
        run = db.scalar(select(Run).join(Task).where(
            Run.id == run_id, Task.required_capability == DEVELOPMENT,
        ).with_for_update(of=Run))
        if run is None or run.status != Status.COMPLETED or not run.result:
            raise HTTPException(status_code=404, detail="Development candidate not found")
        if db.get(DevelopmentReview, run.id) is not None:
            raise HTTPException(status_code=409, detail="This run already has a review")
        if body.decision == "approved" and (not run.result.get("checks_passed") or not run.result.get("patch")):
            raise HTTPException(status_code=409, detail="Approval requires a patch and passing checks")
        review = DevelopmentReview(run_id=run.id, decision=body.decision, note=body.note)
        db.add(review)
        db.flush()
        return {"decision": review.decision, "note": review.note, "reviewed_at": review.reviewed_at}
