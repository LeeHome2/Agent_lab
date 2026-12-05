"""Process one queued Data Lab task for a single local project."""

import argparse
import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path
from time import monotonic
from uuid import UUID

from app.db import get_sessions
from app.probe_lease import ProbeLease
from app.queue import PostgresQueue
from app.worker_queue import LeaseExpired, RunCancelled

RUN_TIMEOUT = 60
BENCHMARK = "student-performance-math"
METRICS = ("median_mae", "median_rmse", "ridge_mae", "ridge_rmse")
FIXTURE_SHA256 = "e47f9ee225e1ee6e69b7564e6dac7123e80b8486677fe111f351964cef5dec80"
HASH_FIELDS = ("dataset_sha256", "split_sha256", "dependency_lock_sha256", "artifact_sha256")


def verify_receipt(stdout: bytes) -> dict:
    receipt = json.loads(stdout)
    if not isinstance(receipt, dict):
        raise ValueError("Expected an experiment receipt.")
    run_id = receipt["mlflow_run_id"]
    metrics = receipt["metrics"]
    if (
        not isinstance(run_id, str) or re.fullmatch(r"[0-9a-f]{32}", run_id) is None
        or not isinstance(metrics, dict) or set(metrics) != set(METRICS)
        or any(type(value) not in (int, float) or not math.isfinite(value) or value < 0 for value in metrics.values())
        or any(not isinstance(receipt[key], str) or re.fullmatch(r"[0-9a-f]{64}", receipt[key]) is None
               for key in HASH_FIELDS)
        or receipt["dataset_sha256"] != FIXTURE_SHA256
    ):
        raise ValueError("Experiment receipt did not pass verification.")
    return {
        "kind": "data_lab", "experiment": BENCHMARK, "mlflow_run_id": run_id,
        "artifact": "ridge.joblib", "metrics": metrics,
        **{key: receipt[key] for key in HASH_FIELDS},
    }


def run_experiment(source: Path, output: Path, run_id: UUID, lease: ProbeLease) -> tuple[dict | None, str | None]:
    command = [
        sys.executable, "-m", "data_lab.queued_experiment",
        "--csv", str(source), "--output", str(output), "--core-run-id", str(run_id),
    ]
    env = {
        key: value for key, value in os.environ.items()
        if key in {"SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR", "HOME", "USERPROFILE"}
    }
    env.update(MLFLOW_DISABLE_TELEMETRY="true", DO_NOT_TRACK="true", PYTHONDONTWRITEBYTECODE="1")
    deadline = monotonic() + RUN_TIMEOUT
    with subprocess.Popen(command, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL) as process:
        try:
            while lease.active():
                remaining = deadline - monotonic()
                if remaining <= 0:
                    return None, "Data Lab experiment timed out."
                try:
                    stdout, _ = process.communicate(timeout=min(0.25, remaining))
                except subprocess.TimeoutExpired:
                    continue
                if not lease.active():
                    return None, None
                if process.returncode == 2:
                    return None, "Data Lab dataset does not match the public benchmark."
                if process.returncode != 0:
                    return None, "Data Lab experiment failed."
                try:
                    return verify_receipt(stdout), None
                except (ValueError, TypeError, KeyError, OverflowError):
                    return None, "Data Lab experiment result failed verification."
            return None, None
        finally:
            if process.poll() is None:
                process.kill()
            process.communicate()


def run_once(queue: PostgresQueue, project: UUID, source: Path, output: Path) -> str:
    claim = queue.claim_data_lab(project)
    if claim is None:
        return "idle"
    lease = ProbeLease(queue, claim)
    with lease.supervised() as ready:
        if not ready:
            return "stopped"
        try:
            result, error = run_experiment(source, output, claim.run_id, lease)
        except OSError:
            result, error = None, "Data Lab experiment could not start."
        if not lease.active() or (result is None and error is None):
            return "stopped"
        try:
            queue.finish(claim, result=result, error=error)
        except (LeaseExpired, RunCancelled):
            return "stopped"
    return "failed" if error else "completed"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=UUID, required=True, help="Project UUID shown in the console.")
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not args.csv.is_file():
        parser.error("The operator must provide the public student-mat.csv.")
    state = run_once(PostgresQueue(get_sessions()), args.project, args.csv.resolve(), args.output.resolve())
    print(f"Data Lab worker: {state}")
    return int(state in {"failed", "stopped"})


if __name__ == "__main__":
    raise SystemExit(main())
