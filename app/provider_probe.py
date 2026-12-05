"""Run only the bundled synthetic CLI canary in a temporary working directory."""

import argparse
import json
import os
import subprocess
import sys
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from queue import Empty, Queue
from secrets import token_hex
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic
from typing import Literal

from app.provider_contract import OUTPUT_LIMIT, ProbeEvidence, Provider, verify_output

Fixture = Literal["success", "wrong-nonce", "delay", "oversized", "nonzero"]

# This program has no service integration, child processes, or user-supplied instructions.
FIXTURE_PROGRAM = """
import json
import sys
from time import sleep

provider, scenario, nonce = sys.argv[1:]
if scenario == 'delay':
    sleep(10)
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
            cwd=workspace, env=environment, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
        ) as process:
            assert process.stdout is not None
            pipe = process.stdout
            captured: Queue[bytes] = Queue(maxsize=1)
            reader = Thread(target=lambda: captured.put(pipe.read(OUTPUT_LIMIT + 1)), daemon=True)
            reader.start()
            deadline = monotonic() + timeout
            output: bytes | None = None
            try:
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
                    try:
                        exit_code = process.wait(timeout=interval)
                    except subprocess.TimeoutExpired:
                        continue
                    if not still_owned():
                        return ProbeEvidence(provider, "stopped", True)
                    return verify_output(provider, output, exit_code, nonce, synthetic=True)
            finally:
                if process.poll() is None:
                    process.kill()
                process.wait()
                reader.join()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a synthetic provider contract canary.")
    parser.add_argument("provider", choices=("codex", "claude"))
    arguments = parser.parse_args()
    evidence = run_fixture(arguments.provider)
    print(json.dumps(asdict(evidence)))
    sys.exit(0 if evidence.failure is None else 1)


if __name__ == "__main__":
    main()
