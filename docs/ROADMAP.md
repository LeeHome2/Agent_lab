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
Phase 5 local implementation and verification are complete. The [current state](CURRENT_STATE.md) records the REST snapshot, typed HTTP replay, renewable leases and native live-mode checks. The [Phase 6 plan](DISTRIBUTED_WORKER_PLAN.md) defines worker identity, authenticated TLS, offline scheduling, recovery and the budget gate. The local [Worker-only gateway](WORKER_GATEWAY.md), two-node Mock execution, and [recovery drill](RECOVERY_RUNBOOK.md) are verified. The supervised Seoul GCP pilot verified Cloud Run IAM, a private Cloud SQL database and point-in-time recovery. See the [pilot record](GCP_MOCK_PILOT.md). Phase 7 starts with the [local provider canary](PROVIDER_ADAPTER_PLAN.md). The Codex output canary, process and lease supervision, and project-scoped local synthetic queue are verified. The [live preflight](decisions/013-live-codex-preflight.md) verified provider-only egress in a disposable Docker topology and the local credential checks. The operator selected [ChatGPT subscription authentication](decisions/014-codex-subscription-preflight.md). Device sign-in succeeded. The supervised queue-backed Codex attempt timed out with the single-connection policy. The [request-level policy](decisions/015-count-subscription-inference-at-transport.md) separates startup reads from the one-shot inference budget. A fresh, approved Codex subscription test completed one synthetic task with one model POST and a persisted result. The approved Claude attempt failed output verification. The [offline correction](decisions/016-claude-canary-output.md) passed with the pinned CLI. After the response verifier was revised, the [approved Claude Pro canary](decisions/016-claude-canary-output.md#verified-live-claude-pro-canary) completed one synthetic task in one verified CLI turn and persisted the Run. Phase 7 is complete for the supervised local provider adapters. Another invocation and any broader routing require separate approval. Unattended Worker identity remains a separate cloud follow-up.

Phase 8 is verified for the local workflow. The [Student Performance baseline](DATA_SCIENCE_LAB.md) has a fixed holdout, leakage tests, local MLflow evidence and a bounded Agent Core Worker. The console registers tasks and displays verified results. The longer-term Data Lab topic remains open. Phase 9 starts with the [Tedoori summer-house brief validator](OHOUSE_SUMMER_BRIEF.md). The first local adapter checks an assumed JSON brief and records the result through Core. Blender output and the remaining project adapters are follow-ups.

Read VERIFICATION.md before declaring completion. Update CURRENT_STATE.md and commit changes in small units.

## Dual-monitor refinement

Worker observability adds a console view and a read-only Live wallpaper strip
for active runs, local CPU/RSS, and provider-reported token counters. See
[ADR 018](decisions/018-worker-observability.md) for measurement limits.
W0–W3 are implemented from the [Codex handoff](CODEX_DUAL_MONITOR_HANDOFF.md). Continue W4 with monitor-specific automatic pause/resume and the [resource comparison](GALLERY_ASSET_GUIDE.md#performance-comparison) on the actual host. The first W5 increment provides the [Core REST snapshot](SCENE_SNAPSHOT.md). The local queue and HTTP Worker now support [renewable per-run leases](decisions/006-renewable-worker-leases.md). [Commit-ordered HTTP replay](decisions/007-commit-ordered-scene-events.md) and one-at-a-time native live-mode verification are complete. Simultaneous native live placement and the W4 resource benchmark remain follow-ups. The [specification](DUAL_MONITOR_WALLPAPER.md), [ADR 005](decisions/005-dual-monitor-gallery.md) and [current state](CURRENT_STATE.md) record the split design and observed results.
