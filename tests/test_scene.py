import json
from datetime import datetime, timezone
from uuid import uuid4

from app.models import Project, Run, Status, Task


LOCAL = {"host": "127.0.0.1:8000"}


def test_scene_is_opt_in_and_loopback(client, monkeypatch):
    monkeypatch.delenv("SCENE_PROJECTS", raising=False)
    result = client.get("/scene/snapshot", headers=LOCAL)
    assert result.status_code == 200
    assert result.json()["agents"] == []
    assert result.headers["cache-control"] == "no-store"
    assert "access-control-allow-origin" not in result.headers
    assert client.get("/scene/snapshot", headers={"host": "untrusted.example"}).status_code == 403
    monkeypatch.setenv("SCENE_PROJECTS", "invalid")
    assert client.get("/scene/snapshot", headers=LOCAL).json() == {"detail": "Scene configuration unavailable"}


def test_scene_projects_only_allowlisted_sanitized_data(client, database, monkeypatch):
    allowed, idle, hidden, missing = (uuid4() for _ in range(4))
    task_id, run_id = uuid4(), uuid4()
    now = datetime.now(timezone.utc)
    with database[0].begin() as session:
        session.add_all([
            Project(id=allowed, name="Private name"), Project(id=idle, name="Other private name"),
            Project(id=hidden, name="Private unrelated project"),
        ])
        session.flush()
        session.add_all([
            Task(id=task_id, project_id=allowed, title="Private running title",
                 status=Status.RUNNING, payload={"test": "private"}),
            Task(project_id=allowed, title="Newer queued title", status=Status.QUEUED, payload={}),
            Task(project_id=hidden, title="Hidden title", status=Status.RUNNING, payload={}),
        ])
        session.flush()
        session.add(Run(
            id=run_id, task_id=task_id, attempt=1, worker_id="private-worker", status=Status.RUNNING, started_at=now,
        ))
    monkeypatch.setenv("SCENE_PROJECTS", json.dumps([
        {"project_id": str(allowed), "room_id": "workspace", "label": "ISO", "gallery_id": "iso"},
        {"project_id": str(idle), "room_id": "lounge", "label": "Empty"},
        {"project_id": str(missing), "room_id": "control", "label": "Missing"},
    ]))
    response = client.get("/scene/snapshot", headers=LOCAL)
    assert response.status_code == 200
    data = response.json()
    assert (data["schemaVersion"], data["source"], data["connection"]) == (1, "live", "connected")
    assert data["observedAt"]
    assert [agent["id"] for agent in data["agents"]] == [f"project:{allowed}", f"project:{idle}"]
    active, idle_slot = data["agents"]
    assert active["status"] == "working" and active["label"] == "ISO" and active["galleryId"] == "iso"
    assert active["taskId"] == str(task_id) and active["runId"] == str(run_id)
    assert idle_slot["status"] == "idle" and "taskId" not in idle_slot
    assert "private" not in response.text.lower()
    with database[0].begin() as session:
        session.get(Task, task_id).status = Status.QUEUED
    queued = client.get("/scene/snapshot", headers=LOCAL).json()["agents"][0]
    assert queued["status"] == "queued" and "runId" not in queued
