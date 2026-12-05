import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import StringIO
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import subscription_probe_supervisor
from app.models import Run, WorkerProject
from app.provider_probe_worker import run_once
from app.queue import PostgresQueue
from app.subscription_probe_supervisor import parse_claude_receipt, parse_receipt
from app.recover_workers import prepare_restored_database
from app.worker_gateway import app, get_db
from app.worker_registry import enroll, issue, revoke

BASE = "/worker/v2"
LOCAL = {"host": "127.0.0.1:8000"}


@pytest.fixture
def gateway(database):
    def test_db():
        with database[0]() as session:
            yield session

    app.dependency_overrides[get_db] = test_db
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_db, None)


def project(client, name):
    return client.post("/projects", json={"name": name}).json()["id"]


def enqueue(client, project_id, capability="mock"):
    result = client.post(
        f"/projects/{project_id}/tasks", json={"title": "pilot", "required_capability": capability, "payload": {}},
    )
    assert result.status_code == 201
    return result.json()["id"]


def node(sessions, project_id):
    with sessions.begin() as session:
        worker = enroll(session, "mock worker")
        credential_id, token = issue(session, worker.id, timedelta(hours=1))
        session.add(WorkerProject(node_id=worker.id, project_id=UUID(project_id)))
    return credential_id, {"Authorization": f"Bearer {token}"}


def claim_request():
    return {"instance_id": str(uuid4()), "request_id": str(uuid4())}


def run_request(claim, request):
    return {key: claim[key] for key in ("task_id", "lease_token")} | {"instance_id": request["instance_id"]}


def test_two_nodes_claim_idempotently_and_respect_project_and_ownership(client, gateway, database):
    sessions = database[0]
    isolated = project(client, "Another project")
    pilot = project(client, "Allowed project")
    _, other_node = node(sessions, isolated)
    _, first_node = node(sessions, pilot)
    _, second_node = node(sessions, pilot)
    pending = [enqueue(client, pilot), enqueue(client, pilot)]
    local = enqueue(client, pilot, None)
    assert str(PostgresQueue(sessions).claim("legacy").task_id) == local
    assert client.get(f"/tasks/{pending[0]}/routing").json()["waiting_reason"] == "eligible_workers_offline"
    assert gateway.post(BASE + "/claim", json=claim_request(), headers=other_node).status_code == 204
    assert gateway.post(BASE + "/presence", headers=first_node).status_code == 204
    assert client.get(f"/tasks/{pending[0]}/routing").json()["waiting_reason"] == "awaiting_claim"

    requests = [claim_request(), claim_request()]
    identities = [first_node, second_node]

    def claim(index):
        return gateway.post(BASE + "/claim", json=requests[index], headers=identities[index]).json()

    with ThreadPoolExecutor(max_workers=2) as executor:
        claims = list(executor.map(claim, (0, 1)))
    assert {item["task_id"] for item in claims} == set(pending)
    assert claim(0) == claims[0]
    assert gateway.post(BASE + "/claim", json=claim_request(), headers=first_node).status_code == 204

    first = claims[0]
    run_path = BASE + f"/runs/{first['run_id']}"
    body = run_request(first, requests[0])
    assert gateway.post(run_path + "/heartbeat", json=body, headers=second_node).status_code == 409
    assert gateway.post(run_path + "/heartbeat", json=body | {"instance_id": str(uuid4())},
                        headers=first_node).status_code == 409
    assert gateway.post(run_path + "/heartbeat", json=body, headers=first_node).status_code == 200
    for _ in range(2):
        assert gateway.post(run_path + "/finish", json=body | {"result": {}}, headers=first_node).status_code == 204
    assert [e["status"] for e in client.get(f"/tasks/{first['task_id']}/events").json()] == [
        "queued", "running", "completed",
    ]
    assert client.get("/workers/overview").json()["nodes"]


