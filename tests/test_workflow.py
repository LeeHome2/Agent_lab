import csv
import os
import socket
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
from datetime import timedelta
from io import StringIO
from threading import Event as ThreadEvent
from threading import Thread
from time import monotonic, sleep
from uuid import UUID, uuid4

import pytest
import uvicorn
from sqlalchemy import event, select

from app.main import app
from app.models import Event, Project, Run, Status, Task
from app.queue import LEASE_EXPIRED_ERROR, MAX_ATTEMPTS, PostgresQueue, transition
from app.worker_queue import LeaseExpired, RunCancelled


def enqueue(client, project_id, **payload):
    response = client.post(
        f"/projects/{project_id}/tasks", json={"title": "Mock task", "payload": payload},
    )
    assert response.status_code == 201, response.text
    task = response.json()
    assert task["status"] == "queued"
    return task["id"]


def register_project(client):
    response = client.post("/projects", json={"name": "Integration test"})
    assert response.status_code == 201
    return response.json()["id"]


@contextmanager
def start_worker(database, *, http_url=None, token=None):
    env = os.environ.copy()
    if http_url is None:
        _, url, options = database
        env.update(DATABASE_URL=url, PGOPTIONS=options, WORKER_QUEUE_BACKEND="postgres")
    else:
        env.pop("DATABASE_URL", None)
        env.pop("TEST_DATABASE_URL", None)
        env.pop("PGOPTIONS", None)
        env.update(WORKER_API_URL=http_url, WORKER_API_TOKEN=token, WORKER_QUEUE_BACKEND="http")
    worker = subprocess.Popen([sys.executable, "-m", "app.worker"], env=env)
    try:
        yield worker
    finally:
        if worker.poll() is None:
            worker.terminate()
            try:
                worker.wait(timeout=10)
            except subprocess.TimeoutExpired:
                worker.kill()
                worker.wait(timeout=5)


def wait_for_status(client, worker, task_id, expected, *, timeout=10):
    deadline = monotonic() + timeout
    while monotonic() < deadline:
        assert worker.poll() is None, f"Worker exited with {worker.returncode}"
        response = client.get(f"/tasks/{task_id}")
        assert response.status_code == 200
        if response.json()["status"] == expected:
            return
        sleep(0.05)
    pytest.fail(f"Task {task_id} did not reach {expected}: {response.json()}")


def test_worker_process_persists_results_and_resumes_queue(client, database):
    sessions, _, _ = database
    assert client.get("/health").json() == {"status": "ok"}
    project_id = register_project(client)
    first = enqueue(client, project_id, message="hello", delay_ms=400)
    assert client.get(f"/tasks/{first}/runs").json() == []
    with start_worker(database) as worker:
        wait_for_status(client, worker, first, "running")
        wait_for_status(client, worker, first, "completed")

    assert client.get("/health").status_code == 200
    second = enqueue(client, project_id, fail=True)
    assert client.get(f"/tasks/{second}").json()["status"] == "queued"
    assert client.get(f"/tasks/{second}/runs").json() == []
    with start_worker(database) as worker:
        wait_for_status(client, worker, second, "failed")

    for task_id, terminal in ((first, "completed"), (second, "failed")):
        response = client.get(f"/tasks/{task_id}/runs")
        assert response.status_code == 200
        run, = response.json()
        assert run["status"] == terminal
        assert run["attempt"] == 1
        assert run["worker_id"]
        assert run["finished_at"] >= run["started_at"]
        if terminal == "completed":
            assert run["result"] == {"echo": {"message": "hello", "delay_ms": 400}}
            assert run["error"] is None
        else:
            assert run["result"] is None
            assert run["error"] == "Mock failure requested"

        events = client.get(f"/tasks/{task_id}/events").json()
        assert [event["status"] for event in events] == ["queued", "running", terminal]
        assert [event["run_id"] for event in events] == [None, run["id"], run["id"]]
        with sessions() as session:
            assert session.get(Project, UUID(project_id)).name == "Integration test"
            assert session.get(Task, UUID(task_id)).status == terminal
            assert session.get(Run, UUID(run["id"])).status == terminal
            assert [session.get(Event, event["id"]).status for event in events] == [
                "queued", "running", terminal,
            ]


