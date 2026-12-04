export const roomLabels = {
  control: 'Control',
  workspace: 'Workspace',
  server: 'Server',
  lounge: 'Lounge',
} as const

export type RoomId = keyof typeof roomLabels

export type ActivityStatus =
  | 'idle'
  | 'queued'
  | 'working'
  | 'completed'
  | 'failed'
  | 'cancelled'
  | 'offline'
  | 'unknown'

export interface SceneAgent {
  readonly id: string
  readonly label: string
  readonly roomId: RoomId
  readonly status: ActivityStatus
  readonly projectId?: string
  readonly galleryId?: string
  readonly taskId?: string
  readonly runId?: string
  readonly activity?: string
  readonly updatedAt: string
}

export interface SceneSnapshot {
  readonly schemaVersion: 1
  readonly source: 'mock' | 'live'
  readonly connection: 'connected' | 'disconnected' | 'stale'
  readonly observedAt?: string
  readonly cursor?: string
  readonly agents: readonly SceneAgent[]
}

export interface SceneDataSource {
  getSnapshot(): SceneSnapshot
  subscribe(listener: (snapshot: SceneSnapshot) => void): () => void
}

export type DisplayStatus = ActivityStatus | 'stale'

const statusText: Record<DisplayStatus, string> = {
  idle: 'Idle',
  queued: 'Queued',
  working: 'Working',
  completed: 'Completed',
  failed: 'Failed',
  cancelled: 'Cancelled',
  offline: 'Offline',
  unknown: 'Unknown',
  stale: 'Stale',
}

const glyphs: Record<DisplayStatus, string> = {
  idle: '•',
  queued: '…',
  working: '≋',
  completed: '✓',
  failed: '!',
  cancelled: '×',
  offline: '–',
  unknown: '?',
  stale: '–',
}

export function presentStatus(connection: SceneSnapshot['connection'], agent: SceneAgent) {
  const status: DisplayStatus =
    connection === 'disconnected' ? 'offline' : connection === 'stale' ? 'stale' : agent.status
  return { status, label: statusText[status], glyph: glyphs[status] }
}
