import { roomLabels } from './scene-state.js'
import type { ActivityStatus, RoomId, SceneAgent, SceneDataSource, SceneSnapshot } from './scene-state.js'

const statuses = new Set<ActivityStatus>(['idle', 'queued', 'working', 'completed', 'failed', 'cancelled'])
const defaultIntervalMs = 3000
const staleAfterMs = 15000
const requestTimeoutMs = 5000
const fullSnapshotIntervalMs = 30000
const sceneCursor = /^[a-f0-9]{32}:(?:-|[a-f0-9]{32})$/

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

function timestamp(value: unknown): value is string {
  return typeof value === 'string' && Number.isFinite(Date.parse(value))
}

function parseSlot(value: unknown): SceneAgent {
  if (!record(value)) throw new Error('Invalid scene slot')
  const { id, label, roomId, status, projectId, galleryId, taskId, runId, updatedAt } = value
  if (typeof id !== 'string' || typeof label !== 'string' || !label.trim() ||
      typeof roomId !== 'string' || !Object.hasOwn(roomLabels, roomId) ||
      typeof status !== 'string' || !statuses.has(status as ActivityStatus) ||
      typeof projectId !== 'string' || !projectId || id !== 'project:' + projectId ||
      (galleryId !== undefined && typeof galleryId !== 'string') ||
      (taskId !== undefined && typeof taskId !== 'string') ||
      (runId !== undefined && typeof runId !== 'string') || !timestamp(updatedAt)) {
    throw new Error('Invalid scene slot')
  }
  return { id, label, roomId: roomId as RoomId, status: status as ActivityStatus, projectId,
    galleryId, taskId, runId, updatedAt }
}

function parseSnapshot(value: unknown): SceneSnapshot {
  if (!record(value) || value.schemaVersion !== 1 || value.source !== 'live' ||
      value.connection !== 'connected' || !timestamp(value.observedAt) ||
      (value.cursor !== undefined && (typeof value.cursor !== 'string' || !sceneCursor.test(value.cursor))) ||
      !Array.isArray(value.agents) || value.agents.length > 12) throw new Error('Invalid scene snapshot')
  const agents = value.agents.map(parseSlot)
  if (new Set(agents.map(({ id }) => id)).size !== agents.length) throw new Error('Duplicate scene slot')
  return { schemaVersion: 1, source: 'live', connection: 'connected',
    observedAt: value.observedAt, cursor: value.cursor, agents }
}

async function fetchSnapshot(signal: AbortSignal, current?: SceneSnapshot): Promise<unknown> {
  const options: RequestInit = {
    signal, cache: 'no-store', mode: 'same-origin', credentials: 'omit', redirect: 'error',
  }
  if (current?.cursor) {
    const query = new URLSearchParams({ after: current.cursor, limit: '1' })
    const replay = await fetch('/scene/events?' + query, options)
    if (replay.status !== 409) {
      if (!replay.ok) throw new Error('Scene replay unavailable')
      const data: unknown = await replay.json()
      if (!record(data) || data.schemaVersion !== 1 || typeof data.cursor !== 'string' ||
          !sceneCursor.test(data.cursor) || typeof data.hasMore !== 'boolean' ||
          !Array.isArray(data.events)) throw new Error('Invalid scene replay')
      if (data.cursor === current.cursor && !data.hasMore && data.events.length === 0) return current
    }
  }
  const response = await fetch('/scene/snapshot', options)
  if (!response.ok) throw new Error('Scene unavailable')
  return response.json()
}

function scheduleTimeout(callback: () => void, ms: number) {
  const timer = setTimeout(callback, ms)
  return () => clearTimeout(timer)
}

export function createRestDataSource(
  request: (signal: AbortSignal, current?: SceneSnapshot) => Promise<unknown> = fetchSnapshot,
  schedule = scheduleTimeout,
  now = () => performance.now(),
): SceneDataSource {
  const listeners = new Set<(snapshot: SceneSnapshot) => void>()
  let snapshot: SceneSnapshot = { schemaVersion: 1, source: 'live', connection: 'disconnected', agents: [] }
  let acceptedAt: number | undefined
  let snapshotReadAt: number | undefined
  let failures = 0
  let cancelPoll: (() => void) | undefined
  let cancelStale: (() => void) | undefined
  let pending: { controller: AbortController; cancelDeadline: () => void } | undefined

  function publish(next: SceneSnapshot) {
    snapshot = next
    for (const listener of [...listeners]) listener(snapshot)
  }

  function showConnection(connection: SceneSnapshot['connection']) {
    if (snapshot.connection !== connection) publish({ ...snapshot, connection })
  }

  async function poll() {
    cancelPoll = undefined
    const controller = new AbortController()
    const current = { controller, cancelDeadline: schedule(() => controller.abort(), requestTimeoutMs) }
    pending = current
    try {
      const reusable = snapshotReadAt !== undefined && now() - snapshotReadAt < fullSnapshotIntervalMs &&
        snapshot.connection === 'connected' ? snapshot : undefined
      const response = await request(controller.signal, reusable)
      const next = reusable && response === reusable ? reusable : parseSnapshot(response)
      if (pending !== current) return
      if (controller.signal.aborted || (snapshot.observedAt &&
          Date.parse(next.observedAt!) < Date.parse(snapshot.observedAt))) throw new Error('Older scene snapshot')
      acceptedAt = now()
      failures = 0
      cancelStale?.()
      cancelStale = undefined
      if (next !== snapshot) {
        snapshotReadAt = acceptedAt
        publish(next)
      }
    } catch {
      if (pending !== current) return
      failures += 1
      const remaining = acceptedAt === undefined ? 0 : staleAfterMs - (now() - acceptedAt)
      if (remaining > 0) {
        cancelStale ??= schedule(() => {
          cancelStale = undefined
          showConnection('disconnected')
        }, remaining)
        showConnection('stale')
      } else {
        showConnection('disconnected')
      }
    } finally {
      current.cancelDeadline()
      if (pending === current) {
        pending = undefined
        cancelPoll = schedule(() => void poll(), Math.min(60000, defaultIntervalMs * 2 ** failures))
      }
    }
  }

  return {
    getSnapshot: () => snapshot,
    subscribe(listener) {
      const subscription = (value: SceneSnapshot) => listener(value)
      listeners.add(subscription)
      subscription(snapshot)
      if (listeners.size === 1) void poll()

      return () => {
        if (!listeners.delete(subscription) || listeners.size !== 0) return
        cancelPoll?.()
        cancelPoll = undefined
        cancelStale?.()
        cancelStale = undefined
        pending?.cancelDeadline()
        pending?.controller.abort()
        pending = undefined
        failures = 0
        snapshotReadAt = undefined
      }
    },
  }
}
