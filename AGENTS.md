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

## Agent roles
Two agents work on this repository with separate responsibilities. The user approves every merge, push and role change.

| Agent | Role | Branches | Writes |
| --- | --- | --- | --- |
| Codex | Implementer: builds milestones from `docs/CODEX_*_HANDOFF.md` | `phase*/`, `feature/` | Code, tests, migrations, CURRENT_STATE.md and ADRs for its milestone |
| Claude | Independent reviewer and documentation curator | `review/`, `docs/` | `docs/reviews/`, handoff drafts, PR comments; no changes to `app/`, `alembic/`, `tests/` or `wallpaper/src/` |

- Claude reviews implementation branches against [verification](docs/VERIFICATION.md): tests actually executed versus not run, code/document mismatches, missing ADRs, contract and security risks. Findings go to `docs/reviews/<branch>-<date>.md` or PR comments; Claude does not fix implementation code itself.
- The implementer and the reviewer of a milestone must be different agents or sessions.
- Claude keeps the Notion Task Tracker aligned with Git evidence. Git remains the source of truth; Notion status never claims more than Git shows.
- Use a separate worktree per agent so working trees never overlap. Neither agent rewrites, rebases or pushes another agent's branch.
