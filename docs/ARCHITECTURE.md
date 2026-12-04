# Architecture — v3.2

## Current baseline
The existing FastAPI app, PostgreSQL queue, Alembic migrations, Mock Worker, HTTP queue protocol and /console/ remain the source of execution truth. See CURRENT_STATE.md for verified scope. The console polls REST. Both wallpaper renderers can opt in to the same [read-only Core snapshot](SCENE_SNAPSHOT.md) over the API's loopback origin. There is currently no streaming endpoint.

## Target boundaries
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
The local queue implements [renewable per-run leases](decisions/006-renewable-worker-leases.md) through both Worker adapters. GCP hosts authenticated Control API, PostgreSQL, scheduler and event gateway; personal nodes pull tasks over authenticated HTTPS, never public DB access. Stable WorkerNode identity, capabilities and resource requirements guide scheduling. Nodes can be offline; tasks wait instead of silently falling back to paid compute. Heartbeats, renewable leases, per-run ownership/fencing and idempotent completion are prerequisites for long-running execution. Use worker-specific credentials and approval boundaries. Separate task intent, execution attempts, provider sessions, input inbox, verification evidence and notification outbox. Add these incrementally, not as speculative migrations.

## Storage and transport
PostgreSQL is canonical. Large artifacts stay outside JSONB, with references and checksums. For live observation use snapshot plus resumable stream (SSE preferred for one-way observation, WebSocket if justified). Define commit-safe cursors, reconnect and stale handling before switching from polling. Do not assume sequence allocation order equals commit order. Only sanitized metadata reaches wallpaper clients; separate read-only credentials from worker and management privileges.
