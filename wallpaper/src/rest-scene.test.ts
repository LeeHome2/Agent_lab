import assert from 'node:assert/strict'
import { setImmediate } from 'node:timers/promises'
import { test } from 'node:test'
import { createRestDataSource } from './rest-scene.js'

function fixture(day: number) {
  const observedAt = '2026-12-0' + day + 'T09:00:00Z'
  return {
    schemaVersion: 1, source: 'live', connection: 'connected', observedAt,
    agents: [{ id: 'project:one', projectId: 'one', label: 'Studio', roomId: 'control',
      galleryId: 'iso', status: 'queued', updatedAt: observedAt, payload: 'hidden' }],
  }
}

function clock() {
  let now = 0
  const timers = new Map<() => void, number>()
  return {
    now: () => now,
    schedule(callback: () => void, ms: number) {
      timers.set(callback, now + ms)
      return () => { timers.delete(callback) }
    },
    async advance(ms: number) {
      const end = now + ms
      for (;;) {
        const next = [...timers].sort(([, a], [, b]) => a - b)[0]
        if (!next || next[1] > end) break
        const [callback, time] = next
        now = time
        timers.delete(callback)
        callback()
        await setImmediate()
      }
      now = end
    },
  }
}

test('shared REST source validates snapshots and retains the scene during reconnect', async () => {
  const time = clock()
  const outcomes = [fixture(2), fixture(1), { ...fixture(2), schemaVersion: 9 }, fixture(3)]
  let calls = 0
  const source = createRestDataSource(async () => outcomes[calls++], time.schedule, time.now)
  const a = source.subscribe(() => {})
  const b = source.subscribe(() => {})
  await setImmediate()
  assert.equal(calls, 1)
  const first = source.getSnapshot()
  assert.equal(first.connection, 'connected')
  assert.equal(first.agents[0].status, 'queued')
  assert.equal(Object.hasOwn(first.agents[0], 'payload'), false)

  await time.advance(3000)
  assert.equal(source.getSnapshot().connection, 'stale')
  assert.equal(source.getSnapshot().agents, first.agents)
  await time.advance(12000)
  assert.equal(source.getSnapshot().connection, 'disconnected')
  assert.equal(source.getSnapshot().agents, first.agents)

  await time.advance(6000)
  assert.equal(source.getSnapshot().connection, 'connected')
  assert.equal(source.getSnapshot().observedAt, fixture(3).observedAt)
  a()
  b()
  await time.advance(60000)
  assert.equal(calls, 4)
})

test('pause aborts an in-flight fetch and ignores its result after resume', async () => {
  const time = clock()
  const requests: { signal: AbortSignal; resolve: (data: unknown) => void }[] = []
  const source = createRestDataSource((signal) => new Promise((resolve) => {
    requests.push({ signal, resolve })
  }), time.schedule, time.now)
  const pause = source.subscribe(() => {})
  pause()
  assert.equal(requests[0].signal.aborted, true)
  const detach = source.subscribe(() => {})
  requests[1].resolve(fixture(2))
  requests[0].resolve(fixture(3))
  await setImmediate()
  assert.equal(source.getSnapshot().observedAt, fixture(2).observedAt)
  detach()
})

test('the REST adapter polls replay and reloads the snapshot for activity and scope changes', async (t) => {
  const time = clock()
  const scope = 'a'.repeat(32)
  const start = scope + ':-'
  const next = scope + ':' + 'b'.repeat(32)
  const replacement = 'c'.repeat(32) + ':-'
  const paths: string[] = []
  const replies = [
    Response.json({ ...fixture(1), cursor: start }),
    Response.json({ schemaVersion: 1, cursor: start, hasMore: false, events: [] }),
    Response.json({ schemaVersion: 1, cursor: next, hasMore: true, events: [{ eventType: 'run.started' }] }),
    Response.json({ ...fixture(2), cursor: next }),
    new Response(null, { status: 409 }),
    Response.json({ ...fixture(3), cursor: replacement }),
  ]
  t.mock.method(globalThis, 'fetch', async (url: string) => {
    paths.push(url.split('?')[0])
    return replies.shift()!
  })
  const source = createRestDataSource(undefined, time.schedule, time.now)
  const detach = source.subscribe(() => {})
  await setImmediate()
  assert.equal(source.getSnapshot().cursor, start)
  await time.advance(3000)
  assert.equal(source.getSnapshot().cursor, start)
  await time.advance(3000)
  assert.equal(source.getSnapshot().cursor, next)
  await time.advance(3000)
  assert.equal(source.getSnapshot().cursor, replacement)
  assert.deepEqual(paths, [
    '/scene/snapshot', '/scene/events', '/scene/events', '/scene/snapshot', '/scene/events', '/scene/snapshot',
  ])
  detach()
})

test('a timed-out request is aborted and retried', async () => {
  const time = clock()
  let attempts = 0
  const source = createRestDataSource((signal) => {
    if (++attempts > 1) return Promise.resolve(fixture(2))
    return new Promise((_resolve, reject) => signal.addEventListener('abort', reject))
  }, time.schedule, time.now)
  const detach = source.subscribe(() => {})
  await time.advance(5000)
  assert.equal(source.getSnapshot().connection, 'disconnected')
  await time.advance(6000)
  assert.equal(source.getSnapshot().connection, 'connected')
  detach()
})
