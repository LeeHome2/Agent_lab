"""Bridge one operator-approved Task to the isolated Codex container."""

import argparse
import base64
import json
from pathlib import Path
from queue import Empty, Queue
import re
import subprocess
from threading import Thread
from time import monotonic
from uuid import UUID

RECEIPT_LIMIT = 4096
REQUEST_COUNTERS = ("startup_allowed", "startup_limit", "inference_admitted", "inference_blocked", "other_blocked")
RUNNER_SOURCE = Path(__file__).with_name("runner.py")


def receive(pipe, messages: Queue) -> None:
    try:
        line = pipe.readline(RECEIPT_LIMIT + 1)
        record = json.loads(line) if len(line) <= RECEIPT_LIMIT else None
        messages.put(record if isinstance(record, dict) else None)
    except (OSError, ValueError):
        messages.put(None)


def validate_container(container: str) -> None:
    if not re.fullmatch(r"lab7-subscription-[0-9a-f]{10}-cli", container):
        raise ValueError("Expected a disposable Agent Lab subscription container.")
    state = subprocess.check_output([
        "docker", "inspect", "--type", "container", "--format",
        '{{index .Config.Labels "org.agentlab.subscription-canary"}}|{{.State.Running}}'
        '|{{.HostConfig.ReadonlyRootfs}}|{{.HostConfig.Privileged}}'
        '|{{len .NetworkSettings.Networks}}|{{len .HostConfig.PortBindings}}|'
        '{{range .Mounts}}{{if ne .Type "tmpfs"}}external{{end}}{{end}}',
        container,
    ], text=True, timeout=5).strip()
    if state != "true|true|true|false|1|0|":
        raise ValueError("Container is outside the isolated subscription runner configuration.")
    network = container.removesuffix("-cli") + "-isolated"
    attached = subprocess.check_output([
        "docker", "inspect", "--format", "{{range $name, $net := .NetworkSettings.Networks}}{{$name}}{{end}}",
        container,
    ], text=True, timeout=5).strip()
    if attached != network:
        raise ValueError("The container is attached to the wrong network.")
    mode = subprocess.check_output([
        "docker", "network", "inspect", "--format",
        '{{.Internal}}|{{index .Options "com.docker.network.bridge.gateway_mode_ipv4"}}', network,
    ], text=True, timeout=5).strip()
    if mode != "true|isolated":
        raise ValueError("The provider network must use an isolated internal bridge.")


def run_once(args) -> dict:
    validate_container(args.container)
    compose = ["docker", "compose", "-p", args.compose_project]
    for path in args.compose_file:
        compose.extend(("-f", str(path)))
    db_command = compose + [
        "exec", "-T", "api", "python", "-m", "app.subscription_probe_supervisor",
        "--project", str(args.project), "--approved-task", str(args.approved_task),
    ]
    runner = base64.b64encode(RUNNER_SOURCE.read_bytes()).decode("ascii")
    worker_command = [
        "docker", "exec", args.container, "python", "-c",
        f"import base64; exec(base64.b64decode('{runner}'))",
        "--codex", "/usr/local/bin/codex-agent-lab", "--auth-home", "/work/codex",
        "--proxy", args.proxy, "--approved-task", str(args.approved_task),
    ]
    with subprocess.Popen(
        db_command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        text=True, encoding="utf-8",
    ) as coordinator:
        states = Queue()
        Thread(target=receive, args=(coordinator.stdout, states), daemon=True).start()
        try:
            start = states.get(timeout=8)
        except Empty:
            return {"state": "not_claimed"}
        if not start or start.get("state") != "running":
            return {"state": "not_claimed"}

        deadline = monotonic() + 45
        Thread(target=receive, args=(coordinator.stdout, states), daemon=True).start()
        outcome = {"failure": "timeout"}
        pipe = None
        try:
            pipe = subprocess.Popen(worker_command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL, text=True, encoding="utf-8")
            results = Queue()
            Thread(target=receive, args=(pipe.stdout, results), daemon=True).start()
            while monotonic() < deadline:
                if not states.empty() or coordinator.poll() is not None:
                    outcome = {"failure": "process_error"}
                    break
                try:
                    outcome = results.get(timeout=min(.1, max(0, deadline - monotonic()))) or {
                        "failure": "process_error"
                    }
                    break
                except Empty:
                    pass
        except OSError:
            outcome = {"failure": "process_error"}
        finally:
            if pipe is not None and pipe.poll() is None:
                try:
                    pipe.wait(timeout=.5)
                except subprocess.TimeoutExpired:
                    # Terminate only the pinned disposable container, never the Compose stack.
                    subprocess.run(["docker", "kill", args.container], timeout=5, capture_output=True)
                    pipe.wait(timeout=3)

        if not states.empty() or coordinator.poll() is not None:
            return {"state": "stopped"}
        coordinator.stdin.write(json.dumps(outcome) + "\n")
        coordinator.stdin.flush()
        coordinator.stdin.close()
        try:
            end = states.get(timeout=5)
        except Empty:
            return {"state": "stopped"}
        counters = outcome.get("requests")
        if not isinstance(counters, dict):
            counters = {}
        counts = {
            key: value for key, value in counters.items()
            if key in REQUEST_COUNTERS and type(value) is int and 0 <= value <= RECEIPT_LIMIT
        }
        state = end.get("state", "stopped") if end else "stopped"
        return {"state": state, "requests": counts}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compose-project", required=True)
    parser.add_argument("--compose-file", type=Path, action="append", default=[])
    parser.add_argument("--project", type=UUID, required=True)
    parser.add_argument("--approved-task", type=UUID, required=True)
    parser.add_argument("--container", required=True)
    parser.add_argument("--proxy", required=True)
    args = parser.parse_args()
    result = run_once(args)
    print(json.dumps(result, sort_keys=True))
    return int(result["state"] != "completed")


if __name__ == "__main__":
    raise SystemExit(main())
