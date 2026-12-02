# Roadmap — v3.2 (Wallpaper first)

This supersedes the earlier Data Science-first order. Each phase is a gated milestone, not a promised date.

| Phase | Scope | Exit gate |
| --- | --- | --- |
| 1 | Existing Agent Core, PostgreSQL, Mock Worker, HTTP Pull and console | Local Compose and integration tests pass; record evidence |
| 2 | Wallpaper Foundation, standalone mock scene | Vite dev/build, type checks, deterministic mock, four reusable zones, no backend changes |
| 3 | Character states and animations | Idle/working/completed/failed visually distinct, deterministic transitions, reduced motion and resource limits |
| 4 | Wallpaper Engine compatibility | Import static build, verify assets, FPS, pause, multiple resolutions on actual Windows host |
| 5 | Connect real core and harden contracts | REST adapter first, typed events, snapshot/reconnect stream, renewable lease and verification design/implementation before real long tasks |
| 6 | GCP + local distributed workers | Auth/TLS, worker identity/capability, offline handling, backups and budget approved; no public DB |
| 7 | Official Codex/Claude adapters | Verify authentication and quotas; isolated workspaces, approvals, bounded execution and event reporting |
| 8 | Data Science Lab | Reproducible Student Performance experiments, leakage checks, MLflow evidence |
| 9 | ISO / Stock and other projects | Independent adapters; no changes to existing repos without approval |

## Next actionable milestone
Phase 4 — Wallpaper Engine compatibility. Import the production `wallpaper/dist/` build in the actual Windows host. Verify relative assets, rendering, multiple resolutions, pause and resume, multi-display behavior, and hardware performance. Keep the existing management console and Phase 1 backend. Record the host, test conditions, and observed limitations in [CURRENT_STATE.md](CURRENT_STATE.md).

Read VERIFICATION.md before declaring completion. Update CURRENT_STATE.md and commit changes in small units.
