import logging
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db import get_sessions
from app.distributed_queue import check_running, claim_mock, renew_mock, report_presence
from app.models import WorkerNode
from app.queue import finish_run
from app.worker_api import claim_errors
from app.worker_messages import ClaimResponse, DistributedClaimRequest, DistributedFinishRequest, DistributedRunRequest
from app.worker_messages import HeartbeatResponse
from app.worker_queue import Claim
from app.worker_registry import authenticate

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Agent Living Lab Worker Gateway", openapi_url=None, docs_url=None, redoc_url=None,
)
app.router.redirect_slashes = False
bearer = HTTPBearer(auto_error=False)


def get_db() -> Iterator[Session]:
    with get_sessions()() as session:
        yield session


Database = Annotated[Session, Depends(get_db)]


Credential = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]


def require_node(credentials: Credential, db: Database) -> WorkerNode:
    try:
        node = authenticate(db, credentials.credentials) if credentials is not None else None
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Worker registry unavailable") from exc
    if node is None:
        raise HTTPException(
            status_code=401, detail="Invalid worker credential",
            headers={"WWW-Authenticate": "Bearer", "Cache-Control": "no-store"},
        )
    return node


@app.get("/health")
def health(db: Database) -> dict[str, str]:
    try:
        db.execute(select(1))
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Worker registry unavailable") from exc
    return {"status": "ok"}


@app.get("/worker/v2/nodes/{node_id}/identity")
def identity(node_id: UUID, response: Response, caller: Annotated[WorkerNode, Depends(require_node)]):
    if node_id != caller.id:
        raise HTTPException(status_code=403, detail="Worker node scope mismatch")
    response.headers["Cache-Control"] = "no-store"
    return {"node_id": caller.id, "label": caller.label}


@contextmanager
def worker_transaction(db: Session, credentials: HTTPAuthorizationCredentials | None) -> Iterator[WorkerNode]:
    try:
        with db.begin():
            candidate = require_node(credentials, db)
            db.get(WorkerNode, candidate.id, with_for_update=True, populate_existing=True)
            # Check again after serializing with rotation, disable and revoke.
            node = require_node(credentials, db)
            with claim_errors():
                yield node
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Worker registry unavailable") from exc
    except HTTPException as exc:
        if exc.status_code == 409:
            logger.info("distributed_claim_conflict reason=%s", exc.detail)
        raise


@app.post("/worker/v2/presence", status_code=204)
def presence(db: Database, credentials: Credential):
    with worker_transaction(db, credentials) as node:
        report_presence(db, node)
    return Response(status_code=204)


@app.post("/worker/v2/claim", response_model=ClaimResponse, response_model_exclude_none=True)
def claim(body: DistributedClaimRequest, response: Response, db: Database, credentials: Credential):
    with worker_transaction(db, credentials) as node:
        assigned = claim_mock(db, node, body.instance_id, body.request_id)
    if assigned is None:
        return Response(status_code=204, headers={"Cache-Control": "no-store"})
    response.headers["Cache-Control"] = "no-store"
    return assigned


def owned_claim(run_id: UUID, node: WorkerNode, body: DistributedRunRequest) -> Claim:
    return Claim(body.task_id, run_id, {}, body.lease_token, node.id, body.instance_id)


@app.post("/worker/v2/runs/{run_id}/status")
def run_status(run_id: UUID, body: DistributedRunRequest, db: Database, credentials: Credential):
    with worker_transaction(db, credentials) as node:
        return {"cancelled": check_running(db, owned_claim(run_id, node, body))}


@app.post("/worker/v2/runs/{run_id}/heartbeat", response_model=HeartbeatResponse)
def heartbeat(run_id: UUID, body: DistributedRunRequest, db: Database, credentials: Credential):
    with worker_transaction(db, credentials) as node:
        return HeartbeatResponse(lease_expires_at=renew_mock(db, node, owned_claim(run_id, node, body)))


@app.post("/worker/v2/runs/{run_id}/finish", status_code=204)
def finish(run_id: UUID, body: DistributedFinishRequest, db: Database, credentials: Credential):
    with worker_transaction(db, credentials) as node:
        finish_run(db, owned_claim(run_id, node, body), result=body.result, error=body.error)
    return Response(status_code=204)
