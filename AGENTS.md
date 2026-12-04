# Agent Living Lab

## Start here
Read [current state](docs/CURRENT_STATE.md), [roadmap](docs/ROADMAP.md), and [architecture](docs/ARCHITECTURE.md) before changing code. Consult [vision](docs/PROJECT_VISION.md), [event contract](docs/EVENT_CONTRACT.md), and [verification](docs/VERIFICATION.md) for the relevant work. CURRENT_STATE.md identifies the active milestone in the v3.2 roadmap. The existing backend is not to be rewritten.

## Rules
- Keep development local in this repository; leave ISO, Stock, Team_Gunchi and Finbrief repositories untouched.
- Preserve Python 3.12, FastAPI, PostgreSQL 16, SQLAlchemy 2, Alembic, Docker Compose, pytest and existing API compatibility.
- Keep API, queue and Worker boundaries separate. Update Task, Run and Event atomically; use Alembic for schema changes.
- Publish API on loopback only; keep PostgreSQL on the Compose network. Never commit credentials, private datasets, transcripts or local machine paths.
- No cloud deployment, paid API calls, real agent execution, or external project changes without explicit approval.
- For wallpaper work follow wallpaper/AGENTS.md; retain the existing /console/ as the management UI.
- Run relevant tests and builds; distinguish tests actually executed from those not run. PostgreSQL tests use temporary schemas.
- Update CURRENT_STATE.md after each milestone, including test commands/results, limitations and next step; record architecture changes in docs/decisions/.
- Prefer small commits, do not overwrite unrelated local changes, and do not add dependencies without a reason.

## Current visualization refinement
Read [dual-monitor specification](docs/DUAL_MONITOR_WALLPAPER.md) and [Codex handoff](docs/CODEX_DUAL_MONITOR_HANDOFF.md). Preserve Phase 4; gallery-only work must not rewrite backend. Phase 5 live sync/security gates still apply.

## Phase 6 proposed plan
Read docs/CODEX_PHASE6_HANDOFF.md and linked Phase 6 plans. Local synthetic tests only until network/hardware deployment approved. Preserve loopback defaults and Phase 5 evidence.
