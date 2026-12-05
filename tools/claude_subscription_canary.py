"""Run an explicitly approved, single local Claude Code subscription canary on Windows."""

import argparse
import json
import os
from pathlib import Path
from queue import Empty, Queue
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic

from app.provider_contract import OUTPUT_LIMIT, verify_output
from app.windows_job import WindowsJob

VERSION = "2.1.336 (Claude Code)"
MODEL = "claude-haiku-4-5"
AUTH = {"loggedIn": True, "authMethod": "claude.ai", "apiProvider": "firstParty", "subscriptionType": "pro"}
ISOLATION = ("--safe-mode", "--restricted")
GATED_LAUNCH = (
    "import subprocess, sys\n"
    "if sys.stdin.buffer.read(1) != b'1': sys.exit(125)\n"
    "sys.exit(subprocess.call(sys.argv[1:], stdin=subprocess.DEVNULL))\n"
)


def cli_environment() -> dict[str, str]:
    keys = ("SYSTEMROOT", "WINDIR", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "PROGRAMDATA",
            "PROGRAMFILES", "PROGRAMFILES(X86)", "TEMP", "TMP", "SYSTEMDRIVE", "HOMEDRIVE", "HOMEPATH")
    return {key: os.environ[key] for key in keys if key in os.environ} | {
        "CLAUDE_CODE_MAX_RETRIES": "0",
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
    }


def check_auth(binary: Path, workspace: str, env: dict[str, str]) -> bool:
    options = dict(cwd=workspace, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                   stderr=subprocess.DEVNULL, timeout=8, check=True)
    version = subprocess.run([binary, "--version"], **options).stdout.decode().strip()
    if version != VERSION:
        return False
    status = json.loads(subprocess.run([binary, *ISOLATION, "auth", "status"], **options).stdout)
    return isinstance(status, dict) and all(status.get(key) == value for key, value in AUTH.items())


def canary_command(binary: Path, nonce: str) -> list[str | Path]:
    result = json.dumps({"answer": "agent-lab-ok", "nonce": nonce})
    return [
        binary, *ISOLATION, "--print", "--output-format", "json",
        "--no-session-persistence", "--no-chrome", "--permission-prompts", "none",
        "--permission-mode", "dontAsk", "--tools", "", "--strict-mcp-config",
        "--mcp-config", '{"mcpServers":{}}', "--max-turns", "1", "--model", MODEL,
        "--system-prompt", "Return only the exact JSON object requested without Markdown. Do not use tools.",
        f"Return this JSON object: {result}",
    ]


def bounded_call(command: list[str | Path], workspace: str, env: dict[str, str], deadline: float):
    with subprocess.Popen(
        [sys.executable, "-I", "-c", GATED_LAUNCH, *command], cwd=workspace, env=env,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    ) as proc:
        with proc.stdin, proc.stdout:
            captured: Queue[bytes] = Queue(maxsize=1)
            reader = Thread(target=lambda: captured.put(proc.stdout.read(OUTPUT_LIMIT + 1)), daemon=True)
            job = None
            released = False
            try:
                job = WindowsJob()
                job.attach(proc.pid)
                reader.start()
                if deadline <= monotonic():
                    return b"", 1, "timeout"
                proc.stdin.write(b"1")
                proc.stdin.flush()
                released = True
                output = captured.get(timeout=max(0, deadline - monotonic()))
                if len(output) > OUTPUT_LIMIT:
                    return b"", 1, "output_limit"
                code = proc.wait(timeout=max(0, deadline - monotonic()))
                return output, code, None
            except (Empty, subprocess.TimeoutExpired):
                return b"", 1, "timeout"
            except OSError:
                return b"", 1, "process_error"
            finally:
                if job is not None:
                    job.close()
                if not released:
                    proc.kill()
                proc.wait()
                if reader.ident is not None:
                    reader.join()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--approved", action="store_true", help="Permit one synthetic model request.")
    args = parser.parse_args()
    if os.name != "nt" or not args.binary.is_absolute() or not args.binary.is_file():
        parser.error("A local Windows Claude executable is required.")

    record = {"failure": "subscription_not_authenticated", "turns": 0, "elapsed_ms": 0}
    with TemporaryDirectory(prefix="agent-lab-claude-") as workspace:
        env = cli_environment()
        try:
            authenticated = check_auth(args.binary, workspace, env)
        except (ValueError, OSError, subprocess.SubprocessError):
            authenticated = False
        if not args.approved:
            print(json.dumps({"local_subscription_verified": authenticated}))
            return int(not authenticated)
        if authenticated:
            started = monotonic()
            nonce = secrets.token_hex(16)
            try:
                output, code, failure = bounded_call(canary_command(args.binary, nonce), workspace, env, started + 45)
            except OSError:
                output, code, failure = b"", 1, "process_error"
            if failure is None:
                evidence = verify_output("claude", output, code, nonce, synthetic=False, claude_text_result=True)
                failure = evidence.failure
                if failure is None:
                    turns = json.loads(output).get("num_turns")
                    if type(turns) is int and turns == 1:
                        record["turns"] = turns
                    else:
                        failure = "unexpected_activity"
            record.update(failure=failure, elapsed_ms=round((monotonic() - started) * 1000))

    print(json.dumps(record))
    return int(record["failure"] is not None)


if __name__ == "__main__":
    raise SystemExit(main())
