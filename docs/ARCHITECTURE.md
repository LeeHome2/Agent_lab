# Architecture — v3.2

## Current baseline
The existing FastAPI app, PostgreSQL queue, Alembic migrations, Mock Worker, HTTP queue protocol and /console/ remain the source of execution truth. See CURRENT_STATE.md for verified scope. The console polls REST. Both wallpaper renderers can opt in to the same [read-only Core snapshot](SCENE_SNAPSHOT.md) over the API's loopback origin. The wallpaper uses a [cursor-based HTTP pull stream](decisions/007-commit-ordered-scene-events.md) to refresh its snapshot when visible activity changes.

## Target boundaries

The [development Worker](DEVELOPMENT_WORKER.md) consumes scoped plans and
returns a patch from a disposable clone plus independent test output. The
console stores the owner's decision separately from the execution receipt.
```mermaid
flowchart TD
  Console["Management console"] --> API["Control API"]
  API --> DB[("PostgreSQL: Task / Run / Event")]
  Worker["Mock / future Python or CLI worker"] -->|HTTP pull or existing local queue| API
  Worker -->|existing local PostgreSQL adapter| DB
  DB --> API
  API --> Adapter["Read-only wallpaper data adapter"]
  Mock["Deterministic synthetic fixture"] --> Adapter
  Adapter --> Store["Normalized scene state"]
  Store --> Gallery["2D gallery"]
  Store --> Scene["R3F isometric renderer"]
  Gallery --> Browser["Browser / Wallpaper Engine"]
  Scene --> Browser
```

Phase 2 builds a standalone static frontend under wallpaper/ using React, TypeScript, Vite, Three.js, React Three Fiber, Drei and a small Zustand store if useful. Use a data-source interface independent of renderer; implement deterministic mock first. An API adapter can be stubbed with a typed contract until the integration phase. No fake claims of live execution. Use primitive meshes and fixed camera, reusable room components, shared materials, minimal overlays. Build relative assets with Vite base './'; no required external CDN. Test supported WebGL in the actual wallpaper host before claiming compatibility. Provide bounded render rate, reduced motion, pause/resume and resize handling; Wallpaper Engine-specific hooks are optional until tested.

## Future distributed architecture
The local queue implements [renewable per-run leases](decisions/006-renewable-worker-leases.md) through both Worker adapters. The [Phase 6 plan](DISTRIBUTED_WORKER_PLAN.md) splits Worker admission from the local UI and adds node-aware scheduling incrementally. GCP hosts authenticated Control API, PostgreSQL, scheduler and event gateway; personal nodes pull tasks over authenticated HTTPS, never public DB access. Stable WorkerNode identity, capabilities and resource requirements guide scheduling. Nodes can be offline; tasks wait instead of silently falling back to paid compute. Heartbeats, renewable leases, per-run ownership/fencing and idempotent completion are prerequisites for long-running execution. Use worker-specific credentials and approval boundaries. Separate task intent, execution attempts, provider sessions, input inbox, verification evidence and notification outbox. Add these incrementally, not as speculative migrations.

## Codex subscription canary

The operator approves one synthetic task. The local supervisor owns its
queue claim and renewable lease. The disposable Linux runner uses
ChatGPT-managed authentication and reaches ChatGPT over end-to-end TLS
on a private Docker network. The pinned Codex HTTP client budgets
read-only startup calls separately and admits a single model POST.
The supervisor records verified counts and the task outcome, and refuses
to claim a task that already has a Run. See
[ADR 015](decisions/015-count-subscription-inference-at-transport.md) and
the [current validation status](CURRENT_STATE.md).

## Storage and transport
PostgreSQL is canonical for Agent Core Task, Run and Event state. The Phase 8
standalone Data Lab keeps MLflow metadata and artifacts in a local SQLite and
filesystem store. [ADR 017](decisions/017-data-lab-local-storage.md) defines
the boundary for future queue integration. Large artifacts stay outside JSONB,
with references and checksums. Live observation uses a snapshot and resumable HTTP pull with commit-safe opaque cursors, reconnect and stale handling. Consider SSE for a future one-way push transport if it meets operational needs. Only sanitized metadata reaches wallpaper clients; separate read-only credentials from worker and management privileges.