def test_claim_skips_locked_task_and_finish_is_idempotent(client, database):
    sessions, _, _ = database
    project_id = register_project(client)
    first = enqueue(client, project_id)
    second = enqueue(client, project_id)
    queue = PostgresQueue(sessions)

    with sessions.begin() as session:
        session.execute(select(Task).where(Task.id == UUID(first)).with_for_update())
        second_claim = queue.claim("worker-b")
        assert second_claim.task_id == UUID(second)
        assert queue.claim("worker-c") is None

    first_claim = queue.claim("worker-a")
    assert first_claim.task_id == UUID(first)
    assert queue.claim("worker-c") is None
    queue.finish(first_claim, result={"echo": {}})
    queue.finish(first_claim, result={"echo": {}})
    with pytest.raises(ValueError, match="both be running"):
        queue.finish(first_claim, error="conflicting result")
    assert [row["status"] for row in client.get(f"/tasks/{first}/events").json()] == [
        "queued", "running", "completed",
    ]


def test_claim_rolls_back_when_event_creation_fails(client, database, monkeypatch):
    sessions, _, _ = database
    task_id = enqueue(client, register_project(client))
    queue = PostgresQueue(sessions)

    def fail_transition(*args, **kwargs):
        raise RuntimeError("Event creation failed")

    with monkeypatch.context() as patch:
        patch.setattr("app.queue.transition", fail_transition)
        with pytest.raises(RuntimeError, match="Event creation failed"):
            queue.claim("worker-a")

    assert client.get(f"/tasks/{task_id}").json()["status"] == "queued"
    assert client.get(f"/tasks/{task_id}/runs").json() == []
    assert [row["status"] for row in client.get(f"/tasks/{task_id}/events").json()] == ["queued"]
    claim = queue.claim("worker-b")
    assert claim.task_id == UUID(task_id)
    assert client.get(f"/tasks/{task_id}/runs").json()[0]["attempt"] == 1


def test_api_rejects_unknown_ids_and_invalid_mock_payload(client):
    missing = uuid4()
    assert client.post(f"/projects/{missing}/tasks", json={"title": "Task"}).status_code == 404
    for suffix in ("", "/runs", "/events"):
        assert client.get(f"/tasks/{missing}{suffix}").status_code == 404

    project_id = register_project(client)
    for payload in ({"fail": "true"}, {"delay_ms": 5001}, {"delay_ms": -1}):
        response = client.post(
            f"/projects/{project_id}/tasks", json={"title": "Task", "payload": payload},
        )
        assert response.status_code == 422


def expire_run(sessions, run_id):
    with sessions.begin() as session:
        run = session.get(Run, UUID(str(run_id)))
        run.started_at -= timedelta(minutes=1)


def test_restarts_task_after_worker_is_killed(client, database):
    sessions, _, _ = database
    task_id = enqueue(client, register_project(client), delay_ms=2500)
    with start_worker(database) as worker:
        wait_for_status(client, worker, task_id, "running")
        worker.kill()
        worker.wait(timeout=5)

    first_run, = client.get(f"/tasks/{task_id}/runs").json()
    assert first_run["status"] == "running"
    expire_run(sessions, first_run["id"])

    with start_worker(database) as worker:
        wait_for_status(client, worker, task_id, "completed")

    first, second = client.get(f"/tasks/{task_id}/runs").json()
    assert first["attempt"] == 1
    assert first["status"] == "failed"
    assert first["error"] == LEASE_EXPIRED_ERROR
    assert first["finished_at"]
    assert second["attempt"] == 2
    assert second["status"] == "completed"
    assert [event["status"] for event in client.get(f"/tasks/{task_id}/events").json()] == [
        "queued", "running", "failed", "queued", "running", "completed",
    ]


