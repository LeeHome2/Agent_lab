# ADR 014 — Use ChatGPT subscription authentication for the local Codex canary

## Decision

Use Codex CLI with ChatGPT-managed authentication for the first
queue-backed canary. The operator selected subscription usage after the
API-key preflight in [ADR 013](013-live-codex-preflight.md). The approved
scope remains one synthetic task, a 45-second limit, and no automatic
retry. Keep the API-key path disabled for this canary.

Authenticate a fresh CLI session inside the isolated local Docker runner
through the supported device login flow. Retain the session credentials
in the runner's temporary filesystem for this canary only. The Windows
login cache stays with the Windows CLI. Do not copy it, reuse it from the
worker, add credentials to task data, or mount host directories.
[Codex login and device authentication](https://learn.chatgpt.com/docs/auth)

## Verified preflight

- The Windows CLI reported ChatGPT login. Its `account/read` and
  `account/rateLimits/read` requests succeeded without inference.
  Only confirmation of those checks was retained.
- A disposable isolated bridge and relay accepted TLS tunnels only to
  `chatgpt.com:443` and `auth.openai.com:443`. ChatGPT's Codex catalog
  returned an unauthenticated 401 and the authentication discovery
  endpoint returned 200. The relay denied `api.openai.com` and a second
  external domain. The runner also had no direct provider IP access,
  public DNS access, default route, or access to the separate bridge's
  active test listener.

- The pinned Linux CLI's named-provider retry configuration sent exactly
  one POST when an offline stub returned a retryable HTTP 503. That test
  used a synthetic credential. The corresponding ChatGPT-authenticated
  path still needs verification.

## Remaining gates

After the operator completes device login, read the isolated session's
account and quota status without inference. Verify that the intended
CLI configuration has no transport or stream retries and keeps the
service request on the ChatGPT destination. The one-shot supervisor must
limit the authorized queue task to one inference submission, enforce
the 45-second deadline, and fence results by lease ownership. Do not
retry a failure, timeout, or ambiguous provider outcome. The durable
queue continues to execute the synthetic fixture while these gates are
pending.
## One-shot subscription execution

The isolated session completed device login and authenticated account,
rate-limit and model catalog reads. The configured provider used
`https://chatgpt.com/backend-api/codex`, ChatGPT authentication, and
zero HTTP and stream retries. It used HTTPS streaming without
WebSockets. A synthetic earlier test passed against a retryable HTTP
503. Automatic review blocked a proposed mock test that would have
received an authenticated bearer token. It was never executed.

The live invocation kept TLS end to end to ChatGPT. The local gate
handled CONNECT and opaque TLS only. A separate unauthenticated
check received HTTP 401 through the first connection and HTTP 409
when opening a second. The one tunnel budget was strict enough to
block seven additional connection attempts during the real CLI launch.
The CLI timed out without a verified result. Because the relay did not
inspect TLS, whether the accepted connection carried an inference
request cannot be determined. The coordinator did not replay the task.

The API confirmed attempt 1 with terminal `Subscription canary:
timeout` and Events in queued, running, failed order.
QA Task `f3691183-0525-48af-9f86-2ff9040549c5` and Run `07424b0f-926d-45e0-a95d-c04f3a84d3d2` remain
in the local test database. The isolated login environment was removed.

Before any newly authorized live attempt, measure startup and inference
connection requirements separately with synthetic credentials and find
a way to distinguish read-only startup calls while retaining the
single-inference budget. Keep live dispatch disabled pending that result.
