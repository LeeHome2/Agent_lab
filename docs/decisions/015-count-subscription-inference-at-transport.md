# ADR 015 — Count subscription inference at the Codex HTTP transport

## Cause and reproduction

The single-CONNECT rule in [ADR 014](014-codex-subscription-preflight.md)
counts TCP/TLS connection openings. It can block the model request if
a read-only startup call takes the first connection. The failed run
accepted one tunnel, blocked seven additional connection attempts, and
timed out. Its relay saw encrypted traffic, so the first application's
request and the identities of the denied attempts remain unknown.

The local reproduction opens a connection for the catalog GET and a
separate one for the Responses POST. The old rule allowed the GET and
returned 409 for the POST. The pinned Codex source confirms that catalog
and account reads and model submission use separate HTTP requests.
[Codex model endpoint](https://github.com/openai/codex/blob/3bfb8fc4d7cc324c5b7cbe30557317ba59fdfbd9/codex-rs/model-provider/src/models_endpoint.rs) ·
[Codex Responses endpoint](https://github.com/openai/codex/blob/3bfb8fc4d7cc324c5b7cbe30557317ba59fdfbd9/codex-rs/codex-api/src/endpoint/responses.rs)

## Decision

Keep the local isolated Docker worker and end-to-end TLS to
`chatgpt.com`. The relay restricts host destinations. It does not
budget TLS connections or receive plaintext login credentials.

Apply the [request policy](../../tools/codex_subscription/request_policy.rs)
to the Linux build of upstream Codex commit
`3bfb8fc4d7cc324c5b7cbe30557317ba59fdfbd9` using
[the source patcher](../../tools/codex_subscription/apply_transport_policy.py).
During the canary, the shared HTTP client classifies requests before
sending. The permitted startup routes are read-only ChatGPT catalog,
account, profile, quota and configuration routes. They have a separate
budget. Only the first `POST /backend-api/codex/responses` may be sent.
The guard uses an exclusive marker and consumes the slot before network
transmission. An HTTP error, timeout, disconnect, or unknown delivery
does not free it. In this mode, reqwest retries, automatic redirects,
transport fallback, and Responses/WebSocket retries are disabled.
Other methods and destinations are rejected. Login and a read-only
account check occur in a separate preflight process before live mode.

The [isolated runner](../../tools/codex_subscription/runner.py) requires
the patched-binary marker before starting Codex. It uses a fixed prompt
with a random challenge, a 45-second deadline, and the existing JSONL
and final-file verifier. Its receipt has request classes and counts
without URLs, auth headers, raw output or input. The host
[queue bridge](../../tools/codex_subscription/run_queue.py) runs a
single isolated process for a specified Project and Task. The DB
supervisor refuses to claim a task with any existing Run. The
Mock and fixture routes use their existing claim methods.

## Offline verification

Run the connection-limit reproduction with Python 3.12.
Run the patched HTTP integration test with
`AGENT_LAB_CODEX_ONE_SHOT=1` and a disposable, empty directory set in
`AGENT_LAB_CODEX_AUDIT_DIR`. It connects to a loopback stub inside a
container with no external network. It verifies that a startup GET
and the first model POST both reach the transport on separate
connections. The next POST and the public API endpoint are blocked
before a connection. The stub never uses a real key, auth cache, or
inference endpoint.

The full pinned CLI also built successfully. With Docker external
networking disabled and a synthetic key, it admitted two startup
reads and one Responses POST. The mock returned HTTP 503 and observed
no automatic replay. A second mock served the public catalog and
observed exactly `GET /backend-api/codex/models`, followed by
`POST /backend-api/codex/responses`. The local image
`agent-lab-codex-subscription:policy-v1` passed the version marker
and the offline 503 check. The image contains no subscription login.

The Compose suite includes replay protection and sanitized receipt
validation. Python launcher tests exercise stock-binary rejection,
missing subscription login, one bounded launch, and the
blocked-second-request receipt. An offline queue bridge drill recorded
one stock-binary failure and refused a second claim of that Task.
The mock binary's execution branch did not run.

## Build and use after approval

Use the upstream tag named by the source patcher and build with the
upstream Rust toolchain in Linux. In a fresh checkout, apply the patcher
from Agent Lab, then run `cargo test -p codex-http-client --lib
agent_lab_request_policy` and `cargo build --locked -p codex-cli --bin
codex` from the upstream `codex-rs` directory. The first Cargo invocation
normalizes the release tag's workspace package versions in its
temporary lock file. Install the compiled binary as
`/usr/local/bin/codex-agent-lab` in the disposable worker image and
check `--agent-lab-policy-version` with networking off.

Live execution requires fresh approval and a successful isolated
subscription account check. Use the existing device login procedure
with a separate temporary Codex home. Keep the worker on its
`--internal`, gateway-mode `isolated` network. Use a host-allowlisted
CONNECT relay and no TLS termination, published port, host mount, or
API/DB credential within the worker. Label the disposable container
`org.agentlab.subscription-canary=true`. Pass the new Project and Task
IDs to the queue bridge after approval. Leave the existing failed Task
as the previous attempt's evidence.

## Approved live result — 2026-12-05

The isolated Linux worker authenticated with ChatGPT, confirmed its available
usage window and used `gpt-6.2-sol`. The approved synthetic Task
`5f863458-df8b-47fd-8597-b4f9de3b9813` completed through the local queue. Run
`bdc7adf8-83a6-4b70-bce6-85dcb5ab14fa` was its only attempt. The host launcher
measured 4.34 seconds against a 45-second deadline.

The client admitted three startup reads and one model POST. No second
inference attempt was recorded. Two other requests were blocked and one
startup warning was counted. The verifier matched the random challenge
between the JSONL turn and final file. The queue and runner retained
only outcome metadata, and the disposable container and temporary
credential storage were removed.