def test_expired_attempts_cannot_finish_and_retries_are_bounded(client, database):
    sessions, _, _ = database
    task_id = enqueue(client, register_project(client))
    queue = PostgresQueue(sessions)
    for attempt in range(1, MAX_ATTEMPTS + 1):
        claim = queue.claim("worker")
        assert claim is not None
        with sessions() as session:
            assert session.get(Run, claim.run_id).attempt == attempt
        expire_run(sessions, claim.run_id)
        with pytest.raises(LeaseExpired):
            queue.finish(claim, result={"echo": {}})

    assert queue.claim("worker") is None
    with pytest.raises(LeaseExpired):
        queue.finish(claim, result={"echo": {}})
    assert client.get(f"/tasks/{task_id}").json()["status"] == "failed"
    runs = client.get(f"/tasks/{task_id}/runs").json()
    assert [run["status"] for run in runs] == ["failed"] * MAX_ATTEMPTS
    events = client.get(f"/tasks/{task_id}/events").json()
    assert [event["status"] for event in events] == ["queued", "running", "failed"] * MAX_ATTEMPTS


def test_worker_api_requires_token_and_protects_expired_runs(client, database, monkeypatch):
    sessions, _, _ = database
    request = {"worker_id": "http-worker"}
    monkeypatch.delenv("WORKER_API_TOKEN", raising=False)
    assert client.post("/worker/claim", json=request).status_code == 404

    token = uuid4().hex
    monkeypatch.setenv("WORKER_API_TOKEN", token)
    headers = {"Authorization": f"Bearer {token}"}
    assert client.post("/worker/claim", json=request).status_code == 401
    assert client.post(
        "/worker/claim", json=request, headers={"Authorization": "Bearer wrong"},
    ).status_code == 401
    assert client.post("/worker/claim", json=request, headers=headers).status_code == 204

    task_id = enqueue(client, register_project(client))
    response = client.post("/worker/claim", json=request, headers=headers)
    assert response.status_code == 200
    first = response.json()
    assert first["task_id"] == task_id
    endpoint = f"/worker/runs/{first['run_id']}/finish"
    result = {"task_id": task_id, "result": {"echo": {}}}
    assert client.post(endpoint, json=result).status_code == 401
    assert client.post(
        endpoint, json={**result, "error": "invalid"}, headers=headers,
    ).status_code == 422

    expire_run(sessions, first["run_id"])
    response = client.post(endpoint, json=result, headers=headers)
    assert response.status_code == 409
    assert response.json()["detail"] == "lease_expired"

    second = client.post("/worker/claim", json=request, headers=headers).json()
    assert second["task_id"] == task_id
    assert second["run_id"] != first["run_id"]
    endpoint = f"/worker/runs/{second['run_id']}/finish"
    assert client.post(endpoint, json=result, headers=headers).status_code == 204
    assert client.post(endpoint, json=result, headers=headers).status_code == 204
    assert client.post(
        endpoint, json={"task_id": task_id, "error": "conflicting result"}, headers=headers,
    ).status_code == 409
    assert [run["status"] for run in client.get(f"/tasks/{task_id}/runs").json()] == [
        "failed", "completed",
    ]

    cancelled_id = enqueue(client, register_project(client))
    active = client.post("/worker/claim", json=request, headers=headers).json()
    assert active["task_id"] == cancelled_id
    endpoint = f"/worker/runs/{active['run_id']}"
    params = {"task_id": cancelled_id}
    assert client.get(f"{endpoint}/cancellation", params=params).status_code == 401
    assert client.get(f"{endpoint}/cancellation", params=params, headers=headers).json() == {
        "cancelled": False,
    }
    assert client.post(f"/tasks/{cancelled_id}/cancel").status_code == 200
    assert client.get(f"{endpoint}/cancellation", params=params, headers=headers).json() == {
        "cancelled": True,
    }
    late = client.post(
        f"{endpoint}/finish", json={"task_id": cancelled_id, "result": {}}, headers=headers,
    )
    assert late.status_code == 409
    assert late.json()["detail"] == "run_cancelled"


@contextmanager
def serve_http():
    server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False))
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        host, port = listener.getsockname()
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = monotonic() + 5
            while thread.is_alive() and not server.started and monotonic() < deadline:
                sleep(0.05)
            assert server.started
            yield f"http://{host}:{port}"
        finally:
            server.should_exit = True
            thread.join(timeout=5)
            assert not thread.is_alive()


