from app.queue import PostgresQueue

LOCAL = {"host": "127.0.0.1"}


def test_development_candidate_and_owner_review(client, database, monkeypatch):
    project = client.post("/projects", json={"name": "Tekken development"}).json()["id"]
    monkeypatch.setenv("DEVELOPMENT_WORKER_PROJECT", project)
    monkeypatch.setenv("DEVELOPMENT_WORKER_TOKEN", "development-check")
    worker = LOCAL | {"authorization": "Bearer development-check"}
    task_url = f"/projects/{project}/tasks"
    plan = {"title": "Test the replay preflight", "required_capability": "development",
            "payload": {"plan": "Add offline coverage for the replay preflight."}}
    assert client.post(task_url, json=plan | {"payload": {"plan": "short"}}).status_code == 422
    task = client.post(task_url, json=plan).json()
    queue = PostgresQueue(database[0])
    assert queue.claim("mock") is None
    assert queue.claim_tekken(project, "replay") is None
    root = "/worker/development"
    assert client.post(root + "/claim", headers=LOCAL, json={"worker_id": "dev"}).status_code == 401
    claim = client.post(root + "/claim", headers=worker, json={"worker_id": "dev"}).json()
    assert claim["task_id"] == task["id"]
    run_url = root + "/runs/" + claim["run_id"]
    owned = {"task_id": task["id"], "lease_token": claim["lease_token"]}
    assert client.post(run_url + "/heartbeat", headers=worker, json=owned).status_code == 200
    assert client.post(run_url + "/finish", headers=worker, json=owned | {"result": {}}).status_code == 422
    result = {"kind": "development", "base_commit": "a" * 40, "executor": "codex_subscription",
              "files": ["tests/test_tekken_capture.py"], "patch": "diff --git a/a b/a\n",
              "summary": "Added offline replay coverage.", "checks_passed": True, "check_output": "1 passed"}
    assert client.post(run_url + "/finish", headers=worker, json=owned | {"result": result}).status_code == 204
    idle = client.get("/operations/workers", headers=LOCAL).json()["workers"]
    assert any(item["worker"] == "dev:dev" and item["state"] == "idle" for item in idle)
    reviews = f"/development/runs/{claim['run_id']}/review"
    assert client.post(reviews, json={"decision": "approved"}).status_code == 403
    assert client.post(reviews, headers=LOCAL, json={"decision": "approved", "note": "Reviewed."}).status_code == 201
    assert client.post(reviews, headers=LOCAL, json={"decision": "changes_requested"}).status_code == 409
    recorded = client.get(f"/tasks/{task['id']}/runs").json()[0]["result"]
    assert recorded["patch"] == result["patch"]
    assert recorded["review"]["decision"] == "approved"
