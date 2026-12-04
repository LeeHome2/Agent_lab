from datetime import timedelta
from hashlib import sha256
from re import compile
from secrets import compare_digest, token_urlsafe
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import WorkerCredential, WorkerNode

TOKEN = compile(r"([0-9a-f]{32})\.([A-Za-z0-9_-]{43})")
MAX_CREDENTIAL_AGE = timedelta(days=90)
MAX_ROTATION_OVERLAP = timedelta(hours=24)


def enroll(session: Session, label: str) -> WorkerNode:
    label = label.strip()
    if not 1 <= len(label) <= 80:
        raise ValueError("Node label must contain 1 to 80 characters.")
    node = WorkerNode(label=label)
    session.add(node)
    session.flush()
    return node


def _lock_node(session: Session, node_id: UUID) -> WorkerNode:
    node = session.get(WorkerNode, node_id, with_for_update=True)
    if node is None:
        raise ValueError("Unknown worker node.")
    return node


def issue(
    session: Session, node_id: UUID, age: timedelta, *,
    replaces: UUID | None = None, overlap: timedelta = timedelta(),
) -> tuple[UUID, str]:
    if not timedelta() < age <= MAX_CREDENTIAL_AGE:
        raise ValueError("Credential lifetime must be positive and at most 90 days.")
    if not timedelta() <= overlap <= min(MAX_ROTATION_OVERLAP, age) or (overlap and replaces is None):
        raise ValueError("Overlap must be between zero and 24 hours and within the new credential lifetime.")
    node = _lock_node(session, node_id)
    if node.disabled_at is not None:
        raise ValueError("Worker node is disabled.")
    now = session.scalar(select(func.clock_timestamp()))
    if replaces is None:
        active = session.scalar(select(WorkerCredential.id).where(
            WorkerCredential.node_id == node.id,
            WorkerCredential.expires_at > now,
            WorkerCredential.revoked_at.is_(None),
        ).limit(1))
        if active is not None:
            raise ValueError("An active credential exists. Use rotate.")
    else:
        previous = session.get(WorkerCredential, replaces)
        if (previous is None or previous.node_id != node.id or previous.revoked_at is not None
                or previous.rotated_at is not None):
            raise ValueError("Credential is not eligible for rotation on this node.")
        previous.rotated_at = now
        # Keep at most the selected predecessor during the overlap.
        active = session.scalars(select(WorkerCredential).where(
            WorkerCredential.node_id == node.id,
            WorkerCredential.expires_at > now,
            WorkerCredential.revoked_at.is_(None),
        ))
        for credential in active:
            if credential.id == replaces and overlap:
                credential.expires_at = min(credential.expires_at, now + overlap)
            else:
                credential.revoked_at = now
    credential_id, secret = uuid4(), token_urlsafe(32)
    session.add(WorkerCredential(
        id=credential_id, node_id=node.id, secret_digest=sha256(secret.encode("ascii")).digest(),
        expires_at=now + age,
    ))
    return credential_id, f"{credential_id.hex}.{secret}"


def revoke(session: Session, credential_id: UUID) -> None:
    credential = session.get(WorkerCredential, credential_id)
    if credential is None:
        raise ValueError("Unknown worker credential.")
    _lock_node(session, credential.node_id)
    session.refresh(credential)
    if credential.revoked_at is None:
        credential.revoked_at = session.scalar(select(func.clock_timestamp()))


def disable(session: Session, node_id: UUID) -> None:
    node = _lock_node(session, node_id)
    if node.disabled_at is None:
        node.disabled_at = session.scalar(select(func.clock_timestamp()))


def authenticate(session: Session, token: str) -> WorkerNode | None:
    match = TOKEN.fullmatch(token)
    if match is None:
        return None
    credential_id, secret = match.groups()
    candidate = session.execute(
        select(WorkerCredential.secret_digest, WorkerNode)
        .join(WorkerNode, WorkerNode.id == WorkerCredential.node_id)
        .where(
            WorkerCredential.id == UUID(hex=credential_id),
            WorkerCredential.revoked_at.is_(None),
            WorkerCredential.expires_at > func.statement_timestamp(),
            WorkerNode.disabled_at.is_(None),
        )
    ).one_or_none()
    if candidate is None or not compare_digest(candidate.secret_digest, sha256(secret.encode("ascii")).digest()):
        return None
    return candidate.WorkerNode
