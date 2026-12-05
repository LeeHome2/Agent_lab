import json
import sys

import pytest

from data_lab import queue_worker


def receipt():
    return {
        "mlflow_run_id": "1" * 32,
        "dataset_sha256": queue_worker.FIXTURE_SHA256,
        "split_sha256": "2" * 64,
        "dependency_lock_sha256": "3" * 64,
        "artifact_sha256": "4" * 64,
        "metrics": {key: 3.25 for key in queue_worker.METRICS},
    }


def test_receipt_stores_only_verified_fields():
    source = receipt() | {"raw_output": "private", "artifact": "/private/path"}
    result = queue_worker.verify_receipt(json.dumps(source).encode())
    assert result == receipt() | {
        "kind": "data_lab", "experiment": "student-performance-math", "artifact": "ridge.joblib",
    }


@pytest.mark.parametrize("replacement", (
    {"mlflow_run_id": "external/url"}, {"artifact_sha256": "bad"},
    {"dataset_sha256": "9" * 64}, {"metrics": {"ridge_mae": float("nan")}},
    {"metrics": {**receipt()["metrics"], "ridge_mae": True}},
    {"metrics": {**receipt()["metrics"], "ridge_mae": float("inf")}},
))
def test_invalid_receipts_are_rejected(replacement):
    with pytest.raises(ValueError):
        queue_worker.verify_receipt(json.dumps(receipt() | replacement).encode())


def test_worker_times_out_and_kills_experiment(monkeypatch, tmp_path):
    original = queue_worker.subprocess.Popen
    processes = []

    def slow_experiment(_command, **options):
        process = original([sys.executable, "-c", "import time; time.sleep(20)"], **options)
        processes.append(process)
        return process

    class Lease:
        def active(self):
            return True

    monkeypatch.setattr(queue_worker.subprocess, "Popen", slow_experiment)
    monkeypatch.setattr(queue_worker, "RUN_TIMEOUT", 0.2)
    result, error = queue_worker.run_experiment(tmp_path / "input.csv", tmp_path, None, Lease())
    assert result is None and "timed out" in error
    assert processes[0].poll() is not None
