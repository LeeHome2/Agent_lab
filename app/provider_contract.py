"""Normalize version-one CLI canary evidence without retaining provider output."""

import json
from dataclasses import dataclass
from typing import Literal

Provider = Literal["codex", "claude"]
Failure = Literal[
    "process_error", "containment_unavailable", "timeout", "stopped", "output_limit", "invalid_output",
    "provider_error", "unexpected_activity", "verification_failed",
    "incomplete_turn", "missing_final_message", "invalid_final_message", "inconsistent_final_message",
    "invalid_cli_envelope", "unexpected_turn_count",
]
OUTPUT_LIMIT = 64 * 1024


@dataclass(frozen=True)
class ProbeEvidence:
    provider: Provider
    failure: Failure | None
    synthetic: bool
    startup_warning_count: int = 0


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


def _codex(stdout: bytes) -> tuple[dict, int]:
    thread_started = started = completed = False
    message = None
    startup_warnings = 0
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
            if not isinstance(item, dict):
                raise ValueError("Unexpected item")
            if kind == "item.completed" and item.get("type") == "error":
                if not thread_started or started or not isinstance(item.get("message"), str):
                    raise ContractError("provider_error")
                # Codex emits startup warnings as completed error items before the turn.
                startup_warnings += 1
                continue
            if not started:
                raise ValueError("Unexpected item")
            if item.get("type") not in ("agent_message", "reasoning", "todo_list"):
                raise ContractError("unexpected_activity")
            if kind == "item.completed" and item.get("type") == "agent_message":
                message = item.get("text")
        elif kind == "thread.started" and not thread_started and not started:
            thread_started = True
        else:
            raise ValueError("Unexpected event")
    if not completed:
        raise ContractError("incomplete_turn")
    if not isinstance(message, str):
        raise ContractError("missing_final_message")
    try:
        return _object(message), startup_warnings
    except (ValueError, TypeError, RecursionError) as exc:
        raise ContractError("invalid_final_message") from exc


def claude_confirmation(nonce: str) -> str:
    return f"agent-lab-ok-{nonce}"


def _claude_result(stdout: bytes) -> dict:
    result = _object(stdout)
    if result.get("type") != "result":
        raise ValueError("Missing terminal result")
    if result.get("subtype") != "success" or result.get("is_error") is not False:
        raise ContractError("provider_error")
    if result.get("permission_denials"):
        raise ContractError("unexpected_activity")
    return result


def _verify_claude_text(stdout: bytes, nonce: str) -> None:
    try:
        result = _claude_result(stdout)
    except ContractError:
        raise
    except (ValueError, TypeError, RecursionError) as error:
        raise ContractError("invalid_cli_envelope") from error
    text = result.get("result")
    if text is None or (isinstance(text, str) and not text.strip()):
        raise ContractError("missing_final_message")
    if not isinstance(text, str):
        raise ContractError("invalid_final_message")
    if text.strip() != claude_confirmation(nonce):
        raise ContractError("verification_failed")
    turns = result.get("num_turns")
    if type(turns) is not int or turns != 1:
        raise ContractError("unexpected_turn_count")


def verify_output(
    provider: Provider, stdout: bytes, exit_code: int, expected_nonce: str, *, synthetic: bool,
    codex_final_message: bytes | None = None, claude_text_result: bool = False,
) -> ProbeEvidence:
    failure: Failure | None = None
    startup_warnings = 0
    if len(stdout) > OUTPUT_LIMIT or (
        codex_final_message is not None and len(codex_final_message) > OUTPUT_LIMIT
    ):
        failure = "output_limit"
    elif exit_code != 0:
        failure = "process_error"
    else:
        try:
            if provider == "claude" and claude_text_result:
                _verify_claude_text(stdout, expected_nonce)
                return ProbeEvidence(provider, None, synthetic)
            if provider == "codex":
                response, startup_warnings = _codex(stdout)
            else:
                response = _claude_result(stdout).get("structured_output")
            if provider == "codex" and codex_final_message is not None:
                try:
                    final_message = _object(codex_final_message)
                except (ValueError, TypeError, RecursionError) as exc:
                    raise ContractError("invalid_final_message") from exc
                if final_message != response:
                    raise ContractError("inconsistent_final_message")
            if response != {"answer": "agent-lab-ok", "nonce": expected_nonce}:
                failure = "verification_failed"
        except ContractError as error:
            failure = error.reason
        except (ValueError, TypeError, RecursionError):
            failure = "invalid_output"
    return ProbeEvidence(provider, failure, synthetic, startup_warnings)
