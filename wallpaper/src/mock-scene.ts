import type { ActivityStatus, RoomId, SceneDataSource, SceneSnapshot } from './scene-state.js'

export const MOCK_INTERVAL_MS = 5_000
const FIXTURE_START = Date.UTC(2026, 0, 1, 9)

const agents = [
  { id: 'atlas', label: 'Atlas' },
  { id: 'relay', label: 'Relay' },
  { id: 'nova', label: 'Nova' },
] as const

type Activity = readonly [room: RoomId, status: ActivityStatus, description: string]

const timeline: readonly (readonly [Activity, Activity, Activity])[] = [
  [
    ['workspace', 'working', 'Sketching a floor plan'],
    ['server', 'working', 'Checking the test queue'],
    ['lounge', 'idle', 'Taking a break'],
  ],
  [
    ['workspace', 'completed', 'Floor plan saved'],
    ['server', 'working', 'Running a mock check'],
    ['control', 'queued', 'Waiting for a turn'],
  ],
  [
    ['lounge', 'idle', 'Taking a break'],
    ['server', 'failed', 'Mock check failed'],
    ['control', 'working', 'Reviewing a handoff'],
  ],
  [
    ['control', 'queued', 'Waiting for a turn'],
    ['server', 'completed', 'Mock check passed'],
    ['workspace', 'completed', 'Handoff reviewed'],
  ],
]

type Schedule = (callback: () => void, intervalMs: number) => () => void

const scheduleInterval: Schedule = (callback, intervalMs) => {
  const timer = setInterval(callback, intervalMs)
  return () => clearInterval(timer)
}

export function createMockDataSource(
  intervalMs = MOCK_INTERVAL_MS,
  schedule = scheduleInterval,
): SceneDataSource {
  let step = 0
  const listeners = new Set<(snapshot: SceneSnapshot) => void>()
  let stopTimer: (() => void) | undefined

  function snapshotForStep(): SceneSnapshot {
    const activity = timeline[step % timeline.length]
    const updatedAt = new Date(FIXTURE_START + step * intervalMs).toISOString()
    return {
      schemaVersion: 1,
      source: 'mock',
      connection: 'connected',
      agents: agents.map((agent, index) => {
        const [roomId, status, description] = activity[index]
        return { ...agent, roomId, status, activity: description, updatedAt }
      }),
    }
  }

  let snapshot = snapshotForStep()
  return {
    getSnapshot: () => snapshot,
    subscribe(listener) {
      const subscription = (value: SceneSnapshot) => listener(value)
      listeners.add(subscription)
      subscription(snapshot)
      stopTimer ??= schedule(() => {
        step += 1
        snapshot = snapshotForStep()
        for (const subscriber of [...listeners]) subscriber(snapshot)
      }, intervalMs)

      return () => {
        listeners.delete(subscription)
        if (listeners.size === 0) {
          stopTimer?.()
          stopTimer = undefined
        }
      }
    },
  }
}
