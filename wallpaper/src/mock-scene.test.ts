import assert from 'node:assert/strict'
import { test } from 'node:test'
import { createMockDataSource, MOCK_INTERVAL_MS } from './mock-scene.js'
import { presentStatus, roomLabels } from './scene-state.js'
import type { SceneSnapshot } from './scene-state.js'

function manualClock() {
  const callbacks = new Set<() => void>()
  return {
    schedule(callback: () => void, interval: number) {
      assert.equal(interval, MOCK_INTERVAL_MS)
      callbacks.add(callback)
      return () => { callbacks.delete(callback) }
    },
    tick() {
      for (const callback of [...callbacks]) callback()
    },
    count: () => callbacks.size,
  }
}

test('mock snapshots have stable IDs, valid rooms, deterministic states and fixture time', () => {
  const clock = manualClock()
  const first = createMockDataSource(MOCK_INTERVAL_MS, clock.schedule)
  const second = createMockDataSource(MOCK_INTERVAL_MS, clock.schedule)
  const initial = first.getSnapshot()
  assert.deepEqual(initial, second.getSnapshot())
  assert.equal(initial.schemaVersion, 1)
  assert.equal(initial.source, 'mock')
  assert.deepEqual(initial.agents.map((agent) => agent.id), ['atlas', 'relay', 'nova'])
  assert.deepEqual(initial.agents.map((agent) => agent.status), ['working', 'working', 'idle'])
  assert.ok(initial.agents.every((agent) => agent.roomId in roomLabels))

  const stopFirst = first.subscribe(() => {})
  const stopSecond = second.subscribe(() => {})
  clock.tick()
  clock.tick()
  const advanced = first.getSnapshot()
  assert.deepEqual(advanced, second.getSnapshot())
  assert.deepEqual(advanced.agents.map((agent) => agent.status), ['idle', 'failed', 'working'])
  assert.equal(Date.parse(advanced.agents[0].updatedAt) - Date.parse(initial.agents[0].updatedAt), MOCK_INTERVAL_MS * 2)
  stopFirst()
  stopSecond()
})

test('one timer serves all subscriptions and resubscribing keeps the paused frame', () => {
  const clock = manualClock()
  const source = createMockDataSource(MOCK_INTERVAL_MS, clock.schedule)
  const first: SceneSnapshot[] = []
  const second: SceneSnapshot[] = []
  const stopFirst = source.subscribe((snapshot) => first.push(snapshot))
  const stopSecond = source.subscribe((snapshot) => second.push(snapshot))
  assert.equal(clock.count(), 1)
  assert.equal(first.length, 1)
  stopFirst()

  clock.tick()
  assert.equal(first.length, 1)
  assert.equal(second.length, 2)
  stopSecond()
  assert.equal(clock.count(), 0)
  const frozen = source.getSnapshot()
  clock.tick()
  assert.equal(source.getSnapshot(), frozen)

  const stop = source.subscribe((snapshot) => first.push(snapshot))
  assert.equal(first.at(-1), frozen)
  clock.tick()
  assert.notEqual(source.getSnapshot(), frozen)
  stop()
  assert.equal(clock.count(), 0)
})

test('stale and disconnected data remain distinguishable from work', () => {
  const agent = createMockDataSource().getSnapshot().agents[0]
  assert.deepEqual(presentStatus('connected', agent), { status: 'working', label: 'Working', glyph: '≋' })
  assert.deepEqual(presentStatus('stale', agent), { status: 'stale', label: 'Stale', glyph: '–' })
  assert.deepEqual(presentStatus('disconnected', agent), { status: 'offline', label: 'Offline', glyph: '–' })
  assert.equal(presentStatus('connected', { ...agent, status: 'cancelled' }).label, 'Cancelled')
})
