import json
from pathlib import Path
from uuid import UUID

import pytest

from app.ohouse_spec import MAX_SPEC_BYTES, verify_brief
from app.ohouse_worker import run_once
from app.queue import PostgresQueue

SAMPLE = Path(__file__).resolve().parents[1] / "examples" / "ohouse-summer-blockout.json"


def test_assumed_sample_is_reproducible():
    first, error = verify_brief(SAMPLE.read_bytes())
    assert error is None
    assert first == verify_brief(SAMPLE.read_bytes())[0]
    assert first["basis"] == "assumed"
    assert first["veranda_depth_mm"] == 1800
    assert len(first["source_sha256"]) == 64


@pytest.mark.parametrize(("replacement", "expected"), (
    ({"door": {"start_x_mm": 600, "width_mm": 1800, "pocket_start_x_mm": 2400, "pocket_width_mm": 1700}}, "수납부"),
    ({"edge_seat": {"x_mm": 2200, "y_mm": 2000}}, "마루 안쪽"),
    ({"eave_projection_mm": 1600}, "처마 끝선"),
    ({"section_x_mm": 2050}, "단면선"),
    ({"camera": {"position_mm": [1, 2, 3], "target_mm": [1, 2, 3], "lens_mm": 35}}, "타깃"),
    ({"room_width_mm": "4200"}, "JSON"),
    ({"version": True}, "JSON"),
))
def test_invalid_briefs_have_actionable_errors(replacement, expected):
    raw = json.dumps(json.loads(SAMPLE.read_bytes()) | replacement).encode()
    result, error = verify_brief(raw)
    assert result is None and expected in error


def test_rejects_duplicate_keys_and_oversize():
    duplicate = SAMPLE.read_bytes().replace(b'"version": 1', b'"version": 1, "version": 1', 1)
    assert "JSON" in verify_brief(duplicate)[1]
    assert "16 KiB" in verify_brief(b" " * (MAX_SPEC_BYTES + 1))[1]


def test_ohouse_routes_only_to_project_worker_and_records_pass_and_fail(client, database, tmp_path):
    project = client.post("/projects", json={"name": "Tedoori summer-house review"}).json()["id"]
    other = client.post("/projects", json={"name": "Unrelated project"}).json()["id"]
    base = f"/projects/{project}/tasks"
    body = {"title": "Summer-house layout check", "required_capability": "tedoori_ohouse"}
    assert client.post(base, json=body | {"payload": {"file": "/private/path"}}).status_code == 422
    response = client.post(base, json=body)
    assert response.status_code == 201
    task = response.json()["id"]
    assert client.get(f"/tasks/{task}/routing").json() == {
        "required_capability": "tedoori_ohouse", "waiting_reason": "awaiting_local_ohouse",
    }

    queue = PostgresQueue(database[0])
    assert queue.claim("legacy") is None
    assert queue.claim_probe(UUID(project)) is None
    assert queue.claim_data_lab(UUID(project)) is None
    assert run_once(queue, UUID(other), SAMPLE) == "idle"
    assert run_once(queue, UUID(project), SAMPLE) == "completed"
    assert run_once(queue, UUID(project), SAMPLE) == "idle"
    run, = client.get(f"/tasks/{task}/runs").json()
    assert run["worker_id"] == "local-tedoori-ohouse" and run["status"] == "completed"
    assert run["result"] == verify_brief(SAMPLE.read_bytes())[0]
    assert [event["status"] for event in client.get(f"/tasks/{task}/events").json()] == [
        "queued", "running", "completed",
    ]

    invalid = tmp_path / "bad.json"
    invalid.write_bytes(SAMPLE.read_bytes().replace(b'"section_x_mm": 2200', b'"section_x_mm": 2100'))
    failed = client.post(base, json=body).json()["id"]
    assert run_once(queue, UUID(project), invalid) == "failed"
    run, = client.get(f"/tasks/{failed}/runs").json()
    assert run["status"] == "failed" and "단면선" in run["error"]
    assert [event["status"] for event in client.get(f"/tasks/{failed}/events").json()] == [
        "queued", "running", "failed",
    ]