def test_http_worker_runs_without_database_settings(client, database, monkeypatch):
    token = uuid4().hex
    monkeypatch.setenv("WORKER_API_TOKEN", token)
    project_id = register_project(client)
    success = enqueue(client, project_id, message="over http")
    failure = enqueue(client, project_id, fail=True)
    with serve_http() as url, start_worker(database, http_url=url, token=token) as worker:
        wait_for_status(client, worker, success, "completed")
        wait_for_status(client, worker, failure, "failed")

    successful_run, = client.get(f"/tasks/{success}/runs").json()
    failed_run, = client.get(f"/tasks/{failure}/runs").json()
    assert successful_run["result"] == {"echo": {"message": "over http"}}
    assert failed_run["error"] == "Mock failure requested"
    for task_id, terminal in ((success, "completed"), (failure, "failed")):
        events = client.get(f"/tasks/{task_id}/events").json()
        assert [event["status"] for event in events] == ["queued", "running", terminal]


def test_project_task_list_filters_and_pages_with_timestamp_ties(client, database):
    sessions, _, _ = database
    project_id = register_project(client)
    other_project = register_project(client)
    endpoint = f"/projects/{project_id}/tasks"
    assert client.get(endpoint).json() == {"items": [], "next_cursor": None}
    assert client.get(f"/projects/{uuid4()}/tasks").status_code == 404

    completed = enqueue(client, project_id)
    failed = enqueue(client, project_id, fail=True)
    queued = enqueue(client, project_id)
    unrelated = enqueue(client, other_project)
    queue = PostgresQueue(sessions)
    successful_run = queue.claim("worker")
    assert str(successful_run.task_id) == completed
    queue.finish(successful_run, result={"echo": {}})
    failed_run = queue.claim("worker")
    assert str(failed_run.task_id) == failed
    queue.finish(failed_run, error="Mock failure requested")

    with sessions.begin() as session:
        tasks = [session.get(Task, UUID(task_id)) for task_id in (completed, failed, queued)]
        for task in tasks:
            task.created_at = tasks[0].created_at

    first = client.get(endpoint, params={"limit": 2}).json()
    expected = sorted((completed, failed, queued), reverse=True)
    assert [item["id"] for item in first["items"]] == expected[:2]
    assert first["next_cursor"] == expected[1]
    second = client.get(endpoint, params={"limit": 2, "cursor": first["next_cursor"]}).json()
    assert [item["id"] for item in second["items"]] == expected[2:]
    assert second["next_cursor"] is None
    for params in ({"cursor": unrelated}, {"limit": 101}, {"status": "unknown"}):
        assert client.get(endpoint, params=params).status_code == 422

    item, = client.get(endpoint, params={"status": "failed"}).json()["items"]
    assert item["id"] == failed
    assert item["last_run_id"] == str(failed_run.run_id)
    assert item["last_run_status"] == "failed"
    assert item["attempt_count"] == 1
    item, = client.get(endpoint, params={"status": "queued"}).json()["items"]
    assert item["id"] == queued
    assert item["last_run_id"] is None
    assert item["last_run_status"] is None
    assert item["attempt_count"] == 0


def test_manual_retry_targets_latest_failure_and_preserves_total_attempt_limit(client, database):
    sessions, _, _ = database
    project_id = register_project(client)
    task_id = enqueue(client, project_id, fail=True)
    endpoint = f"/tasks/{task_id}/retry"
    queue = PostgresQueue(sessions)

    assert client.post(f"/tasks/{uuid4()}/retry", json={"run_id": str(uuid4())}).status_code == 404
    assert client.post(endpoint, json={"run_id": str(uuid4())}).status_code == 409

    first_run_id = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        claim = queue.claim("worker")
        assert str(claim.task_id) == task_id
        assert claim.payload == {"fail": True}
        payload = {"run_id": str(claim.run_id)}
        assert client.post(endpoint, json=payload).status_code == 409
        queue.finish(claim, error="Mock failure requested")

        if first_run_id is None:
            first_run_id = payload["run_id"]
        else:
            assert client.post(endpoint, json={"run_id": first_run_id}).status_code == 409

        response = client.post(endpoint, json=payload)
        if attempt < MAX_ATTEMPTS:
            assert response.status_code == 202
            assert response.json()["status"] == "queued"
            assert client.post(endpoint, json=payload).status_code == 409
            page = client.get(f"/projects/{project_id}/tasks", params={"status": "queued"}).json()
            item, = page["items"]
            assert item["last_run_id"] == payload["run_id"]
            assert item["last_run_status"] == "failed"
            assert item["attempt_count"] == attempt
        else:
            assert response.status_code == 409
            assert response.json()["detail"] == "Task has reached its attempt limit"

    assert queue.claim("worker") is None
    runs = client.get(f"/tasks/{task_id}/runs").json()
    assert [run["attempt"] for run in runs] == list(range(1, MAX_ATTEMPTS + 1))
    events = client.get(f"/tasks/{task_id}/events").json()
    assert [event["status"] for event in events] == ["queued", "running", "failed"] * MAX_ATTEMPTS
    assert all(event["run_id"] is None for event in events if event["status"] == "queued")


