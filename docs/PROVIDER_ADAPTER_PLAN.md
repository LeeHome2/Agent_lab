# Phase 7 provider adapter plan

The supervised Seoul pilot verified the distributed Mock path. Phase 7A
adds a local canary contract for official Codex and Claude Code outputs.
It is callable through the Python CLI. Mock tasks keep their original
queue routes. Phase 7D adds a separate local route for the fixed synthetic
Codex fixture.

## CLI and authentication baseline

| Provider | Windows installation observed | Local auth status | Proposed first live canary |
| --- | --- | --- | --- |
| Codex | 0.173.0-alpha.4.1 | Signed in through ChatGPT | One supervised non-interactive read-only run in a disposable synthetic workspace. Request JSONL and a strict final output schema. |
| Claude Code | 2.1.336 | Signed in through claude.ai | Review the authentication mode for the intended integration before use. For an approved live canary, use the official CLI structured JSON result and disable tools for the synthetic check. |

The local status probes showed a login. They did not measure available
quota, validate provider access to a specific model, or run inference.
Programmatic or service use requires a supported authentication method
and an explicit cost decision. Keep credentials with the provider's
supported login or secret mechanism. Never copy login caches or session
tokens into Agent Lab, place them in task data, or add them to Git.
[Codex non-interactive CLI](https://learn.chatgpt.com/docs/non-interactive-mode) ·
[Claude structured output](https://code.claude.com/docs/en/headless#get-structured-output) ·
[Claude credential terms](https://code.claude.com/docs/en/legal-and-compliance#authentication-and-credential-use)

## Phase 7A synthetic canary

Run from the repository root:

```powershell
py -3.12 -m app.provider_probe codex
py -3.12 -m app.provider_probe claude
```

The supervisor launches only the bundled fixture in a temporary working
directory with a small environment. It bounds elapsed time and retained
stdout to 64 KiB, discards stderr, and stops if its ownership callback
fails. Each fixture emits a canary result with a fresh nonce. The verifier
requires a zero exit code, a complete provider response, and an exact
structured result with that nonce. The result contains the provider name,
a synthetic marker, and a bounded failure reason. Provider transcripts,
session IDs, prompts and tool output stay out of the result.

Codex JSONL canary output rejects error terminals, incomplete turns,
a second turn and unexpected tool activity. Claude's JSON result must
report success and carry the structured output with no reported permission
denials. The Claude final envelope does not establish that all possible tool
activity was absent. A live canary must enforce tools, MCP and connector
settings at launch and verify the effective runtime configuration.

## Supervised Codex verification

The first approved call completed but failed the Lab verifier. A second,
separately approved read-only call produced a final-message file and a
JSONL assistant message that matched the same synthetic challenge. There
was one completed turn and no reported tool activity. A pre-turn
`item.completed` with type `error` caused the old parser to reject the
stream. Codex emits some startup warnings using that event shape. The
parser now counts that item only between thread startup and turn startup.
It still rejects top-level errors, in-turn errors and unexpected activity.
Synthetic regression tests cover the observed sequence. The receipt does
not retain provider text, and the final-message file was deleted with its
temporary workspace. [Codex output reference](https://learn.chatgpt.com/docs/non-interactive-mode#make-output-machine-readable) ·
[Codex JSONL warning handling](https://github.com/openai/codex/blob/main/codex-rs/exec/src/event_processor_with_jsonl_output.rs)

## Phase 7C process supervision

The [supervision decision](decisions/011-process-tree-and-lease-supervision.md)
records the Windows Job Object, Linux fixture process group and independent
queue renewal. The process-tree tests use a real Windows child process.
The PostgreSQL tests cover the original lease deadline, transient transport
failure, persistent outage and cancellation while a synthetic process runs.

## Phase 7D local queue smoke

Use a disposable local Compose project and set `$base` to its loopback
API URL. The standard local binding is `http://127.0.0.1:8000`.

```powershell
$base = 'http://127.0.0.1:8000'
$project = Invoke-RestMethod -Method Post -Uri "$base/projects" -ContentType 'application/json' -Body '{"name":"Synthetic provider smoke"}'
$task = Invoke-RestMethod -Method Post -Uri "$base/projects/$($project.id)/tasks" -ContentType 'application/json' -Body '{"title":"Codex-shaped fixture","required_capability":"provider_probe"}'
Invoke-RestMethod -Uri "$base/tasks/$($task.id)/routing"
docker compose exec -T api python -m app.provider_probe_worker --project $project.id
Invoke-RestMethod -Uri "$base/tasks/$($task.id)"
Invoke-RestMethod -Uri "$base/tasks/$($task.id)/runs"
Invoke-RestMethod -Uri "$base/tasks/$($task.id)/events"
```

The queued routing status is `awaiting_local_probe`. Expect a completed
Task, one completed Run with `synthetic: true`, and three Events in
queued, running, and completed order. When using an isolated project
or Compose override, use the same Compose arguments for `exec` as
for `up`. Details of the separate Windows isolation check are in
[ADR 012](decisions/012-local-synthetic-provider-queue.md).

## Live Codex preflight

The [network and credential decision](decisions/013-live-codex-preflight.md)
records the Windows MXC loopback limitation and the isolated Docker
alternative. Keep the eventual Codex container on the dedicated private
bridge and access the approved service through a narrowly scoped relay.
The operator chose [ChatGPT subscription authentication](decisions/014-codex-subscription-preflight.md).
Keep the queue lease and all database access in the supervisor.

The first queue-backed subscription attempt timed out under a
single-connection cap. The refactored
[request-level policy](decisions/015-count-subscription-inference-at-transport.md)
separates read-only startup traffic from the single model request. The
pinned CLI and local Docker image passed offline verification, including
a retryable HTTP 503 with no second model POST. The approved live rerun
completed one queue-backed synthetic task using ChatGPT subscription
authentication. See the [live receipt](decisions/015-count-subscription-inference-at-transport.md#approved-live-result--2026-12-05).

## Claude subscription preflight

The Windows Claude Code 2.1.336 login reported `claude.ai`, first-party,
and Claude Pro. The [Claude Help Center](https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan)
describes included usage for print mode. [Usage credits](https://support.claude.com/en/articles/12429409-manage-usage-credits-for-paid-claude-plans)
must be off in the account's Usage settings to prevent separate billing
if the included allowance runs out. Check remaining included usage there
before authorizing the one-shot request.

The queue smoke accepts `--provider claude` with the same project scope
and synthetic evidence as the default Codex fixture. The separate
`tools/claude_offline_retry.py` uses the official Linux x64 CLI 2.1.336
and a loopback HTTP stub in a network-disabled, read-only Docker container.
Mount the verified executable at `/fixture/claude` and the current `app/` and
`tools/` directories read-only under `/app`. Run `python -m tools.claude_offline_retry`
from `/app` and provide writable tmpfs at `/work` (owned by the unprivileged
process) and `/tmp`. The fixture checks the exact production command with an
expected confirmation, an incorrect confirmation, and HTTP 503 responses
with zero or one retry. A live run still requires separately approved limits.

The [approved Claude attempt and offline correction](decisions/016-claude-canary-output.md)
record the live failure, the reproduced CLI turn-count behavior, and the
offline-verified tool-free JSON path. Its separately approved live rerun
returned invalid_output, and the raw output was not retained. With the
short confirmation and diagnostic verifier, a [fresh approved Claude Pro
canary](decisions/016-claude-canary-output.md#verified-live-claude-pro-canary)
completed in one verified CLI turn with a persisted result.

## Gate before a live provider canary

1. Approve one provider, one synthetic input, the supported authentication
   mode, a time limit, and the maximum account usage. Start with one local
   supervised Codex request using a disposable synthetic workspace and
   the operator-approved ChatGPT subscription.
2. Resolve the installed executable outside task input. Validate the binary
   version and lock down its configuration. Disable external connectors,
   private workspace mounts and inherited credentials beyond those needed
   for the selected CLI. Use a fresh session and least-privilege execution.
3. Retain the verified process-tree and lease supervisor. Confirm the
   real provider runs inside its intended filesystem and network sandbox
   and uses bounded queue transport calls. Keep the existing lease checks
   on result submission. The trusted canary does not establish the
   provider's filesystem, network or credential boundaries.
4. The first live result must satisfy the same schema and nonce check.
   Verify a rejection or timeout path and inspect only allowlisted outcome
   metadata. An exit code alone never marks a Task completed.
5. Enable live dispatch from the local queue only after the pilot and
   approval gates pass. Choose an explicit authorization boundary before
   any cloud or unattended routing. Leave the Task, Run and replay
   contracts compatible. [ADR 010](decisions/010-provider-canary-evidence.md)
