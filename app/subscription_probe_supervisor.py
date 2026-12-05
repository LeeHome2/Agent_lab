"""Keep an approved local subscription canary claim open for its isolated runner."""

import argparse
import json
from queue import Empty, Queue
import sys
from threading import Thread
from time import monotonic
from uuid import UUID

from app.db import get_sessions
from app.probe_lease import ProbeLease
from app.provider_contract import verified_usage
from app.queue import PostgresQueue
from app.worker_queue import LeaseExpired, RunCancelled

MAX_RECEIPT_BYTES = 4096
SAFE_FAILURES = {
    "unverified_request_policy", "subscription_not_authenticated", "request_policy", "missing_final_message",
    "output_limit", "invalid_output", "provider_error", "unexpected_activity",
    "verification_failed", "incomplete_turn", "invalid_final_message",
    "inconsistent_final_message", "process_error", "timeout",
    "invalid_cli_envelope", "unexpected_turn_count",
}


def parse_receipt(line: str) -> tuple[dict | None, str | None]:
    try:
        record = json.loads(line)
        if not isinstance(record, dict) or len(line) > MAX_RECEIPT_BYTES:
            return None, "process_error"
        failure = record["failure"]
        if failure is not None:
            return None, failure if isinstance(failure, str) and failure in SAFE_FAILURES else "process_error"
        counts = record["requests"]
        warning_count = record["startup_warning_count"]
        if (
            record["model"] != "gpt-6.2-sol"
            or type(warning_count) is not int or not 0 <= warning_count <= 100
            or type(counts["inference_admitted"]) is not int or counts["inference_admitted"] != 1
            or type(counts["startup_allowed"]) is not int or not 0 <= counts["startup_allowed"] <= 16
            or counts["inference_blocked"] != 0 or counts["startup_limit"] != 0
        ):
            return None, "verification_failed"
    except (ValueError, TypeError, KeyError):
        return None, "process_error"
    usage = verified_usage(record.get("token_usage"))
    return {
        "provider": "codex", "authentication": "chatgpt_subscription", "synthetic_input": True,
        "model": "gpt-6.2-sol", "verified_turns": 1, "inference_admitted": 1,
        "startup_requests": counts["startup_allowed"], "startup_warning_count": warning_count,
        **({"token_usage": usage} if usage is not None else {}),
    }, None


def parse_claude_receipt(line: str) -> tuple[dict | None, str | None]:
    try:
        record = json.loads(line)
        if not isinstance(record, dict) or len(line) > MAX_RECEIPT_BYTES:
            return None, "process_error"
        failure = record["failure"]
        if failure is not None:
            return None, failure if isinstance(failure, str) and failure in SAFE_FAILURES else "process_error"
        turns, elapsed = record["turns"], record["elapsed_ms"]
        if type(turns) is not int or turns != 1 or type(elapsed) is not int or not 0 < elapsed <= 45_000:
            return None, "verification_failed"
    except (ValueError, TypeError, KeyError):
        return None, "process_error"
    usage = verified_usage(record.get("token_usage"))
    return {
        "provider": "claude", "authentication": "claude_pro_subscription", "synthetic_input": True,
        "model": "claude-haiku-4-5", "verified_turns": turns, "elapsed_ms": elapsed,
        "retry_budget": 0,
        **({"token_usage": usage} if usage is not None else {}),
    }, None


def report(state: str) -> None:
    print(json.dumps({"state": state}), flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=UUID, required=True)
    parser.add_argument("--approved-task", type=UUID, required=True)
    parser.add_argument("--provider", choices=("codex", "claude"), default="codex")
    args = parser.parse_args()
    verify_receipt = parse_claude_receipt if args.provider == "claude" else parse_receipt

    queue = PostgresQueue(get_sessions())
    claim = queue.claim_subscription_probe(args.project, args.approved_task)
    if claim is None:
        report("not_claimed")
        return 1
    incoming = Queue(maxsize=1)
    Thread(target=lambda: incoming.put(sys.stdin.readline(MAX_RECEIPT_BYTES + 1)), daemon=True).start()
    lease = ProbeLease(queue, claim)
    with lease.supervised() as ready:
        if not ready:
            report("stopped")
            return 1
        report("running")
        deadline = monotonic() + 45
        result, error = None, "timeout"
        while lease.active() and monotonic() < deadline:
            try:
                result, error = verify_receipt(incoming.get(timeout=min(.2, max(0, deadline - monotonic()))))
                break
            except Empty:
                continue
        if not lease.active():
            report("stopped")
            return 1
        try:
            queue.finish(claim, result=result, error=None if error is None else "Subscription canary: " + error)
        except (LeaseExpired, RunCancelled):
            report("stopped")
            return 1
    report("completed" if error is None else "failed")
    return int(error is not None)


if __name__ == "__main__":
    raise SystemExit(main())