def test_project_list_pages_by_creation_and_id(client, database):
    sessions, _, _ = database
    assert client.get("/projects").json() == {"items": [], "next_cursor": None}
    older, one, two = (register_project(client) for _ in range(3))
    with sessions.begin() as session:
        older_project, first, second = [session.get(Project, UUID(id_)) for id_ in (older, one, two)]
        second.created_at = first.created_at
        older_project.created_at = first.created_at - timedelta(days=1)

    page = client.get("/projects", params={"limit": 2}).json()
    expected = sorted((one, two), reverse=True)
    assert [item["id"] for item in page["items"]] == expected
    assert page["items"][0]["name"] == "Integration test"
    assert page["next_cursor"] == expected[-1]
    page = client.get("/projects", params={"limit": 2, "cursor": page["next_cursor"]}).json()
    assert [item["id"] for item in page["items"]] == [older]
    assert page["next_cursor"] is None
    for params in ({"limit": 0}, {"cursor": str(uuid4())}, {"cursor": "invalid"}):
        assert client.get("/projects", params=params).status_code == 422


def test_project_task_summary_is_scoped_and_tracks_retry(client, database):
    sessions, _, _ = database
    project_id, other_project = (register_project(client) for _ in range(2))
    endpoint = f"/projects/{project_id}/tasks/summary"
    assert client.get(f"/projects/{uuid4()}/tasks/summary").status_code == 404
    assert client.get(endpoint).json() == {
        "total": 0, "queued": 0, "running": 0, "completed": 0, "failed": 0, "cancelled": 0,
    }

    completed = enqueue(client, project_id)
    failed = enqueue(client, project_id, fail=True)
    running = enqueue(client, project_id)
    enqueue(client, project_id)
    enqueue(client, other_project)
    queue = PostgresQueue(sessions)
    claim = queue.claim("worker")
    assert str(claim.task_id) == completed
    queue.finish(claim, result={"echo": {}})
    failure = queue.claim("worker")
    assert str(failure.task_id) == failed
    queue.finish(failure, error="Mock failure requested")
    assert str(queue.claim("worker").task_id) == running
    assert client.get(endpoint).json() == {
        "total": 4, "queued": 1, "running": 1, "completed": 1, "failed": 1, "cancelled": 0,
    }

    response = client.post(f"/tasks/{failed}/retry", json={"run_id": str(failure.run_id)})
    assert response.status_code == 202
    assert client.get(endpoint).json() == {
        "total": 4, "queued": 2, "running": 1, "completed": 1, "failed": 0, "cancelled": 0,
    }
    assert client.get(f"/projects/{other_project}/tasks/summary").json() == {
        "total": 1, "queued": 1, "running": 0, "completed": 0, "failed": 0, "cancelled": 0,
    }


