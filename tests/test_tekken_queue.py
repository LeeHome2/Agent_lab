from app.queue import PostgresQueue


def test_replay_worker_requires_its_token_and_claims_only_its_project(client, database, monkeypatch):
    project = client.post("/projects", json={"name": "Tekken Lab"}).json()["id"]
    other_project = client.post("/projects", json={"name": "Separate project"}).json()["id"]
    monkeypatch.setenv("TEKKEN_WORKER_PROJECT", project)
    monkeypatch.setenv("TEKKEN_WORKER_TOKEN", "tekken-test")
    monkeypatch.setenv("WORKER_API_TOKEN", "mock-test")
    header = {"host": "127.0.0.1", "authorization": "Bearer tekken-test"}
    endpoint = "/worker/tekken"
    payload = {"duration_seconds": 45, "upload": False, "video_title": "Replay"}
    replay = {"title": "Replay", "required_capability": "tekken_replay", "payload": payload}
    for bad in ({"upload": "yes"}, {"duration_seconds": 10000}, {"file": "trusted-by-operator-only"}):
        request = replay | {"payload": payload | bad}
        assert client.post(f"/projects/{project}/tasks", json=request).status_code == 422
    outsider = client.post(f"/projects/{other_project}/tasks", json=replay).json()
    insider = client.post(f"/projects/{project}/tasks", json=replay).json()
    assert client.get(f"/tasks/{insider['id']}/routing").json()["waiting_reason"] == "awaiting_local_tekken"
    assert not PostgresQueue(database[0]).claim("mock-worker")
    assert client.post(endpoint + "/claim", headers={"host": "127.0.0.1"}, json={"worker_id": "win"}).status_code == 401
    response = client.post(endpoint + "/claim", headers=header, json={"worker_id": "win"})
    assert response.status_code == 200
    claim = response.json()
    assert claim["task_id"] == insider["id"]
    assert claim["payload"] == payload
    assert client.post(endpoint + "/claim", headers=header, json={"worker_id": "win"}).status_code == 204
    assert client.get(f"/tasks/{outsider['id']}").json()["status"] == "queued"

    mock_task = client.post(f"/projects/{project}/tasks", json={"title": "Mock"}).json()
    mock_claim = PostgresQueue(database[0]).claim("mock-worker")
    wrong = {"task_id": mock_task["id"], "lease_token": str(mock_claim.lease_token)}
    assert client.post(endpoint + f"/runs/{mock_claim.run_id}/heartbeat", headers=header, json=wrong).status_code == 409
    run = endpoint + "/runs/" + claim["run_id"]
    owned = {"task_id": claim["task_id"], "lease_token": claim["lease_token"]}
    assert client.post(run + "/heartbeat", headers=header, json=owned).status_code == 200
    result = {"kind": "tekken_replay", "recording": "test.mp4"}
    assert client.post(run + "/finish", headers=header, json=owned | {"result": result}).status_code == 204
    assert client.get(f"/tasks/{insider['id']}/runs").json()[0]["result"] == result
