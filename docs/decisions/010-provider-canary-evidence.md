# 010 — Verify provider results before queue integration

Phase 7A adds a small provider-neutral canary before enabling any execution
through a real account. The parser accepts the documented Codex JSONL
terminal turn and Claude Code structured JSON result shapes. Both require a
fresh synthetic challenge match. This makes transport success, provider
success and task verification separate checks. Missing or ambiguous output
fails even with a zero exit code.

The CLI fixture entry is separate from Worker dispatch. It runs a fixed
program with bounded output and duration, cleans its temporary directory,
and returns only stable diagnostic codes. The tested ownership callback
gives the future executor an interruption boundary. The fixture does not
test a provider process tree or refresh a real lease.

Keep existing lifecycle events unchanged. A live result can later record
the provider, a bounded outcome code and verifier version when there is a
concrete consumer. The provider's messages, sessions and credentials stay
outside public Task and Event surfaces. Actual account limits, CLI runtime
policies and Windows process containment remain live-canary gates.