def test_cancellation_is_idempotent_and_visible_in_project_views(client, database):
    sessions, _, _ = database
    project_id = register_project(client)
    task_id = enqueue(client, project_id)
    task_url = f"/tasks/{task_id}"

    assert client.post(f"/tasks/{uuid4()}/cancel").status_code == 404
    first = client.post(f"{task_url}/cancel")
    assert first.status_code == 200
    assert first.json()["status"] == "cancelled"
    assert client.post(f"{task_url}/cancel").json() == first.json()
    assert PostgresQueue(sessions).claim("worker") is None
    assert client.get(f"{task_url}/runs").json() == []
    events = client.get(f"{task_url}/events").json()
    assert [(row["status"], row["run_id"]) for row in events] == [
        ("queued", None), ("cancelled", None),
    ]
    endpoint = f"/projects/{project_id}/tasks"
    item, = client.get(endpoint, params={"status": "cancelled"}).json()["items"]
    assert item["id"] == task_id
    assert item["attempt_count"] == 0
    assert client.get(f"{endpoint}/summary").json() == {
        "total": 1, "queued": 0, "running": 0, "completed": 0, "failed": 0, "cancelled": 1,
    }


def test_cancel_requeued_task_preserves_previous_runs(client, database):
    sessions, _, _ = database
    task_id = enqueue(client, register_project(client), fail=True)
    task_url = f"/tasks/{task_id}"
    queue = PostgresQueue(sessions)
    claim = queue.claim("worker")
    queue.finish(claim, error="Mock failure requested")
    assert client.post(f"{task_url}/retry", json={"run_id": str(claim.run_id)}).status_code == 202
    assert client.post(f"{task_url}/cancel").json()["status"] == "cancelled"
    assert client.post(f"{task_url}/retry", json={"run_id": str(claim.run_id)}).status_code == 409
    assert queue.claim("worker") is None
    run, = client.get(f"{task_url}/runs").json()
    assert run["id"] == str(claim.run_id)
    assert run["status"] == "failed"
    events = client.get(f"{task_url}/events").json()
    assert [row["status"] for row in events] == ["queued", "running", "failed", "queued", "cancelled"]
    assert events[-1]["run_id"] is None


@pytest.mark.parametrize("first", ["cancel", "claim"])
def test_cancellation_and_claim_compete_for_one_task(client, database, monkeypatch, first):
    sessions, _, _ = database
    task_id = enqueue(client, register_project(client))
    task_url = f"/tasks/{task_id}"
    queue = PostgresQueue(sessions)
    lock_held = ThreadEvent()
    cancel_query = ThreadEvent()
    release = ThreadEvent()
    engine = sessions.kw["bind"]

    def hold_locked_transition(task, status, **kwargs):
        lock_held.set()
        assert release.wait(timeout=5)
        return transition(task, status, **kwargs)

    def observe_cancel_query(_conn, _cursor, statement, _args, _context, _executemany):
        if "FROM tasks" in statement and "FOR UPDATE" in statement and "SKIP LOCKED" not in statement:
            cancel_query.set()

    event.listen(engine, "before_cursor_execute", observe_cancel_query)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            if first == "cancel":
                monkeypatch.setattr("app.main.transition", hold_locked_transition)
                cancel = pool.submit(client.post, f"{task_url}/cancel")
                try:
                    assert lock_held.wait(timeout=5)
                    assert pool.submit(queue.claim, "worker").result(timeout=5) is None
                finally:
                    release.set()
                assert cancel.result(timeout=5).status_code == 200
                assert client.get(task_url).json()["status"] == Status.CANCELLED
                assert client.get(f"{task_url}/runs").json() == []
            else:
                monkeypatch.setattr("app.queue.transition", hold_locked_transition)
                claim = pool.submit(queue.claim, "worker")
                try:
                    assert lock_held.wait(timeout=5)
                    cancel = pool.submit(client.post, f"{task_url}/cancel")
                    assert cancel_query.wait(timeout=5)
                finally:
                    release.set()
                active = claim.result(timeout=5)
                assert active.task_id == UUID(task_id)
                assert cancel.result(timeout=5).status_code == 200
                assert client.get(task_url).json()["status"] == Status.CANCELLED
                run, = client.get(f"{task_url}/runs").json()
                assert run["id"] == str(active.run_id)
                assert run["status"] == "cancelled"
    finally:
        event.remove(engine, "before_cursor_execute", observe_cancel_query)

    expected = ["queued", "cancelled"] if first == "cancel" else ["queued", "running", "cancelled"]
    assert [row["status"] for row in client.get(f"{task_url}/events").json()] == expected


