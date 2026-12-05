import ctypes
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from threading import Event
from time import monotonic, sleep
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from app import queue as queue_module
from app.models import Run
from app.probe_lease import ProbeLease
from app.provider_probe import run_claimed_fixture, run_fixture
from app.queue import PostgresQueue
from app.worker_queue import Claim, LeaseExpired, QueueUnavailable


def child_is_running(pid):
    if os.name == "nt":
        from ctypes import wintypes as w

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.restype = w.HANDLE
        kernel.OpenProcess.argtypes = (w.DWORD, w.BOOL, w.DWORD)
        kernel.WaitForSingleObject.argtypes = (w.HANDLE, w.DWORD)
        kernel.WaitForSingleObject.restype = w.DWORD
        kernel.CloseHandle.argtypes = (w.HANDLE,)
        handle = kernel.OpenProcess(0x100000, False, pid)
        if not handle:
            assert ctypes.get_last_error() == 87
            return False
        try:
            status = kernel.WaitForSingleObject(handle, 0)
            assert status in (0, 258)
            return status == 258
        finally:
            kernel.CloseHandle(handle)
    try:
        state = (Path("/proc") / str(pid) / "stat").read_text().rsplit(")", 1)[1].split()[0]
    except FileNotFoundError:
        return False
    return state not in ("Z", "X")


@pytest.mark.parametrize(("scenario", "cancel"), (("descendant", True), ("parent-exits", False)))
def test_process_tree_dies_on_ownership_loss_and_on_normal_parent_exit(scenario, cancel, tmp_path):
    child = None

    def check():
        nonlocal child
        if child is None:
            for marker in tmp_path.glob("*/child.pid"):
                value = marker.read_text()
                if value:
                    child = int(value)
                    assert child_is_running(child)
        return not (cancel and child is not None)

    result = run_fixture("codex", scenario, workspace_root=tmp_path, timeout=5, still_owned=check)
    assert result.failure == ("stopped" if cancel else None)
    assert child is not None
    deadline = monotonic() + 2
    while child_is_running(child) and monotonic() < deadline:
        sleep(0.02)
    assert not child_is_running(child)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.skipif(os.name != "nt", reason="Requires a Windows Job Object")
def test_windows_job_assignment_failure_leaves_launcher_unreleased(monkeypatch, tmp_path):
    from app.windows_job import WindowsJob

    def denied(*_):
        raise OSError("test assignment failure")

    monkeypatch.setattr(WindowsJob, "attach", denied)
    result = run_fixture("codex", "descendant", workspace_root=tmp_path, timeout=1)
    assert result.failure == "containment_unavailable"
    assert list(tmp_path.iterdir()) == []


def test_local_watchdog_cannot_be_extended_by_a_stalled_heartbeat(tmp_path):
    gate = Event()
    renewal_started = Event()

    class DelayedQueue:
        attempts = 0

        def renew(self, claim):
            self.attempts += 1
            if self.attempts > 1:
                renewal_started.set()
                assert gate.wait(3)

        def is_cancelled(self, claim):
            return False

        def finish(self, claim, **outcome):
            pytest.fail("Cannot finish after local lease loss.")

    claim = Claim(uuid4(), uuid4(), {}, uuid4())
    lease = ProbeLease(DelayedQueue(), claim, duration=0.4, heartbeat=0.08, poll=0.03, retry=0.05)
    try:
        result = run_claimed_fixture(lease, "codex", "descendant", workspace_root=tmp_path)
        assert renewal_started.is_set()
        assert result.failure == "stopped"
        assert not lease.active()
    finally:
        gate.set()
    assert not lease.active()
    assert list(tmp_path.iterdir()) == []


def enqueue(client):
    project = client.post("/projects", json={"name": "Process supervision tests"}).json()["id"]
    return client.post(f"/projects/{project}/tasks", json={"title": "Synthetic attempt"}).json()["id"]


def test_postgres_heartbeat_outlasts_initial_deadline_until_verified_output(client, database, monkeypatch):
    monkeypatch.setattr(queue_module, "LEASE_DURATION", timedelta(seconds=0.9))
    sessions = database[0]
    task_id = enqueue(client)

    class FlakyQueue(PostgresQueue):
        attempts = 0

        def renew(self, claim):
            self.attempts += 1
            if self.attempts == 2:
                raise QueueUnavailable("Temporary outage.")
            return super().renew(claim)

    queue = FlakyQueue(sessions)
    claim = queue.claim("supervised-mock")
    result = run_claimed_fixture(ProbeLease(queue, claim, duration=0.9, heartbeat=0.18, retry=0.06), "codex", "slow")
    assert result.failure is None and queue.attempts >= 3
    run, = client.get(f"/tasks/{task_id}/runs").json()
    assert run["status"] == "completed"
    assert run["result"]["synthetic"] is True
    assert datetime.fromisoformat(run["finished_at"]) - datetime.fromisoformat(run["started_at"]) >= timedelta(seconds=0.9)


def test_exhausted_postgres_lease_never_commits_late_probe_output(client, database, monkeypatch):
    monkeypatch.setattr(queue_module, "LEASE_DURATION", timedelta(seconds=0.5))
    sessions = database[0]
    task_id = enqueue(client)

    class InterruptedQueue(PostgresQueue):
        initial = True

        def renew(self, claim):
            if self.initial:
                self.initial = False
                return super().renew(claim)
            raise QueueUnavailable("Simulated persistent outage.")

    queue = InterruptedQueue(sessions)
    claim = queue.claim("interrupted-mock")
    evidence = run_claimed_fixture(
        ProbeLease(queue, claim, duration=0.5, heartbeat=0.1, retry=0.04, poll=0.04), "claude", "descendant",
    )
    assert evidence.failure == "stopped"
    with sessions() as session:
        run = session.get(Run, claim.run_id)
        assert run.status == "running" and run.result is None
        deadline = run.lease_expires_at
        limit = monotonic() + 1
        while session.scalar(select(func.clock_timestamp())) < deadline:
            assert monotonic() < limit
            sleep(0.01)
    with pytest.raises(LeaseExpired):
        queue.finish(claim, result={"late": True})
    next_claim = queue.claim("recovery-mock")
    assert next_claim.task_id == claim.task_id and next_claim.run_id != claim.run_id
    assert [record["status"] for record in client.get(f"/tasks/{task_id}/events").json()] == [
        "queued", "running", "failed", "queued", "running",
    ]


def test_postgres_cancellation_stops_the_active_process_tree(client, database, tmp_path):
    task_id = enqueue(client)
    queue = PostgresQueue(database[0])
    claim = queue.claim("cancelled-probe")
    lease = ProbeLease(queue, claim, poll=0.05)
    with ThreadPoolExecutor(max_workers=1) as executor:
        pending = executor.submit(run_claimed_fixture, lease, "codex", "descendant",
                                  workspace_root=tmp_path, timeout=5)
        child = None
        deadline = monotonic() + 3
        while child is None and monotonic() < deadline:
            for marker in tmp_path.glob("*/child.pid"):
                value = marker.read_text()
                if value:
                    child = int(value)
            sleep(0.01)
        assert child is not None and child_is_running(child)
        assert client.post(f"/tasks/{task_id}/cancel").status_code == 200
        assert pending.result(timeout=2).failure == "stopped"
    deadline = monotonic() + 2
    while child_is_running(child) and monotonic() < deadline:
        sleep(0.02)
    assert not child_is_running(child)
    run, = client.get(f"/tasks/{task_id}/runs").json()
    assert run["status"] == "cancelled" and run["result"] is None
