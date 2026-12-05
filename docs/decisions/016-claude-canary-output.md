# ADR 016 — Verify Claude's tool-free canary output

The local Claude Pro canary runs in Windows Claude Code print mode. A
fresh working directory, safe and restricted modes, an empty MCP
configuration, and an allowlisted environment limit what the CLI sees.
The official CLI uses its existing subscription sign-in. A Windows Job
Object owns process cleanup, and the local supervisor owns the exact
approved Task, renewable lease, and sanitized receipt.

On 2026-12-05 the approved single attempt used Claude Code 2.1.336,
Haiku 4.5, a 45-second limit, and the zero-retry setting. The runner
returned verification_failed after 6,672 ms and PostgreSQL recorded one
failed Run with queued, running, and failed Events. The wrapper invoked
the CLI once. No HTTP-level live count or raw response was retained.

With the same CLI and a loopback SSE fixture, --json-schema added the
StructuredOutput tool despite the empty built-in tool list. A successful
fixture response yielded one model POST and num_turns=2. This reproduces
a failure mode of the original verifier, but the missing raw live
response prevents attributing the live failure to that cause conclusively.

The launcher now requests plain JSON and the verifier checks that JSON
strictly against the exact synthetic answer and nonce. The revised command
sent one model POST, supplied no tools, returned num_turns=1, and passed
the verifier against the network-disabled SSE fixture. The existing
structured-output contract remains the default for other callers.

A subsequent live request needs fresh approval and a fresh task. The
CLI's retry setting was verified against an offline HTTP 503 fixture.
The native Windows launch does not independently count or interpose on
encrypted live HTTP requests. Broader dispatch remains gated.

## Approved live rerun of the revised command

A fresh task using commit 2596c0d was approved. The local Claude Pro preflight
passed and one CLI invocation returned invalid_output after 2,438 ms with a
45-second limit and zero configured retries. PostgreSQL recorded one failed
Run and three status Events. The CLI's live HTTP count was not measured.

The error is shared by outer-envelope and inner-result parsing failures.
The runner discarded raw output, so neither category can be established
from the recorded data. Add bounded diagnostic categories to distinguish
these cases offline before considering another separately approved run.

## Offline response diagnostics

The subscription canary now checks the plain text confirmation containing
the ephemeral nonce inside the CLI's JSON result. It trims surrounding
whitespace and requires an exact match and exactly one reported turn.
The queue receipt accepts a closed set of error codes, including
`invalid_cli_envelope`, `missing_final_message`, `invalid_final_message`,
`verification_failed`, and `unexpected_turn_count`. The raw CLI envelope
and response body are discarded after verification.

The network-disabled Claude CLI fixture passed the correct and incorrect
confirmation cases, sending one POST each with tools disabled. The 503
checks passed with one POST when retries were zero and two when set to one.
The PostgreSQL test confirmed the diagnostic code is saved on the failed
Run. This increment made no live requests.

## Verified live Claude Pro canary

The operator separately approved one new synthetic task using commit
9d13590. Claude Code 2.1.336 passed its local Claude Pro preflight, and
Claude Haiku 4.5 returned the exact confirmation in one verified CLI turn.
The runner returned success in 2,406 ms with a 45-second deadline and a
zero-retry setting. The Task completed with exactly one Run and the
queued, running, completed Event sequence. The original failed Runs
remain separate. The result stores provider, authentication mode, model,
elapsed time, verified turn count, retry budget and synthetic-input flag.
The native launch did not independently count live encrypted HTTP requests.
