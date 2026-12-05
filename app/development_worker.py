"""Implement a scoped development plan and return a patch for human review."""

import argparse
import json
import os
import re
import socket
import subprocess
import sys
from pathlib import Path
from time import monotonic, sleep
from urllib.parse import urlsplit
from uuid import UUID

from app.development_contract import DevelopmentPlan, DevelopmentResult
from app.http_queue import HttpWorkerQueue
from app.probe_lease import ProbeLease
from app.provider_contract import verified_usage
from app.windows_job import WindowsJob
from app.worker_queue import LeaseExpired, QueueUnavailable, RunCancelled

TEKKEN_FILE = re.compile(r"(?:app/tekken_[a-z_]+|tests/test_tekken_[a-z_]+)\.py")
MODEL_TIMEOUT = 180
OUTPUT_LIMIT = 2_000_000
LAUNCH = (
    "import subprocess,sys; "
    "sys.stdin.buffer.read(1) == b'1' or sys.exit(2); "
    "stdin=open(sys.argv[1], 'rb') if sys.argv[1] else subprocess.DEVNULL; "
    "sys.exit(subprocess.call(sys.argv[2:], stdin=stdin))"
)


class DevelopmentError(RuntimeError):
    pass


class DevelopmentQueue(HttpWorkerQueue):
    worker_path = "/worker/development"

    def __init__(self, base_url: str, token: str):
        origin = urlsplit(base_url)
        if origin.hostname not in {"127.0.0.1", "::1", "localhost"} or origin.path not in {"", "/"}:
            raise ValueError("Development Worker requires a loopback Lab URL.")
        super().__init__(base_url, token)


def clean_env() -> dict[str, str]:
    excluded = {
        "OPENAI_API_KEY", "CODEX_API_KEY", "OPENAI_BASE_URL", "PYTHONPATH", "PYTHONHOME",
        # A standalone CLI starts its own sandbox instead of inheriting the desktop app's IPC.
        "CODEX_WINDOWS_REGISTERED_CORE", "CODEX_WINDOWS_SANDBOX_PACKAGE_FAMILY",
        "CODEX_APP_RUNTIME_CLI_PATH", "CODEX_APP_TOOLS_PIPE_PATH",
    }
    return {key: value for key, value in os.environ.items()
            if key.upper() not in excluded and not key.upper().endswith(("_TOKEN", "_SECRET", "_PASSWORD", "_API_KEY"))}


def command(args, *, cwd: Path | None = None, strip: bool = True) -> str:
    result = subprocess.run(args, cwd=cwd, env=clean_env(), capture_output=True, timeout=30)
    if result.returncode:
        raise DevelopmentError("A local Git or Docker setup command failed.")
    output = result.stdout.decode("utf-8", errors="replace")
    return output.strip() if strip else output


def supervised_command(args, cwd: Path, logs: Path, still_owned, timeout: float, stdin: Path | None = None) -> int:
    deadline = monotonic() + timeout
    job = WindowsJob()
    try:
        with logs.open("wb") as output, subprocess.Popen(
            [sys.executable, "-I", "-c", LAUNCH, "" if stdin is None else str(stdin), *args],
            cwd=cwd, env=clean_env(), stdin=subprocess.PIPE, stdout=output, stderr=subprocess.STDOUT,
        ) as child:
            try:
                job.attach(child.pid)
                if not still_owned():
                    raise RunCancelled("Development lease lost.")
                child.stdin.write(b"1")
                child.stdin.close()
                while child.poll() is None:
                    if not still_owned():
                        raise RunCancelled("Development lease lost.")
                    if monotonic() >= deadline or logs.stat().st_size > OUTPUT_LIMIT:
                        raise DevelopmentError("Development subprocess exceeded its time or output limit.")
                    sleep(.15)
                return child.returncode
            finally:
                if not child.stdin.closed:
                    child.stdin.close()
                job.close()
                child.wait(timeout=10)
    finally:
        job.close()


def changed_files(checkout: Path, base: str) -> list[str]:
    command(["git", "add", "-A", "--", "."], cwd=checkout)
    names = command(["git", "diff", "--cached", "--name-only", "--no-renames", "-z", base], cwd=checkout)
    files = names.rstrip("\0").split("\0") if names else []
    if len(files) > 40 or any(not TEKKEN_FILE.fullmatch(file) for file in files):
        raise DevelopmentError("The proposed patch changed files outside the Tekken pilot scope.")
    if files:
        # Reject symlinks, submodules and non-regular index entries before using the checkout in tests.
        entries = command(["git", "ls-files", "--stage", "--", *files], cwd=checkout)
        if any(line.split(" ", 1)[0] != "100644" for line in entries.splitlines()):
            raise DevelopmentError("The proposed patch contains a non-regular file or mode change.")
    return files


def model_usage(log: Path) -> dict[str, int] | None:
    with log.open(encoding="utf-8", errors="replace") as stream:
        for line in stream:
            try:
                event = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if isinstance(event, dict) and event.get("type") == "turn.completed":
                return verified_usage(event.get("usage"))
    return None