@pytest.mark.parametrize("provider", [None, "claude"], ids=["default-codex", "explicit-claude"])
def test_local_provider_probe_has_a_project_scoped_queue_and_only_records_synthetic_evidence(
    client, gateway, database, provider,
):
    sessions = database[0]
    pilot = project(client, "Local provider probe")
    other = project(client, "Another provider project")
    _, mock_node = node(sessions, pilot)
    response = client.post(f"/projects/{pilot}/tasks", json={
        "title": "Local canary",
        "required_capability": "provider_probe",
        "payload": {"fail": True, "provider": "claude", "binary": "ignored-test-value"},
    })
    assert response.status_code == 201
    task_id = response.json()["id"]
    assert response.json()["status"] == "queued"
    assert client.get(f"/tasks/{task_id}/routing").json() == {
        "required_capability": "provider_probe", "waiting_reason": "awaiting_local_probe",
    }

    queue = PostgresQueue(sessions)
    assert queue.claim("legacy") is None
    assert gateway.post(BASE + "/claim", json=claim_request(), headers=mock_node).status_code == 204
    assert run_once(queue, UUID(other)) is None

    evidence = run_once(queue, UUID(pilot), provider) if provider else run_once(queue, UUID(pilot))
    assert evidence is not None and evidence.failure is None
    assert run_once(queue, UUID(pilot)) is None
    assert client.get(f"/tasks/{task_id}").json()["status"] == "completed"
    run, = client.get(f"/tasks/{task_id}/runs").json()
    assert run["status"] == "completed" and run["worker_id"] == "local-provider-probe"
    assert run["result"] == {
        "provider": provider or "codex", "failure": None, "synthetic": True, "startup_warning_count": 0,
    }
    events = client.get(f"/tasks/{task_id}/events").json()
    assert [(event["status"], event["run_id"]) for event in events] == [
        ("queued", None), ("running", run["id"]), ("completed", run["id"]),
    ]


def test_subscription_claim_is_exact_and_cannot_be_replayed_after_failure(client, database):
    pilot = project(client, "Approved subscription canary")
    other = project(client, "Other project")
    queued_first = enqueue(client, pilot, "provider_probe")
    approved = enqueue(client, pilot, "provider_probe")
    queue = PostgresQueue(database[0])
    assert queue.claim_subscription_probe(UUID(other), UUID(approved)) is None
    claim = queue.claim_subscription_probe(UUID(pilot), UUID(approved))
    assert str(claim.task_id) == approved
    queue.finish(claim, error="Subscription canary: timeout")

    run, = client.get(f"/tasks/{approved}/runs").json()
    assert client.post(f"/tasks/{approved}/retry", json={"run_id": run["id"]}).status_code < 300
    assert queue.claim_subscription_probe(UUID(pilot), UUID(approved)) is None
    assert client.get(f"/tasks/{queued_first}").json()["status"] == "queued"


def test_receipt_requires_one_admitted_model_request_and_only_records_safe_metadata():
    record = {
        "failure": None, "model": "gpt-6.2-sol", "startup_warning_count": 0,
        "requests": {
            "startup_allowed": 3, "inference_admitted": 1, "inference_blocked": 0, "startup_limit": 0,
        },
        "irrelevant_raw_data": "ignored",
    }
    result, error = parse_receipt(json.dumps(record))
    assert error is None and result["startup_requests"] == 3 and result["inference_admitted"] == 1
    assert "irrelevant_raw_data" not in result
    record["requests"]["inference_blocked"] = 1
    assert parse_receipt(json.dumps(record)) == (None, "verification_failed")


def test_claude_receipt_requires_one_verified_turn_within_deadline():
    receipt = {"failure": None, "turns": 1, "elapsed_ms": 2_000, "raw_response": "ignored"}
    result, error = parse_claude_receipt(json.dumps(receipt))
    assert error is None
    assert result == {
        "provider": "claude", "authentication": "claude_pro_subscription", "synthetic_input": True,
        "model": "claude-haiku-4-5", "verified_turns": 1, "elapsed_ms": 2_000, "retry_budget": 0,
    }
    for invalid in ({"turns": 2}, {"turns": True}, {"elapsed_ms": 45_001}):
        assert parse_claude_receipt(json.dumps(receipt | invalid)) == (None, "verification_failed")


@pytest.mark.parametrize("failure", (
    "invalid_cli_envelope", "missing_final_message", "invalid_final_message",
    "verification_failed", "unexpected_turn_count", "private unrecognized response",
))
def test_claude_receipt_accepts_only_known_diagnostics(failure):
    result, error = parse_claude_receipt(json.dumps({"failure": failure, "raw_response": "private input"}))
    assert result is None
    assert error == ("process_error" if failure == "private unrecognized response" else failure)


def test_claude_response_error_is_persisted_without_raw_output(client, database, monkeypatch):
    pilot = project(client, "Offline Claude diagnosis")
    task_id = enqueue(client, pilot, "provider_probe")
    receipt = {"failure": "invalid_cli_envelope", "raw_response": "private fixture"}
    monkeypatch.setattr(subscription_probe_supervisor, "get_sessions", lambda: database[0])
    monkeypatch.setattr(sys, "argv", [
        "subscription_probe_supervisor", "--provider", "claude",
        "--project", pilot, "--approved-task", task_id,
    ])
    monkeypatch.setattr(sys, "stdin", StringIO(json.dumps(receipt) + "\n"))

    assert subscription_probe_supervisor.main() == 1

    run, = client.get(f"/tasks/{task_id}/runs").json()
    assert run["status"] == "failed" and run["error"] == "Subscription canary: invalid_cli_envelope"
    assert "private fixture" not in json.dumps(run)
    assert [event["status"] for event in client.get(f"/tasks/{task_id}/events").json()] == [
        "queued", "running", "failed",
    ]