@pytest.mark.parametrize("first", ["cancel", "finish"])
def test_running_cancel_and_finish_have_one_terminal_outcome(client, database, monkeypatch, first):
    sessions, _, _ = database
    task_id = enqueue(client, register_project(client))
    task_url = f"/tasks/{task_id}"
    queue = PostgresQueue(sessions)
    claim = queue.claim("worker")
    lock_held = ThreadEvent()
    rival_query = ThreadEvent()
    release = ThreadEvent()
    engine = sessions.kw["bind"]

    def hold_locked_transition(task, status, **kwargs):
        lock_held.set()
        assert release.wait(timeout=5)
        return transition(task, status, **kwargs)

    def observe_rival_query(_conn, _cursor, statement, _args, _context, _executemany):
        if lock_held.is_set() and "FROM tasks" in statement and "FOR UPDATE" in statement:
            rival_query.set()

    target = "app.main.transition" if first == "cancel" else "app.queue.transition"
    monkeypatch.setattr(target, hold_locked_transition)
    event.listen(engine, "before_cursor_execute", observe_rival_query)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            if first == "cancel":
                cancel = pool.submit(client.post, f"{task_url}/cancel")
            else:
                finish = pool.submit(queue.finish, claim, result={"echo": {}})
            try:
                assert lock_held.wait(timeout=5)
                if first == "cancel":
                    finish = pool.submit(queue.finish, claim, result={"echo": {}})
                else:
                    cancel = pool.submit(client.post, f"{task_url}/cancel")
                assert rival_query.wait(timeout=5)
            finally:
                release.set()

            if first == "cancel":
                assert cancel.result(timeout=5).status_code == 200
                with pytest.raises(RunCancelled):
                    finish.result(timeout=5)
            else:
                finish.result(timeout=5)
                assert cancel.result(timeout=5).status_code == 409
    finally:
        event.remove(engine, "before_cursor_execute", observe_rival_query)

    terminal = "cancelled" if first == "cancel" else "completed"
    assert client.get(task_url).json()["status"] == terminal
    run, = client.get(f"{task_url}/runs").json()
    assert run["status"] == terminal
    assert run["finished_at"]
    assert run["result"] == (None if first == "cancel" else {"echo": {}})
    events = client.get(f"{task_url}/events").json()
    assert [row["status"] for row in events] == ["queued", "running", terminal]
    assert events[-1]["run_id"] == run["id"]


@pytest.mark.parametrize("transport", ["postgres", "http"])
def test_worker_releases_cancelled_mock_execution_early(client, database, monkeypatch, transport):
    token = uuid4().hex if transport == "http" else None
    if token:
        monkeypatch.setenv("WORKER_API_TOKEN", token)
    project = register_project(client)
    task_id = enqueue(client, project, delay_ms=5000)
    task_url = f"/tasks/{task_id}"
    with (serve_http() if token else nullcontext()) as url:
        with start_worker(database, http_url=url, token=token) as worker:
            wait_for_status(client, worker, task_id, "running")
            cancel = client.post(f"{task_url}/cancel")
            assert cancel.status_code == 200
            assert cancel.json()["status"] == "cancelled"
            control = enqueue(client, project)
            wait_for_status(client, worker, control, "completed", timeout=4)
            assert client.post(f"{task_url}/cancel").json() == cancel.json()

    run, = client.get(f"{task_url}/runs").json()
    assert run["status"] == "cancelled"
    assert run["result"] is None
    events = client.get(f"{task_url}/events").json()
    assert [row["status"] for row in events] == ["queued", "running", "cancelled"]
    assert events[-1]["run_id"] == run["id"]


