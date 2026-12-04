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
Phase 5 — Connect Agent Core and harden contracts. Start with the existing Compose and PostgreSQL integration baseline. Add a read-only REST adapter for the wallpaper and retain the mock source. Define versioned events, consistent snapshots and reconnect behavior before adding streaming. Verify heartbeats, lease renewal and rejection of late results before integrating long-running workers. The [current state](CURRENT_STATE.md) records the completed Windows desktop checks and the separate pop-out limitation.

Read VERIFICATION.md before declaring completion. Update CURRENT_STATE.md and commit changes in small units.

## Dual-monitor refinement
W0–W3 are implemented from the [Codex handoff](CODEX_DUAL_MONITOR_HANDOFF.md). Continue W4 with monitor-specific automatic pause/resume and the [resource comparison](GALLERY_ASSET_GUIDE.md#performance-comparison) on the actual host. The first W5 increment provides the [Core REST snapshot](SCENE_SNAPSHOT.md). The local queue and HTTP Worker now support [renewable per-run leases](decisions/006-renewable-worker-leases.md). Commit-ordered replay and native live-mode verification remain Phase 5 work. The [specification](DUAL_MONITOR_WALLPAPER.md), [ADR 005](decisions/005-dual-monitor-gallery.md) and [current state](CURRENT_STATE.md) record the split design and observed results.
