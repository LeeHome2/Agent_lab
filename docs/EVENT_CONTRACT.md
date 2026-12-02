# Event and scene contract — v3.2

## Existing API (do not break)
GET /projects; GET /projects/{project_id}/tasks; GET /tasks/{task_id}; GET /tasks/{task_id}/runs; GET /tasks/{task_id}/events. Existing Event has id (integer), task_id, nullable run_id, status and created_at. Status values: queued, running, completed, failed, cancelled. There is no current global stream or snapshot.

## Phase 2 frontend contract (proposed)
Normalize mock and future REST/stream data into a renderer-neutral scene snapshot:
```ts
type ActivityStatus = 'idle' | 'queued' | 'working' | 'completed' | 'failed' | 'cancelled' | 'offline' | 'unknown';
type SceneAgent = {
  id: string; label: string; roomId: string;
  status: ActivityStatus; taskId?: string; runId?: string;
  activity?: string; updatedAt: string;
};
type SceneSnapshot = {
  schemaVersion: 1; source: 'mock' | 'live';
  connection: 'connected' | 'disconnected' | 'stale';
  agents: SceneAgent[];
};
interface SceneDataSource {
  subscribe(listener: (snapshot: SceneSnapshot) => void): () => void;
}
```
Exact TypeScript names may evolve; document changes. Mock must be deterministic and clearly marked. Adapter owns timers, cleanup and translation; renderer does not fetch or infer task outcomes. Map running to working; preserve cancelled; idle is derived only when known. Offline/stale must not look like a live worker. Do not equate task ID or run ID with a durable agent identity.

## Future versioned execution events (proposal, not implemented)
event_id, schema_version, event_type, project_id, task_id, run_id, agent_id, source, occurred_at, sequence, sanitized payload. Keep existing status history compatible through additive migrations or projection. Distinguish task lifecycle, tool activity, worker presence and verification. Read-only snapshot + replay cursor, deduplication, commit-safe ordering, reconnect tests. Never include secrets or raw transcripts. AOP bridge can translate at the edge; AOP is a draft, not a required dependency.
