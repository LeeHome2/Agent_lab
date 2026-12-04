from dataclasses import replace
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from app import queue as queue_module
from app import worker
from app.models import Run
from app.queue import LEASE_EXPIRED_ERROR, PostgresQueue
from app.worker_queue import LeaseExpired, QueueUnavailable


def enqueue(client, *, delay_ms=0):
    project = client.post("/projects", json={"name": "Lease studio"}).json()
    response = client.post(
        f"/projects/{project['id']}/tasks",
        json={"title": "Lease test task", "payload": {"delay_ms": delay_ms}},
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_heartbeat_prevents_recovery_and_expired_owner_cannot_resurrect(client, database):
    sessions, _, _ = database
    task_id = enqueue(client)
    queue = PostgresQueue(sessions)
    first = queue.claim("worker")
    assert first.lease_token is not None
    wrong_owner = replace(first, lease_token=uuid4())
    with pytest.raises(ValueError):
        queue.renew(wrong_owner)
    with pytest.raises(ValueError):
        queue.finish(replace(first, lease_token=None), result={})

    renewed_until = queue.renew(first)
    assert queue.renew(first) >= renewed_until
    with sessions.begin() as session:
        run = session.get(Run, first.run_id)
        run.started_at -= timedelta(minutes=1)
    assert queue.claim("other-worker") is None

    with sessions.begin() as session:
        session.get(Run, first.run_id).lease_expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    with pytest.raises(LeaseExpired):
        queue.renew(first)
    with pytest.raises(LeaseExpired):
        queue.finish(first, result={})

    second = queue.claim("other-worker")
    assert second.task_id == first.task_id
    assert second.run_id != first.run_id and second.lease_token != first.lease_token
    with pytest.raises(LeaseExpired):
        queue.finish(first, error=LEASE_EXPIRED_ERROR)
    with pytest.raises(ValueError):
        queue.finish(replace(second, lease_token=first.lease_token), result={})
    queue.finish(second, result={})
    queue.finish(second, result={})
    events = client.get(f"/tasks/{task_id}/events").json()
    assert [event["status"] for event in events] == [
        "queued", "running", "failed", "queued", "running", "completed",
    ]
    assert "lease_token" not in client.get(f"/tasks/{task_id}/runs").text


def test_http_heartbeat_is_authenticated_and_stops_after_cancellation(client, monkeypatch):
    token = uuid4().hex
    monkeypatch.setenv("WORKER_API_TOKEN", token)
    headers = {"Authorization": f"Bearer {token}"}
    task_id = enqueue(client)
    claim = client.post("/worker/claim", json={"worker_id": "http", "renewable_lease": True}, headers=headers).json()
    path = f"/worker/runs/{claim['run_id']}"
    owner = {"task_id": task_id, "lease_token": claim["lease_token"]}
    assert client.post(path + "/heartbeat", json=owner).status_code == 401
    invalid = client.post(path + "/heartbeat", json={**owner, "lease_token": str(uuid4())}, headers=headers)
    assert invalid.json() == {"detail": "invalid_claim"}
    heartbeat = client.post(path + "/heartbeat", json=owner, headers=headers)
    assert heartbeat.status_code == 200 and heartbeat.json()["lease_expires_at"]
    assert client.post(f"/tasks/{task_id}/cancel").status_code == 200
    assert client.post(path + "/heartbeat", json=owner, headers=headers).json() == {"detail": "run_cancelled"}
    assert client.post(path + "/finish", json={**owner, "result": {}}, headers=headers).json() == {
        "detail": "run_cancelled",
    }


def test_mock_worker_retries_a_missed_heartbeat_and_finishes_after_initial_lease(client, database, monkeypatch):
    class FlakyQueue(PostgresQueue):
        attempts = 0

        def renew(self, claim):
            self.attempts += 1
            if self.attempts == 1:
                raise QueueUnavailable("temporary heartbeat outage")
            return super().renew(claim)

    monkeypatch.setattr(queue_module, "LEASE_DURATION", timedelta(seconds=1))
    monkeypatch.setattr(worker, "HEARTBEAT_SECONDS", 0.15)
    monkeypatch.setattr(worker, "HEARTBEAT_RETRY_SECONDS", 0.05)
    task_id = enqueue(client, delay_ms=1300)
    queue = FlakyQueue(database[0])
    assert worker.process_next(queue, "heartbeat-mock")
    assert queue.attempts >= 3
    run, = client.get(f"/tasks/{task_id}/runs").json()
    assert run["status"] == "completed"
    assert datetime.fromisoformat(run["finished_at"]) - datetime.fromisoformat(run["started_at"]) >= timedelta(seconds=1)
