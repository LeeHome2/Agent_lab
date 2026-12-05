import json

import pytest

from app.provider_contract import verify_output
from app.provider_probe import run_fixture


@pytest.mark.parametrize("provider", ("codex", "claude"))
def test_synthetic_probe_in_disposable_workspace(provider, tmp_path):
    result = run_fixture(provider, workspace_root=tmp_path)
    assert result.provider == provider and result.failure is None and result.synthetic
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(("scenario", "reason"), (
    ("wrong-nonce", "verification_failed"),
    ("nonzero", "process_error"),
    ("oversized", "output_limit"),
    ("delay", "timeout"),
))
def test_bounded_probe_reports_known_failure_without_raw_output(scenario, reason, tmp_path):
    timeout = 0.15 if scenario == "delay" else 5
    assert run_fixture("codex", scenario, timeout=timeout, workspace_root=tmp_path).failure == reason
    assert list(tmp_path.iterdir()) == []


def test_probe_stops_when_supervisor_loses_ownership(tmp_path):
    observations = iter((True, False))
    result = run_fixture("claude", "delay", workspace_root=tmp_path, still_owned=lambda: next(observations))
    assert result.failure == "stopped"
    assert list(tmp_path.iterdir()) == []


def codex_output(*events):
    return ("\n".join(json.dumps(event) for event in events) + "\n").encode()


def test_zero_exit_without_terminal_provider_result_fails():
    partial = codex_output(
        {"type": "turn.started"},
        {"type": "item.completed", "item": {
            "type": "agent_message", "text": '{"answer":"agent-lab-ok","nonce":"match"}',
        }},
    )
    assert verify_output("codex", partial, 0, "match", synthetic=True).failure == "incomplete_turn"
    child = {"type": "result", "subtype": "success", "is_error": False, "result": "raw-private-output"}
    assert verify_output("claude", json.dumps(child).encode(), 0, "match", synthetic=True).failure == "verification_failed"


def test_distinguishes_completed_turn_with_missing_or_malformed_message():
    start = {"type": "turn.started"}
    complete = {"type": "turn.completed"}
    malformed = {"type": "item.completed", "item": {"type": "agent_message", "text": "private plain text"}}
    missing = verify_output("codex", codex_output(start, complete), 0, "match", synthetic=True)
    invalid = verify_output("codex", codex_output(start, malformed, complete), 0, "match", synthetic=True)
    assert missing.failure == "missing_final_message"
    assert invalid.failure == "invalid_final_message"
    assert "private plain text" not in repr(invalid)


def test_codex_last_message_file_must_match_terminal_jsonl_item():
    message = b'{"answer":"agent-lab-ok","nonce":"match"}'
    output = codex_output(
        {"type": "turn.started"},
        {"type": "item.completed", "item": {"type": "agent_message", "text": message.decode()}},
        {"type": "turn.completed"},
    )
    assert verify_output("codex", output, 0, "match", synthetic=True, codex_final_message=message).failure is None
    different = verify_output("codex", output, 0, "match", synthetic=True, codex_final_message=b'{}')
    assert different.failure == "inconsistent_final_message"
    missing = codex_output({"type": "turn.started"}, {"type": "turn.completed"})
    assert verify_output("codex", missing, 0, "match", synthetic=True,
                         codex_final_message=message).failure == "missing_final_message"


def test_codex_startup_warning_is_counted_without_retaining_text():
    message = b'{"answer":"agent-lab-ok","nonce":"match"}'
    output = codex_output(
        {"type": "thread.started"},
        {"type": "item.completed", "item": {"type": "error", "message": "private warning"}},
        {"type": "turn.started"},
        {"type": "item.completed", "item": {"type": "agent_message", "text": message.decode()}},
        {"type": "turn.completed"},
    )
    result = verify_output("codex", output, 0, "match", synthetic=True, codex_final_message=message)
    assert result.failure is None and result.startup_warning_count == 1
    assert "private warning" not in repr(result)


@pytest.mark.parametrize("event", (
    {"type": "error", "message": "private fatal error"},
    {"type": "item.completed", "item": {"type": "error", "message": "private in-turn error"}},
))
def test_codex_in_turn_errors_still_fail(event):
    output = codex_output({"type": "thread.started"}, {"type": "turn.started"}, event, {"type": "turn.completed"})
    assert verify_output("codex", output, 0, "match", synthetic=True).failure == "provider_error"


def test_failure_and_unexpected_activity_are_not_completion():
    false_success = codex_output(
        {"type": "turn.started"},
        {"type": "item.completed", "item": {"type": "command_execution", "command": "raw-private-output"}},
        {"type": "turn.completed"},
    )
    evidence = verify_output("codex", false_success, 0, "match", synthetic=True)
    assert evidence.failure == "unexpected_activity"
    assert "raw-private-output" not in repr(evidence)
    child = {"type": "result", "subtype": "error_max_turns", "is_error": True}
    assert verify_output("claude", json.dumps(child).encode(), 0, "match", synthetic=True).failure == "provider_error"


@pytest.mark.parametrize("output", (b'{"type":"result","type":"result"}', b'\xff', b'[]'))
def test_rejects_ambiguous_or_invalid_json(output):
    assert verify_output("claude", output, 0, "match", synthetic=True).failure == "invalid_output"


@pytest.mark.parametrize(("fields", "failure"), (
    ({"result": "agent-lab-ok-match"}, None),
    ({"result": " agent-lab-ok-match\r\n"}, None),
    ({}, "missing_final_message"),
    ({"result": None}, "missing_final_message"),
    ({"result": "  "}, "missing_final_message"),
    ({"result": ["agent-lab-ok-match"]}, "invalid_final_message"),
    ({"result": "private wrong value"}, "verification_failed"),
    ({"result": "`agent-lab-ok-match`"}, "verification_failed"),
    ({"result": "agent-lab-ok-match", "num_turns": 2}, "unexpected_turn_count"),
    ({"result": "agent-lab-ok-match", "num_turns": True}, "unexpected_turn_count"),
    ({"result": "agent-lab-ok-match", "num_turns": None}, "unexpected_turn_count"),
    ({"type": "other"}, "invalid_cli_envelope"),
    ({"is_error": True}, "provider_error"),
    ({"permission_denials": [{"tool_name": "Bash"}]}, "unexpected_activity"),
))
def test_claude_subscription_text_classifies_result(fields, failure):
    envelope = {"type": "result", "subtype": "success", "is_error": False, "num_turns": 1}
    output = json.dumps(envelope | fields).encode()
    evidence = verify_output("claude", output, 0, "match", synthetic=False, claude_text_result=True)
    assert evidence.failure == failure
    assert "private wrong value" not in repr(evidence)


@pytest.mark.parametrize("output", (b"", b'{"type":"result","type":"result"}', b"[]", bytes([255])))
def test_claude_subscription_text_rejects_invalid_cli_envelope(output):
    evidence = verify_output("claude", output, 0, "match", synthetic=False, claude_text_result=True)
    assert evidence.failure == "invalid_cli_envelope"