def test_data_lab_routing_is_project_scoped_and_rejects_user_execution_inputs(client, database):
    pilot = project(client, "Data Lab public benchmark")
    other = project(client, "Unrelated project")
    denied = client.post(f"/projects/{pilot}/tasks", json={
        "title": "Custom unsafe input", "required_capability": "data_lab", "payload": {"path": "/arbitrary"},
    })
    assert denied.status_code == 422
    task_id = enqueue(client, pilot, "data_lab")
    assert client.get(f"/tasks/{task_id}").json()["required_capability"] == "data_lab"
    assert client.get(f"/tasks/{task_id}/routing").json() == {
        "required_capability": "data_lab", "waiting_reason": "awaiting_local_data_lab",
    }
    queue = PostgresQueue(database[0])
    assert queue.claim("legacy") is None
    assert queue.claim_probe(UUID(pilot)) is None
    assert queue.claim_data_lab(UUID(other)) is None
    claim = queue.claim_data_lab(UUID(pilot))
    assert str(claim.task_id) == task_id and claim.lease_token is not None
    assert queue.claim_data_lab(UUID(pilot)) is None
    queue.finish(claim, result={"kind": "data_lab", "mlflow_run_id": "1" * 32})
    run, = client.get(f"/tasks/{task_id}/runs").json()
    assert run["status"] == "completed" and run["worker_id"] == "local-data-lab"
    assert run["result"]["mlflow_run_id"] == "1" * 32
    assert [event["status"] for event in client.get(f"/tasks/{task_id}/events").json()] == [
        "queued", "running", "completed",
    ]


def test_expiry_requeues_distributed_work_and_never_falls_back_to_legacy(client, gateway, database):
    sessions = database[0]
    pilot = project(client, "Recovery project")
    first_credential, first_node = node(sessions, pilot)
    _, second_node = node(sessions, pilot)
    task_id = enqueue(client, pilot)
    first_request = claim_request()
    first = gateway.post(BASE + "/claim", json=first_request, headers=first_node).json()
    old_path = BASE + f"/runs/{first['run_id']}"
    old_body = run_request(first, first_request)
    with sessions.begin() as session:
        session.get(Run, UUID(first["run_id"])).lease_expires_at = session.scalar(select(func.clock_timestamp()))
    assert PostgresQueue(sessions).claim("legacy") is None
    assert client.get(f"/tasks/{task_id}").json()["status"] == "queued"
    assert gateway.post(old_path + "/heartbeat", json=old_body, headers=first_node).json()["detail"] == "lease_expired"
    with sessions.begin() as session:
        revoke(session, first_credential)
    assert gateway.post(old_path + "/finish", json=old_body | {"result": {}}, headers=first_node).status_code == 401
    second_request = claim_request()
    second = gateway.post(BASE + "/claim", json=second_request, headers=second_node).json()
    assert second["task_id"] == task_id and second["run_id"] != first["run_id"]
    assert client.post(f"/tasks/{task_id}/cancel").status_code == 200
    response = gateway.post(BASE + f"/runs/{second['run_id']}/status",
                            json=run_request(second, second_request), headers=second_node)
    assert response.json() == {"cancelled": True}


def test_restore_fences_credentials_and_runs_and_resets_scene_cursor(client, gateway, database, monkeypatch):
    sessions = database[0]
    pilot = project(client, "Restore project")
    _, owner = node(sessions, pilot)
    monkeypatch.setenv("SCENE_PROJECTS", json.dumps([{"project_id": pilot, "label": "QA", "room_id": "control"}]))
    task_id = enqueue(client, pilot)
    request = claim_request()
    first = gateway.post(BASE + "/claim", json=request, headers=owner).json()
    before = client.get("/scene/snapshot", headers=LOCAL).json()["cursor"]

    with sessions.begin() as session:
        assert prepare_restored_database(session) == {"revoked_credentials": 1, "abandoned_runs": 1}
    stale = client.get("/scene/events", params={"after": before}, headers=LOCAL)
    assert stale.status_code == 409
    assert gateway.post(BASE + f"/runs/{first['run_id']}/finish",
                        json=run_request(first, request) | {"result": {}}, headers=owner).status_code == 401
    snapshot = client.get("/scene/snapshot", headers=LOCAL).json()
    assert snapshot["cursor"] != before and snapshot["agents"][0]["status"] == "queued"
    assert client.get(f"/tasks/{task_id}/runs").json()[0]["status"] == "failed"
    assert client.get("/workers/overview").json()["recovered_attempts"] == 1