class Developer:
    def __init__(self, repository: Path, output: Path, codex: str, test_image: str):
        self.repository = repository.resolve(strict=True)
        self.output = output.resolve()
        self.codex = codex
        self.test_image = test_image
        if self.output.is_relative_to(self.repository) or self.repository.is_relative_to(self.output):
            raise ValueError("Use an artifact directory separate from the source repository.")

    def run(self, run_id: UUID, plan: DevelopmentPlan, still_owned) -> dict:
        auth = subprocess.run([self.codex, "login", "status"], cwd=self.repository, env=clean_env(),
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=20)
        if auth.returncode or "logged in using chatgpt" not in auth.stdout.decode("utf-8", errors="replace").lower():
            raise DevelopmentError("A local ChatGPT subscription sign-in is required.")
        command(["docker", "image", "inspect", "--format", "{{.Id}}", self.test_image])
        base = command(["git", "rev-parse", "HEAD"], cwd=self.repository)
        run_dir = self.output / str(run_id)
        run_dir.mkdir(parents=True, exist_ok=False)
        checkout = run_dir / "checkout"
        command(["git", "-c", "core.autocrlf=false", "clone", "--no-local", "--no-checkout",
                 str(self.repository), str(checkout)])
        command(["git", "remote", "remove", "origin"], cwd=checkout)
        command(["git", "config", "core.autocrlf", "false"], cwd=checkout)
        command(["git", "checkout", "--detach", base], cwd=checkout)
        prompt = run_dir / "plan.txt"
        prompt.write_text(
            "Implement the owner's development plan as a small reviewable patch. "
            "Read the repository instructions. Change only app/tekken_*.py or tests/test_tekken_*.py. "
            "Do not use network, credentials, external executables for game capture, OBS, "
            "YouTube or deployments. Leave changes uncommitted. "
            "The surrounding Worker will independently run the offline Tekken pytest suite. "
            "Summarize the changes briefly after editing.\n\nOwner's plan:\n" + plan.plan,
            encoding="utf-8",
        )
        summary = run_dir / "summary.txt"
        args = [self.codex, "-a", "never", "exec", "--ignore-user-config", "--ephemeral",
                "--sandbox", "workspace-write", "-c", "sandbox_workspace_write.network_access=false",
                "-c", 'windows.sandbox="unelevated"', "--color", "never", "--json",
                "--output-last-message", str(summary), "-"]
        model_log = run_dir / "codex.log"
        if supervised_command(args, checkout, model_log, still_owned, MODEL_TIMEOUT, prompt):
            raise DevelopmentError("Codex did not finish the implementation. See the local run log.")
        files = changed_files(checkout, base)
        patch = command(["git", "diff", "--cached", "--no-ext-diff", "--no-textconv", "--binary", base],
                        cwd=checkout, strip=False)
        if len(patch) > 180_000:
            raise DevelopmentError("The proposed patch is too large for console review.")
        (run_dir / "review.patch").write_text(patch, encoding="utf-8", newline="")
        report = run_dir / "tests.log"
        container = "lab-dev-check-" + run_id.hex
        test = ["docker", "run", "--rm", "--name", container, "--pull", "never",
                "--network", "none", "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                "--memory", "768m", "--cpus", "2", "--pids-limit", "64",
                "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m", "--mount",
                f"type=bind,source={checkout},target=/candidate,readonly", "--workdir", "/candidate",
                "-e", "PYTHONDONTWRITEBYTECODE=1", self.test_image,
                "python", "-I", "-B", "-c",
                "import sys,pytest;sys.path.insert(0,'/candidate');"
                "sys.exit(pytest.main(['--noconftest','-p','no:cacheprovider','-q','tests/test_tekken_capture.py']))"]
        try:
            checks_passed = supervised_command(test, checkout, report, still_owned, 60) == 0
        finally:
            subprocess.run(["docker", "rm", "-f", container], env=clean_env(), capture_output=True, timeout=15)
        return DevelopmentResult(
            base_commit=base, executor="codex_subscription", patch=patch, files=files,
            summary=summary.read_text(encoding="utf-8", errors="replace")[:4000] if summary.exists() else "",
            check_output=report.read_text(encoding="utf-8", errors="replace")[-8000:],
            checks_passed=checks_passed, token_usage=model_usage(model_log),
        ).receipt()


def process_next(queue: DevelopmentQueue, developer: Developer, worker_id: str) -> str:
    claim = queue.claim(worker_id)
    if claim is None:
        return "idle"
    lease = ProbeLease(queue, claim)
    with lease.supervised() as ready:
        if not ready:
            return "stopped"
        result, error = None, None
        try:
            result = developer.run(claim.run_id, DevelopmentPlan.model_validate(claim.payload), lease.active)
        except (LeaseExpired, RunCancelled):
            return "stopped"
        except DevelopmentError as exc:
            error = str(exc)
        except (OSError, ValueError, subprocess.SubprocessError):
            error = "Development subprocess or checkout failed. Inspect local logs."
        if not lease.active():
            return "stopped"
        try:
            queue.finish(claim, result=result, error=error)
        except (LeaseExpired, RunCancelled):
            return "stopped"
    return "failed" if error else "review_ready"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lab", default="http://127.0.0.1:18009")
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--codex", default="codex")
    parser.add_argument("--test-image", default="agent-lab-tekken:local")
    parser.add_argument("--watch", action="store_true")
    args = parser.parse_args()
    token = os.environ.get("DEVELOPMENT_WORKER_TOKEN")
    if os.name != "nt" or not token:
        parser.error("Use Windows and set DEVELOPMENT_WORKER_TOKEN.")
    queue = DevelopmentQueue(args.lab, token)
    developer = Developer(args.repo, args.output, args.codex, args.test_image)
    worker_id = f"{socket.gethostname()}:{os.getpid()}"
    try:
        while True:
            try:
                result = process_next(queue, developer, worker_id)
            except QueueUnavailable:
                result = "queue_unavailable"
            if result != "idle" or not args.watch:
                print("Development Worker: " + result, flush=True)
            if not args.watch:
                return int(result not in {"idle", "review_ready"})
            sleep(2)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
