"""Test the Linux launcher against a fake executable and no network."""

import json
import os
from uuid import uuid4

import pytest

from runner import private_proxy, run

pytestmark = pytest.mark.skipif(os.name != "posix", reason="Isolated runner uses Linux process groups.")

FAKE = r'''
import json
import os
from pathlib import Path
import sys

if sys.argv[1:] == ["--agent-lab-policy-version"]:
    print("agent-lab-subscription-policy-v1" if not MODE == "unpatched" else "stock")
    raise SystemExit(0)
if sys.argv[-2:] == ["login", "status"]:
    print("Not logged in" if MODE == "logged_out" else "Logged in using ChatGPT")
    raise SystemExit(int(MODE == "logged_out"))
root = Path(os.environ["HOME"])
(root / "invoked").touch()
assert "OPENAI_API_KEY" not in os.environ and "CODEX_ACCESS_TOKEN" not in os.environ
assert os.environ["AGENT_LAB_CODEX_ONE_SHOT"] == "1"
audit = Path(os.environ["AGENT_LAB_CODEX_AUDIT_DIR"]) / "requests"
events = ["startup_allowed", "startup_allowed", "inference_admitted"]
if MODE == "blocked":
    events.append("inference_blocked")
audit.write_text("\n".join(events) + "\n")
challenge = json.loads(sys.argv[-1][sys.argv[-1].index("{"):])
Path(sys.argv[sys.argv.index("-o") + 1]).write_text(json.dumps(challenge))
for event in (
    {"type": "thread.started"},
    {"type": "turn.started"},
    {"type": "item.completed", "item": {"type": "agent_message", "text": json.dumps(challenge)}},
    {"type": "turn.completed"},
):
    print(json.dumps(event))
'''


@pytest.mark.parametrize(("mode", "failure", "launched"), [
    ("valid", None, True),
    ("blocked", "request_policy", True),
    ("unpatched", "unverified_request_policy", False),
    ("logged_out", "subscription_not_authenticated", False),
])
def test_launch_validates_transport_and_receipt(tmp_path, monkeypatch, mode, failure, launched):
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-parent-sentinel")
    auth = tmp_path / "codex-home"
    auth.mkdir()
    codex = tmp_path / "codex"
    codex.write_text(f"#!/usr/local/bin/python\nMODE = {mode!r}\n" + FAKE)
    codex.chmod(0o700)
    task = uuid4()
    assert run(codex, auth, private_proxy("http://172.22.0.1:8123"), task)["failure"] == failure
    assert (tmp_path / "invoked").exists() is launched
    if launched:
        with pytest.raises(FileExistsError):
            run(codex, auth, "http://172.22.0.1:8123", task)