def test_task_title_search_combines_with_status_and_cursor(client, database):
    sessions, _, _ = database
    project_id, other_project = (register_project(client) for _ in range(2))
    endpoint = f"/projects/{project_id}/tasks"

    def add(project, title):
        response = client.post(f"/projects/{project}/tasks", json={"title": title})
        assert response.status_code == 201
        return response.json()["id"]

    first = add(project_id, "Build 100%_Ready")
    second = add(project_id, "build 100XYReady")
    third = add(project_id, "한국어 결과")
    fourth = add(project_id, "tmp/cache")
    add(other_project, "build elsewhere")
    queue = PostgresQueue(sessions)
    claim = queue.claim("worker")
    assert str(claim.task_id) == first
    queue.finish(claim, error="Mock failure requested")

    page = client.get(endpoint, params={"q": " BUILD ", "limit": 1}).json()
    assert [item["id"] for item in page["items"]] == [second]
    assert page["next_cursor"] == second
    page = client.get(endpoint, params={"q": "build", "limit": 1, "cursor": second}).json()
    assert [item["id"] for item in page["items"]] == [first]
    assert page["next_cursor"] is None

    for params, expected in (
        ({"q": "%_"}, [first]),
        ({"q": "/"}, [fourth]),
        ({"q": "한국어"}, [third]),
        ({"q": "build", "status": "failed"}, [first]),
        ({"q": "build", "status": "cancelled"}, []),
        ({"q": "   "}, [fourth, third, second, first]),
    ):
        response = client.get(endpoint, params=params)
        assert response.status_code == 200
        assert [item["id"] for item in response.json()["items"]] == expected

    assert client.get(endpoint, params={"q": "a" * 201}).status_code == 422


def test_task_csv_exports_all_matches_and_the_latest_run(client, database):
    sessions, _, _ = database
    project_id, other_project = (register_project(client) for _ in range(2))
    endpoint = f"/projects/{project_id}/tasks"

    def add(project, title):
        response = client.post(f"/projects/{project}/tasks", json={"title": title})
        assert response.status_code == 201
        return response.json()["id"]

    risk_title = "=1+1 내보내기"
    titled_row = '내보내기, "한글"\n다음 줄'
    failed = add(project_id, risk_title)
    quoted = add(project_id, titled_row)
    expected = [failed, quoted]
    expected.extend(add(project_id, f"내보내기 {index}") for index in range(11))
    add(project_id, "일치하지 않는 제목")
    add(other_project, "내보내기 다른 프로젝트")
    queue = PostgresQueue(sessions)
    claim = queue.claim("worker")
    assert str(claim.task_id) == failed
    queue.finish(claim, error="Explicit test failure")

    page = client.get(endpoint, params={"q": "내보내기", "limit": 12}).json()
    assert len(page["items"]) == 12
    assert page["next_cursor"] is not None
    response = client.get(f"{endpoint}/export", params={"q": "내보내기"})
    assert response.status_code == 200
    assert response.headers["content-type"] == "text/csv; charset=utf-8"
    assert response.headers["content-disposition"] == f'attachment; filename="tasks-{project_id}.csv"'
    assert response.content.startswith(b"\xef\xbb\xbf")
    reader = csv.DictReader(StringIO(response.content.decode("utf-8-sig"), newline=""))
    rows = list(reader)
    assert [row["id"] for row in rows] == list(reversed(expected))
    assert {row["project_id"] for row in rows} == {project_id}
    assert rows[-2]["title"] == titled_row
    assert rows[-2]["attempt_count"] == "0"
    assert rows[-2]["last_run_id"] == rows[-2]["last_run_status"] == ""
    assert rows[-1]["title"] == "'" + risk_title
    assert rows[-1]["attempt_count"] == "1"
    assert rows[-1]["last_run_id"] == str(claim.run_id)
    assert rows[-1]["last_run_status"] == rows[-1]["status"] == "failed"

    filtered = client.get(f"{endpoint}/export", params={"q": "내보내기", "status": "failed"})
    assert list(csv.DictReader(StringIO(filtered.content.decode("utf-8-sig")))) == [rows[-1]]
    empty = client.get(f"{endpoint}/export", params={"status": "cancelled"})
    assert empty.status_code == 200
    reader = csv.DictReader(StringIO(empty.content.decode("utf-8-sig")))
    assert reader.fieldnames == [
        "id", "project_id", "title", "status", "created_at", "updated_at",
        "attempt_count", "last_run_id", "last_run_status",
    ]
    assert list(reader) == []
    assert client.get(f"/projects/{uuid4()}/tasks/export").status_code == 404
