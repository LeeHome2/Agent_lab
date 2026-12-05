import json
from datetime import datetime, timedelta, timezone

from app.models import Run, WorkerSample
from app.provider_contract import verify_output
from app.queue import PostgresQueue
from app.subscription_probe_supervisor import parse_claude_receipt

LOCAL = {"host": "127.0.0.1"}


def test_worker_snapshot_hides_stale_resources_and_other_projects(client, database, monkeypatch):
    for project, title in (("Visible project", "Visible work"), ("Private project", "Private work")):
        project_id = client.post("/projects", json={"name": project}).json()["id"]
        client.post(f"/projects/{project_id}/tasks", json={"title": title, "payload": {}})
        if project.startswith("Visible"):
            monkeypatch.setenv("SCENE_PROJECTS", json.dumps([
                {"project_id": project_id, "label": project, "room_id": "control"},
            ]))

    sessions, _, _ = database
    queue = PostgresQueue(sessions)
    visible = queue.claim("visible-worker")
    queue.claim("private-worker")
    now = datetime.now(timezone.utc)
    with sessions.begin() as db:
        db.add(WorkerSample(worker_id="visible-worker", sampled_at=now, cpu_percent=0, rss_bytes=4096))
        db.add(WorkerSample(worker_id="idle-worker", sampled_at=now, cpu_percent=1, rss_bytes=2048))
        db.add(WorkerSample(worker_id="offline-worker", sampled_at=now - timedelta(seconds=30), cpu_percent=42))

    assert client.get("/operations/workers").status_code == 403
    dashboard = client.get("/operations/workers", headers=LOCAL).json()
    workers = {row["worker"]: row for row in dashboard["workers"]}
    assert workers["visible-worker"]["cpu_percent"] == 0
    assert workers["visible-worker"]["task"] == "Visible work"
    assert workers["idle-worker"]["state"] == "idle"
    assert workers["offline-worker"]["state"] == "offline"
    assert "cpu_percent" not in workers["offline-worker"]

    scene = client.get("/scene/operations", headers=LOCAL).json()
    assert len(scene["workers"]) == 1
    assert scene["workers"][0]["id"] == str(visible.run_id)
    assert "task" not in scene["workers"][0]
    assert "private-worker" not in json.dumps(scene)
    with sessions.begin() as db:
        db.get(Run, visible.run_id).lease_expires_at = now - timedelta(seconds=1)
    expired = client.get("/scene/operations", headers=LOCAL).json()["workers"][0]
    assert expired["state"] == "lease_expired"
    assert "cpu_percent" not in expired


def test_verified_provider_counters_are_optional_and_allowlisted():
    cli_usage = {"input_tokens": 12, "output_tokens": 3, "cache_read_input_tokens": 0, "private": "discard"}
    output = {
        "type": "result", "subtype": "success", "is_error": False, "result": "agent-lab-ok-match",
        "num_turns": 1, "usage": cli_usage,
    }
    evidence = verify_output("claude", json.dumps(output).encode(), 0, "match",
                             synthetic=False, claude_text_result=True)
    assert evidence.token_usage == {"input_tokens": 12, "output_tokens": 3, "cached_input_tokens": 0}
    receipt = {"failure": None, "turns": 1, "elapsed_ms": 10, "token_usage": evidence.token_usage}
    result, error = parse_claude_receipt(json.dumps(receipt))
    assert error is None and result["token_usage"] == evidence.token_usage
    result, error = parse_claude_receipt(json.dumps(receipt | {"token_usage": {"input_tokens": True}}))
    assert error is None and "token_usage" not in result
