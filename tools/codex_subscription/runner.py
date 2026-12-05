"""One authorized Codex turn inside a disposable, isolated Linux runner."""

import argparse
import ipaddress
import json
import os
from pathlib import Path
from queue import Empty, Queue
from secrets import token_hex
import signal
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic
from urllib.parse import urlsplit
from uuid import UUID

from app.provider_contract import OUTPUT_LIMIT, verify_output

MODEL = "gpt-6.2-sol"
PROVIDER = (
    'model_providers.agentlab={name="Agent Lab",base_url="https://chatgpt.com/backend-api/codex",'
    'requires_openai_auth=true,wire_api="responses",request_max_retries=0,'
    'stream_max_retries=0,supports_websockets=false}'
)
POLICY_VERSION = b"agent-lab-subscription-policy-v1"
AUDIT_EVENTS = {
    "startup_allowed", "startup_limit", "inference_admitted", "inference_blocked", "other_blocked",
}


def private_proxy(value: str) -> str:
    try:
        url = urlsplit(value)
        address = ipaddress.IPv4Address(url.hostname or "")
        private_ranges = ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
        if (
            url.scheme == "http" and url.port and not url.path and not url.query and not url.fragment
            and not url.username and url.password is None and any(
                address in ipaddress.IPv4Network(cidr) for cidr in private_ranges
            )
        ):
            return value
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("Use the isolated network's private IPv4 relay.")


def audit_counts(path: Path) -> dict:
    with path.open("rb") as file:
        lines = file.read(4097)
    if len(lines) > 4096:
        raise ValueError("Request audit exceeded its size limit.")
    events = lines.decode("ascii").splitlines()
    if any(event not in AUDIT_EVENTS for event in events):
        raise ValueError("Unrecognized request audit record.")
    return {event: events.count(event) for event in sorted(AUDIT_EVENTS)}


def capture(process: subprocess.Popen, deadline: float) -> tuple[int, bytes]:
    output = Queue(maxsize=1)
    reader = Thread(target=lambda: output.put(process.stdout.read(OUTPUT_LIMIT + 1)), daemon=True)
    reader.start()
    try:
        data = output.get(timeout=max(0, deadline - monotonic()))
        if len(data) > OUTPUT_LIMIT:
            return -1, data
        return process.wait(timeout=max(0, deadline - monotonic())), data
    except Empty as error:
        raise TimeoutError from error
    finally:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait()
        reader.join()


def accepts_request_policy(codex: Path) -> bool:
    try:
        result = subprocess.run(
            [str(codex), "--agent-lab-policy-version"], env={"PATH": "/usr/bin:/bin"},
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=3,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0 and result.stdout.strip() == POLICY_VERSION


def has_subscription_login(codex: Path, auth_home: Path) -> bool:
    try:
        status = subprocess.run(
            [str(codex), "-c", 'forced_login_method="chatgpt"',
             "-c", 'cli_auth_credentials_store="file"', "login", "status"],
            env={"PATH": "/usr/bin:/bin", "HOME": str(auth_home.parent), "CODEX_HOME": str(auth_home)},
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return status.returncode == 0 and b"logged in using chatgpt" in status.stdout.lower()


def run(codex: Path, auth_home: Path, relay: str, task_id: UUID) -> dict:
    if not accepts_request_policy(codex):
        return {"failure": "unverified_request_policy"}
    if not has_subscription_login(codex, auth_home):
        return {"failure": "subscription_not_authenticated"}
    deadline = monotonic() + 45
    root = auth_home.parent
    # A Task cannot be replayed in this runner, even if the first outcome was ambiguous.
    (root / f"task-{task_id}.started").touch(mode=0o600, exist_ok=False)
    with TemporaryDirectory(prefix="codex-canary-", dir=root) as scratch:
        workspace = Path(scratch)
        audit_path = workspace / "requests"
        audit_path.touch(mode=0o600)
        environment = {
            "PATH": "/usr/bin:/bin", "HOME": str(root), "CODEX_HOME": str(auth_home),
            "TMPDIR": str(workspace), "HTTP_PROXY": relay, "HTTPS_PROXY": relay,
            "AGENT_LAB_CODEX_ONE_SHOT": "1", "AGENT_LAB_CODEX_AUDIT_DIR": str(workspace),
        }
        nonce = token_hex(16)
        challenge = {"answer": "agent-lab-ok", "nonce": nonce}
        schema = workspace / "schema.json"
        schema.write_text(json.dumps({
            "type": "object", "additionalProperties": False, "required": list(challenge),
            "properties": {field: {"type": "string"} for field in challenge},
        }), encoding="utf-8")
        final_path = workspace / "final.json"
        command = [
            str(codex), "exec", "--ignore-user-config", "--ignore-rules", "--skip-git-repo-check",
            "--ephemeral", "--json", "--color", "never",
            "--disable", "shell_tool", "--disable", "apps", "--disable", "plugins",
            "--disable", "skill_search", "--disable", "skill_mcp_dependency_install",
            "-s", "read-only", "-C", str(workspace), "-c", 'web_search="disabled"',
            "-c", 'approval_policy="never"', "-c", 'cli_auth_credentials_store="file"',
            "-c", 'forced_login_method="chatgpt"', "-c", 'model_provider="agentlab"',
            "-c", PROVIDER, "-m", MODEL, "--output-schema", str(schema), "-o", str(final_path),
            "Return exactly this JSON object. Do not use tools. " + json.dumps(challenge),
        ]
        with subprocess.Popen(
            command, cwd=workspace, env=environment, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True,
        ) as process:
            try:
                exit_code, output = capture(process, deadline)
            except (TimeoutError, subprocess.TimeoutExpired):
                return {"failure": "timeout", "requests": audit_counts(audit_path)}
        counts = audit_counts(audit_path)
        if counts["inference_admitted"] != 1 or counts["inference_blocked"] or counts["startup_limit"]:
            return {"failure": "request_policy", "requests": counts}
        if not final_path.is_file() and exit_code == 0:
            return {"failure": "missing_final_message", "requests": counts}
        final = None
        if final_path.is_file():
            with final_path.open("rb") as file:
                final = file.read(OUTPUT_LIMIT + 1)
        evidence = verify_output("codex", output, exit_code, nonce, synthetic=False, codex_final_message=final)
        return {"failure": evidence.failure, "model": MODEL, "requests": counts,
                "startup_warning_count": evidence.startup_warning_count, "token_usage": evidence.token_usage}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", type=Path, required=True, help="Pinned, locally built Agent Lab Codex binary.")
    parser.add_argument("--auth-home", type=Path, required=True, help="Temporary Codex home in the isolated runner.")
    parser.add_argument("--proxy", type=private_proxy, required=True)
    parser.add_argument("--approved-task", type=UUID, required=True)
    args = parser.parse_args()
    if os.name != "posix" or not args.codex.is_absolute() or not args.auth_home.is_absolute():
        parser.error("Use absolute paths in the isolated Linux runner.")
    os.umask(0o077)
    result = run(args.codex, args.auth_home, args.proxy, args.approved_task)
    print(json.dumps(result, sort_keys=True))
    return int(result["failure"] is not None)


if __name__ == "__main__":
    raise SystemExit(main())
