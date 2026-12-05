"""Normalize version-one CLI canary evidence without retaining provider output."""

import json
from dataclasses import dataclass
from typing import Literal

Provider = Literal["codex", "claude"]
Failure = Literal[
    "process_error", "timeout", "stopped", "output_limit", "invalid_output",
    "provider_error", "unexpected_activity", "verification_failed",
]
OUTPUT_LIMIT = 64 * 1024


@dataclass(frozen=True)
class ProbeEvidence:
    provider: Provider
    failure: Failure | None
    synthetic: bool


class ContractError(ValueError):
    def __init__(self, reason: Failure):
        super().__init__(reason)
        self.reason = reason


def _unique_fields(fields):
    result = {}
    for key, value in fields:
        if key in result:
            raise ValueError("Duplicate JSON field")
        result[key] = value
    return result


def _object(value: str | bytes) -> dict:
    data = json.loads(value, object_pairs_hook=_unique_fields)
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object")
    return data


def _codex(stdout: bytes):
    started = completed = False
    message = None
    for line in stdout.splitlines():
        event = _object(line)
        kind = event.get("type")
        if kind in ("error", "turn.failed"):
            raise ContractError("provider_error")
        if completed or (kind == "turn.started" and started):
            raise ValueError("Expected one complete turn")
        if kind == "turn.started":
            started = True
        elif kind == "turn.completed":
            if not started:
                raise ValueError("Turn never started")
            completed = True
        elif kind in ("item.started", "item.updated", "item.completed"):
            item = event.get("item")
            if not started or not isinstance(item, dict):
                raise ValueError("Unexpected item")
            if item.get("type") not in ("agent_message", "reasoning", "todo_list"):
                raise ContractError("unexpected_activity")
            if kind == "item.completed" and item.get("type") == "agent_message":
                message = item.get("text")
        elif kind != "thread.started" or started:
            raise ValueError("Unexpected event")
    if not completed or not isinstance(message, str):
        raise ValueError("Missing terminal message")
    return _object(message)


def _claude(stdout: bytes):
    result = _object(stdout)
    if result.get("type") != "result":
        raise ValueError("Missing terminal result")
    if result.get("subtype") != "success" or result.get("is_error") is not False:
        raise ContractError("provider_error")
    if result.get("permission_denials"):
        raise ContractError("unexpected_activity")
    return result.get("structured_output")


def verify_output(
    provider: Provider, stdout: bytes, exit_code: int, expected_nonce: str, *, synthetic: bool,
) -> ProbeEvidence:
    failure: Failure | None = None
    if len(stdout) > OUTPUT_LIMIT:
        failure = "output_limit"
    elif exit_code != 0:
        failure = "process_error"
    else:
        try:
            response = _codex(stdout) if provider == "codex" else _claude(stdout)
            if response != {"answer": "agent-lab-ok", "nonce": expected_nonce}:
                failure = "verification_failed"
        except ContractError as error:
            failure = error.reason
        except (ValueError, TypeError, RecursionError):
            failure = "invalid_output"
    return ProbeEvidence(provider, failure, synthetic)
