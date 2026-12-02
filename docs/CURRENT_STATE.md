# Current state — 2026-12-02

## Phase 2 — Wallpaper Foundation

Completed and verified on Windows on `phase2/wallpaper-foundation`, based on `b681bbc`. Implementation commit `48e1d0d65afe85e598c08a4f83f8240d10ae9863`.

- `wallpaper/` contains the independent React, TypeScript, Vite and React Three Fiber application. Its fixed orthographic scene has four primitive-built zones and three labeled agents.
- The mock adapter provides deterministic, versioned snapshots. Pause and hidden-page handling stop both timers. Reduced motion disables the animation timer and preserves discrete simulated activity updates.
- Production assets use relative URLs. The wallpaper reads its local fixtures and the existing management console retains the backend management surface.
- [Wallpaper commands](../wallpaper/README.md) and [ADR 002](decisions/002-wallpaper-mock-adapter.md) describe the adapter, scheduler and projected DOM labels.

### Verification

| Scope | Command or check | Result |
| --- | --- | --- |
| Phase 1 baseline | `docker compose config --quiet` and `docker compose up -d --build --wait --wait-timeout 90` in a temporary project with an isolated volume and loopback port | Database and API healthy, migration exited 0, Worker running, `/health` and `/console/` responded |
| Phase 1 compatibility | `docker compose exec -T api alembic check` and `docker compose exec -T api python -m pytest -q` on the isolated stack | No migration drift. 22 tests passed with the existing Starlette test-client warning. Application, migrations, backend tests and Compose checked against the base ref |
| Wallpaper setup | `npm ci --no-audit --no-fund` and `npm run typecheck` | Passed using Node.js 22.19.0 |
| Adapter | `npm test` | 3 passed for deterministic fixture progression, timer sharing and teardown, resume, and stale/offline presentation |
| Wallpaper build | `npm run build` | Passed. The JavaScript bundle is about 1,126 kB minified and 308 kB gzip. Vite reports its chunk size warning |
| Browser | `npm run dev -- --port 5173 --strictPort` and an isolated static HTTP server serving `dist/` at a nested path | Chrome WebGL2 with SwiftShader. Dev at 1280×720 and static at 1440×900, 1920×1080 and 390×844. Four room labels, three agents, pause/resume, reduced motion, visibility-event timer cleanup, local asset requests and scene bounds verified |

### Limitations and next step

The Chrome run used software WebGL and exercised page visibility through the browser event path. Actual GPU performance and Wallpaper Engine import, pause and multi-display behavior are Phase 4 checks. React Three Fiber reports a Three.js Clock deprecation warning. The account connections, common event transport and renewable lease remain future milestones.

Next is Phase 3 character states and animations. Extend visual transitions for the deterministic mock scene, retain reduced-motion behavior and measure the animation cost before the Wallpaper Engine phase. See the [v3.2 roadmap](ROADMAP.md).

## Phase 1 initial static review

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

### Next at the initial review
Phase 2 Wallpaper Foundation. Run existing baseline tests if Docker is available; implement mock-only standalone UI, record npm build/typecheck/tests and manual observations. Do not label Phase 1 runtime verified without actual evidence. No backend rewrite, GCP deployment, real AI or other project integration.

After each milestone append date, commit/ref, actual test results, unresolved issues and next task.
