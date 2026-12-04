import json
from concurrent.futures import ThreadPoolExecutor
from threading import Event as Signal
from uuid import UUID

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import OperationalError

from app.models import Event, Task
from app.queue import PostgresQueue

LOCAL = {"host": "127.0.0.1:8000"}


def register(client, monkeypatch):
    response = client.post("/projects", json={"name": "Scene replay test"})
    project = response.json()["id"]
    monkeypatch.setenv("SCENE_PROJECTS", json.dumps([
        {"project_id": project, "label": "Allowed", "room_id": "control"},
    ]))
    return project


def enqueue(client, project):
    response = client.post(f"/projects/{project}/tasks", json={"title": "Private task title", "payload": {}})
    assert response.status_code == 201
    return response.json()["id"]


def snapshot(client):
    response = client.get("/scene/snapshot", headers=LOCAL)
    assert response.status_code == 200
    return response.json()


def replay(client, cursor, limit=50):
    response = client.get("/scene/events", params={"after": cursor, "limit": limit}, headers=LOCAL)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    return response.json()


def test_replay_is_scoped_paginated_and_compatible_with_legacy_history(client, database, monkeypatch):
    project = register(client, monkeypatch)
    start = snapshot(client)["cursor"]
    other = client.post("/projects", json={"name": "Hidden project"}).json()["id"]
    hidden = enqueue(client, other)
    assert replay(client, start)["cursor"] == start

    task_id = enqueue(client, project)
    queue = PostgresQueue(database[0])
    claim = queue.claim("worker")
    # The earlier hidden task is claimed first and produces no scene records.
    assert str(claim.task_id) == hidden
    queue.finish(claim, result={})
    claim = queue.claim("worker")
    queue.finish(claim, result={"secret": "hidden"})

    batch = replay(client, start, limit=1)
    assert batch["hasMore"] and len(batch["events"]) == 1
    assert batch["events"][0]["eventType"] == "task.queued"
    assert "runId" not in batch["events"][0]
    following = replay(client, batch["cursor"])
    assert not following["hasMore"]
    assert [item["eventType"] for item in following["events"]] == ["run.started", "run.completed"]
    assert len({item["eventId"] for item in batch["events"] + following["events"]}) == 3
    assert all(item["projectId"] == project and item["taskId"] == task_id for item in following["events"])
    assert following["cursor"] == snapshot(client)["cursor"]
    assert replay(client, following["cursor"])["events"] == []
    assert "secret" not in str(following)
    legacy = client.get(f"/tasks/{task_id}/events").json()
    assert [item["status"] for item in legacy] == ["queued", "running", "completed"]
    assert all(isinstance(item["id"], int) and "stream_id" not in item for item in legacy)

    monkeypatch.setenv("SCENE_PROJECTS", "[]")
    response = client.get("/scene/events", params={"after": following["cursor"]}, headers=LOCAL)
    assert response.status_code == 409 and response.json()["detail"] == "scene_snapshot_required"
    assert client.get("/scene/events", params={"after": start}, headers={"host": "other.example"}).status_code == 403


def test_replay_does_not_skip_event_when_an_older_database_identity_is_allocated_first(client, database, monkeypatch):
    project = register(client, monkeypatch)
    sessions = database[0]
    early = Signal()
    later_committed = Signal()
    start = snapshot(client)["cursor"]

    def writer():
        with sessions.begin() as session:
            earlier_id = session.scalar(select(func.nextval(func.pg_get_serial_sequence("events", "id"))))
            task = Task(project_id=UUID(project), title="Delayed writer", payload={})
            session.add(task)
            session.flush()
            early.set()
            assert later_committed.wait(5)
            session.add(Event(id=earlier_id, task_id=task.id, status="queued"))
            return task.id

    with ThreadPoolExecutor(max_workers=1) as executor:
        pending = executor.submit(writer)
        try:
            assert early.wait(5)
            first_visible = enqueue(client, project)
            first_page = replay(client, start)
            assert [item["taskId"] for item in first_page["events"]] == [first_visible]
        finally:
            later_committed.set()
        delayed = str(pending.result(timeout=5))
    second_page = replay(client, first_page["cursor"])
    assert [item["taskId"] for item in second_page["events"]] == [delayed]


def test_replay_boundary_never_advances_across_an_uncommitted_position(client, database, monkeypatch):
    project = register(client, monkeypatch)
    sessions = database[0]
    start = snapshot(client)["cursor"]
    with sessions.begin() as first:
        task = Task(project_id=UUID(project), title="First writer", payload={})
        first.add(task)
        first.flush()
        first.add(Event(task_id=task.id, status="queued"))
        first.flush()

        with pytest.raises(OperationalError) as blocked:
            with sessions.begin() as second:
                second.execute(text("SET LOCAL lock_timeout = '200ms'"))
                other = Task(project_id=UUID(project), title="Concurrent writer", payload={})
                second.add(other)
                second.flush()
                second.add(Event(task_id=other.id, status="queued"))
                second.flush()
        assert blocked.value.orig.sqlstate == "55P03"
        during = snapshot(client)
        assert during["agents"][0]["status"] == "idle" and during["cursor"] == start
        assert replay(client, start)["events"] == []

    visible = replay(client, start)
    assert [item["taskId"] for item in visible["events"]] == [str(task.id)]
    second_id = enqueue(client, project)
    following = replay(client, visible["cursor"])
    assert [item["taskId"] for item in following["events"]] == [second_id]
