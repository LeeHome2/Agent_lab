from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.models import WorkerCredential
from app.worker_gateway import app, get_db
from app.worker_registry import disable, enroll, issue, revoke


def test_gateway_authentication_and_route_isolation(client, database):
    sessions, _, _ = database
    with sessions.begin() as session:
        first, second = (enroll(session, label) for label in ("mock-a", "mock-b"))
        cred, first_token = issue(session, first.id, timedelta(hours=1))
        second_cred, second_token = issue(session, second.id, timedelta(hours=1))
        session.flush()
        assert len(session.get(WorkerCredential, cred).secret_digest) == 32

    def test_db():
        with sessions() as session:
            yield session

    def headers(token):
        return {"Authorization": f"Bearer {token}"}

    first_path = f"/worker/v2/nodes/{first.id}/identity"
    second_path = f"/worker/v2/nodes/{second.id}/identity"
    app.dependency_overrides[get_db] = test_db
    try:
        with TestClient(app) as gateway:
            assert gateway.get("/health").json() == {"status": "ok"}
            assert gateway.get(first_path).status_code == 401
            assert gateway.get(first_path, headers=headers(cred.hex + "." + "a" * 43)).status_code == 401
            assert gateway.get(first_path, headers=headers(second_token)).status_code == 403
            accepted = gateway.get(first_path, headers=headers(first_token))
            assert accepted.json() == {"node_id": str(first.id), "label": "mock-a"}
            assert accepted.headers["cache-control"] == "no-store"
            assert gateway.get(second_path, headers=headers(second_token)).json()["node_id"] == str(second.id)
            for path in ("/projects", "/console/", "/scene/snapshot", "/docs", "/openapi.json"):
                assert gateway.get(path, headers=headers(first_token)).status_code == 404
            assert gateway.post("/worker/claim", headers=headers(first_token)).status_code == 404
            assert client.get(first_path, headers=headers(first_token)).status_code == 404

            with sessions.begin() as session:
                _, rotated = issue(session, first.id, timedelta(hours=2), replaces=cred,
                                   overlap=timedelta(minutes=20))
                expiry = session.get(WorkerCredential, cred).expires_at
                assert timedelta() < expiry - session.scalar(select(func.clock_timestamp())) <= timedelta(minutes=20)
            with pytest.raises(ValueError, match="not eligible"):
                with sessions.begin() as session:
                    issue(session, first.id, timedelta(hours=1), replaces=cred)
            assert gateway.get(first_path, headers=headers(first_token)).status_code == 200
            assert gateway.get(first_path, headers=headers(rotated)).status_code == 200
            with sessions.begin() as session:
                session.get(WorkerCredential, cred).expires_at = session.scalar(select(func.clock_timestamp()))
                revoke(session, second_cred)
            assert gateway.get(first_path, headers=headers(first_token)).status_code == 401
            assert gateway.get(second_path, headers=headers(second_token)).status_code == 401
            assert gateway.get(first_path, headers=headers(rotated)).status_code == 200

            with sessions.begin() as session:
                disable(session, first.id)
            assert gateway.get(first_path, headers=headers(rotated)).status_code == 401
            assert gateway.get(f"/worker/v2/nodes/{uuid4()}/identity", headers=headers(rotated)).status_code == 401
    finally:
        app.dependency_overrides.pop(get_db, None)
