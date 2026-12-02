# Current state — 2026-12-02

Reviewed baseline main commit `ac19950bdf3ba5e70509e2ab4bc9b6ac1cb07989` (Implement Agent Living Lab Phase 1). This is a static repository review, not a local runtime verification.

## Present in code
- FastAPI routes for projects, task creation/list/summary/search/export, cancel, retry, run/event history and health; static /console/ polls every 3 seconds.
- PostgreSQL 16 + Compose + six Alembic migrations; loopback API and internal DB.
- Project, Task, Run, Event models; atomic transitions, SKIP LOCKED claims, unique task/attempt, bounded retries, cancellation and late-result rejection.
- Mock Worker supports delay up to 5 seconds and intentional failure. Queue protocol supports direct PostgreSQL and token-protected HTTP Pull (claim/cancellation/finish).
- Integration tests in tests/test_workflow.py use temporary PostgreSQL schemas, including concurrency, rollback, recovery, HTTP and cancellation scenarios. Test execution is NOT independently verified.
- Existing README documents Windows commands. Preserve existing working features.

## Gaps / risks
- No wallpaper frontend, WebSocket/SSE, global snapshot or versioned activity events yet. Current events contain status, task/run IDs and creation time only.
- Fixed 30-second lease measured from started_at; no renewal/heartbeat, no stable node registry. Not suitable for long real tasks.
- Shared worker token and local development DB password; no production auth/TLS. No independent verification/inbox/session models yet. GitHub Actions workflow not present in reviewed tree.
- Public repository: never store secrets, private datasets or full prompts/transcripts. Do not expose local API to network.

## Next
Phase 2 Wallpaper Foundation. Run existing baseline tests if Docker is available; implement mock-only standalone UI, record npm build/typecheck/tests and manual observations. Do not label Phase 1 runtime verified without actual evidence. No backend rewrite, GCP deployment, real AI or other project integration.

After each milestone append date, commit/ref, actual test results, unresolved issues and next task.
