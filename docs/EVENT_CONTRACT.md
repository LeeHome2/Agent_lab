# Event and scene contract — v3.2

## Existing API (do not break)
GET /projects; GET /projects/{project_id}/tasks; GET /tasks/{task_id}; GET /tasks/{task_id}/runs; GET /tasks/{task_id}/events. Existing Event has id (integer), task_id, nullable run_id, status and created_at. Status values: queued, running, completed, failed, cancelled. The [Core scene snapshot](SCENE_SNAPSHOT.md) and scoped HTTP replay provide the read-only wallpaper projection.

## Renderer contract

`GET /scene/operations` is a separate read-only snapshot for Worker telemetry.
It uses the same configured project allowlist and origin as scene status.
Resource changes do not create execution events. Missing resource and token
counters indicate that no value was reported or that its sample expired.
Both the mock and REST adapters emit the same renderer-neutral scene snapshot:
```ts
type ActivityStatus = 'idle' | 'queued' | 'working' | 'completed' | 'failed' | 'cancelled' | 'offline' | 'unknown';
type SceneAgent = {
  id: string; label: string; roomId: string;
  status: ActivityStatus; projectId?: string; galleryId?: string; taskId?: string; runId?: string;
  activity?: string; updatedAt: string;
};
type SceneSnapshot = {
  schemaVersion: 1; source: 'mock' | 'live';
  connection: 'connected' | 'disconnected' | 'stale';
  observedAt?: string; cursor?: string; agents: SceneAgent[];
};
interface SceneDataSource {
  getSnapshot(): SceneSnapshot;
  subscribe(listener: (snapshot: SceneSnapshot) => void): () => void;
}
```
The mock is deterministic and clearly marked. Live snapshots include the optional observation timestamp and approved project metadata. Adapter owns timers, cleanup and translation; renderer does not fetch or infer task outcomes. Map running to working; preserve cancelled; idle is derived only when known. Offline/stale must not look like a live worker. Do not equate task ID or run ID with a durable agent identity.

## Execution event replay v1

Start from the snapshot's `cursor`, then call
`GET /scene/events?after=<cursor>&limit=50`. The loopback response includes
`schemaVersion`, `cursor`, `hasMore` and ordered `events`. Consume the
complete page before persisting its returned cursor. If `hasMore` is true,
request the next page immediately. Retrying a page can repeat events, so
history consumers deduplicate by `eventId`. HTTP 409 with
`scene_snapshot_required` means the client must fetch a fresh snapshot.

Each event has `schemaVersion: 1`, `eventId` (UUID), `eventType`,
`source: "core"`, `occurredAt` (UTC timestamp), `projectId`, `taskId`,
and `runId` when applicable. The six event types are `task.queued`,
`task.cancelled`, `run.started`, `run.completed`, `run.failed`, and
`run.cancelled`. Treat cursor order as authoritative. Occurrence timestamps
and legacy Event IDs can differ from commit order. The replay envelope
omits raw task data, transcripts, outcomes and worker credentials.
[ADR 007](decisions/007-commit-ordered-scene-events.md) describes the
ordering and reconnect semantics.

## Future producers

Codex, Claude and Data Science Worker adapters can continue to emit the
same Core task/run lifecycle through the queue. Tool activity, worker
presence and verification evidence can add versioned event types later.
Define an allowlisted payload and stable producer identity for each new
type before exposing it to the wallpaper. The renderer consumes the
public scene contract, while provider sessions and transcripts stay with
their adapter. An AOP bridge can translate at the edge.
