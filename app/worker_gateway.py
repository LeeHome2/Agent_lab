from collections.abc import Iterator
from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db import get_sessions
from app.models import WorkerNode
from app.worker_registry import authenticate

app = FastAPI(
    title="Agent Living Lab Worker Gateway", openapi_url=None, docs_url=None, redoc_url=None,
)
app.router.redirect_slashes = False
bearer = HTTPBearer(auto_error=False)


def get_db() -> Iterator[Session]:
    with get_sessions()() as session:
        yield session


Database = Annotated[Session, Depends(get_db)]


def require_node(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)], db: Database,
) -> WorkerNode:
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
