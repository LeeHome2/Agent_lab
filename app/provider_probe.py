"""Run only the bundled synthetic CLI canary in a temporary working directory."""

import argparse
import json
import os
import signal
import subprocess
import sys
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from queue import Empty, Queue
from secrets import token_hex
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep
from typing import Literal

from app.probe_lease import ProbeLease
from app.provider_contract import OUTPUT_LIMIT, ProbeEvidence, Provider, verify_output
from app.worker_queue import LeaseExpired, RunCancelled

Fixture = Literal["success", "wrong-nonce", "delay", "oversized", "nonzero", "descendant", "parent-exits", "slow"]

# The trusted program cannot start its child before the supervisor releases the gate.
FIXTURE_PROGRAM = """
import json
import subprocess
import sys
from pathlib import Path
from time import sleep

if sys.stdin.buffer.read(1) != b"1":
    sys.exit(3)
provider, scenario, nonce = sys.argv[1:]
if scenario in ('descendant', 'parent-exits'):
    child = subprocess.Popen([sys.executable, '-I', '-c', 'from time import sleep; sleep(20)'],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    Path('child.pid').write_text(str(child.pid), encoding='ascii')
    if scenario == 'descendant':
        sleep(15)
if scenario == 'delay':
    sleep(10)
if scenario == 'slow':
    sleep(1.25)
if scenario == 'oversized':
    sys.stdout.write('x' * 100000)
    sys.exit(0)
if scenario == 'nonzero':
    sys.exit(2)
value = {'answer': 'agent-lab-ok', 'nonce': nonce if scenario != 'wrong-nonce' else 'wrong'}
if provider == 'codex':
    for event in (
        {'type': 'thread.started', 'thread_id': 'synthetic'},
        {'type': 'turn.started'},
        {'type': 'item.completed', 'item': {'type': 'agent_message', 'text': json.dumps(value)}},
        {'type': 'turn.completed'},
    ):
        print(json.dumps(event))
else:
    print(json.dumps({'type': 'result', 'subtype': 'success', 'is_error': False, 'structured_output': value}))
"""


def run_fixture(
    provider: Provider,
    scenario: Fixture = "success",
    *,
    workspace_root: Path | None = None,
    timeout: float = 5,
    still_owned: Callable[[], bool] = lambda: True,
) -> ProbeEvidence:
    nonce = token_hex(16)
    with TemporaryDirectory(prefix="agent-lab-probe-", dir=workspace_root) as workspace:
        environment = {name: os.environ[name] for name in ("SYSTEMROOT", "WINDIR") if name in os.environ}
        environment.update(HOME=workspace, USERPROFILE=workspace, TEMP=workspace, TMP=workspace)
        with subprocess.Popen(
            [sys.executable, "-I", "-c", FIXTURE_PROGRAM, provider, scenario, nonce],
            cwd=workspace, env=environment, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL,
            stdout=subprocess.PIPE, start_new_session=os.name != "nt",
        ) as process:
            assert process.stdout is not None and process.stdin is not None
            pipe = process.stdout
            captured: Queue[bytes] = Queue(maxsize=1)
            reader = Thread(target=lambda: captured.put(pipe.read(OUTPUT_LIMIT + 1)), daemon=True)
            job = None
            attached = False
            deadline = monotonic() + timeout
            output: bytes | None = None
            try:
                if os.name == "nt":
                    from app.windows_job import WindowsJob

                    try:
                        job = WindowsJob()
                        job.attach(process.pid)
                        attached = True
                    except OSError:
                        return ProbeEvidence(provider, "containment_unavailable", True)
                if not still_owned():
                    return ProbeEvidence(provider, "stopped", True)
                reader.start()
                process.stdin.write(b"1")
                process.stdin.close()
                while True:
                    if not still_owned():
                        return ProbeEvidence(provider, "stopped", True)
                    remaining = deadline - monotonic()
                    if remaining <= 0:
                        return ProbeEvidence(provider, "timeout", True)
                    interval = min(remaining, 0.05)
                    if reader.is_alive():
                        reader.join(interval)
                        continue
                    if output is None:
                        try:
                            output = captured.get_nowait()
                        except Empty:
                            return ProbeEvidence(provider, "process_error", True)
                        if len(output) > OUTPUT_LIMIT:
                            return ProbeEvidence(provider, "output_limit", True)
                    if os.name == "nt":
                        exit_code = process.poll()
                    else:
                        # Leave the leader unreaped until the process group has been closed.
                        status = os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
                        exit_code = None if status is None else (
                            status.si_status if status.si_code == os.CLD_EXITED else -status.si_status
                        )
                    if exit_code is None:
                        sleep(interval)
                        continue
                    if not still_owned():
                        return ProbeEvidence(provider, "stopped", True)
                    return verify_output(provider, output, exit_code, nonce, synthetic=True)
            finally:
                if not process.stdin.closed:
                    process.stdin.close()
                if os.name == "nt":
                    try:
                        if job is not None:
                            job.close()
                    finally:
                        if not attached:
                            process.kill()
                else:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                process.wait()
                if reader.ident is not None:
                    reader.join()


def run_claimed_fixture(
    lease: ProbeLease, provider: Provider, scenario: Fixture = "success", *,
    workspace_root: Path | None = None, timeout: float = 5, startup_timeout: float = 5,
) -> ProbeEvidence:
    with lease.supervised(startup_timeout=startup_timeout) as ready:
        if not ready:
            return ProbeEvidence(provider, "stopped", True)
        evidence = run_fixture(
            provider, scenario, workspace_root=workspace_root, timeout=timeout, still_owned=lease.active,
        )
        if not lease.active():
            return ProbeEvidence(provider, "stopped", True)
        try:
            if evidence.failure is None:
                result = asdict(evidence)
                if evidence.token_usage is None:
                    result.pop("token_usage")
                lease.queue.finish(lease.claim, result=result)
            else:
                lease.queue.finish(lease.claim, error=f"Synthetic provider probe: {evidence.failure}")
        except (LeaseExpired, RunCancelled):
            return ProbeEvidence(provider, "stopped", True)
        return evidence


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a synthetic provider contract canary.")
    parser.add_argument("provider", choices=("codex", "claude"))
    arguments = parser.parse_args()
    evidence = run_fixture(arguments.provider)
    print(json.dumps(asdict(evidence)))
    sys.exit(0 if evidence.failure is None else 1)


if __name__ == "__main__":
    main()
