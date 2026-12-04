import assert from 'node:assert/strict'
import { test } from 'node:test'
import { parseGalleryManifest } from './gallery/manifest.js'
import { selectGalleryPresentation } from './gallery/presentation.js'
import { createGalleryStatusSubscription } from './gallery/status-subscription.js'
import { createMockDataSource } from './mock-scene.js'
import type { ActivityStatus, SceneSnapshot } from './scene-state.js'

const lab = { id: 'iso', label: 'ISO Studio', anchor: { x: .31, y: .48 }, projectIds: ['p1'] }
const valid = {
  version: 1, width: 2560, height: 1440, background: 'gallery-art/placeholder.svg', placeholder: true,
  asset: { version: '1', credit: 'Original', license: 'Approved original' }, labs: [lab],
}
const snapshot = createMockDataSource().getSnapshot()
const mapping = new Map(snapshot.agents.map((agent) => [agent.id, 'p1']))

test('manifest rejects missing, invalid and non-local image metadata', () => {
  for (const background of [undefined, '', 'https://x.test/art.webp', '/art.svg',
    'gallery-art/../outside.svg', 'gallery-art/%2e%2e/other.svg', 'gallery-art/image.svg?x',
    'gallery-art/image.js', 'gallery-art/a\\b.svg']) {
    assert.equal(parseGalleryManifest({ ...valid, background }), undefined, background)
  }
  assert.ok(parseGalleryManifest({ ...valid, background: 'gallery-art/approved/night.webp' }))
  assert.equal(parseGalleryManifest({ ...valid, width: 0 }), undefined)
})

test('manifest validates normalized layout and supports adding a lab by data', () => {
  for (const anchor of [{ x: -0.1, y: 0 }, { x: 1.1, y: 0 }, { x: .3, y: Infinity }]) {
    assert.equal(parseGalleryManifest({ ...valid, labs: [{ ...lab, anchor }] }), undefined)
  }
  assert.equal(parseGalleryManifest({ ...valid, labs: [lab, lab] }), undefined)
  assert.equal(parseGalleryManifest({
    ...valid, labs: [{ ...lab, glow: { x: .9, y: .1, w: .2, h: .3 } }],
  }), undefined)
  const extended = parseGalleryManifest({ ...valid, labs: [lab, { ...lab, id: 'archive', projectIds: [] }] })!
  assert.deepEqual(selectGalleryPresentation(extended, snapshot, mapping).map(({ status }) => status),
    ['active', 'unknown'])
})

test('selector requires explicit project mappings and lets connection state override activity', () => {
  const manifest = parseGalleryManifest(valid)!
  assert.equal(selectGalleryPresentation(manifest, snapshot, new Map([['atlas', 'unknown']]))[0].status, 'unknown')
  assert.equal(selectGalleryPresentation(manifest, { ...snapshot, connection: 'stale' }, mapping)[0].label, 'Stale')
  assert.equal(selectGalleryPresentation(manifest, { ...snapshot, connection: 'disconnected' }, mapping)[0].label,
    'Offline')
})

test('selector applies status labels and priority to all mapped agents', () => {
  const manifest = parseGalleryManifest(valid)!
  const statuses = {
    failed: 'attention', working: 'active', queued: 'waiting', completed: 'completed',
    idle: 'idle', cancelled: 'cancelled', offline: 'offline', unknown: 'unknown',
  } as const
  const select = (...statuses: ActivityStatus[]) => {
    const value: SceneSnapshot = {
      ...snapshot,
      agents: snapshot.agents.slice(0, statuses.length).map((agent, i) => ({ ...agent, status: statuses[i] })),
    }
    return selectGalleryPresentation(manifest, value, mapping)[0].status
  }
  for (const [status, expected] of Object.entries(statuses)) assert.equal(select(status as ActivityStatus), expected)
  assert.equal(select('working', 'failed', 'completed'), 'attention')
  assert.equal(select('queued', 'working', 'completed'), 'active')
  assert.equal(select('idle', 'queued', 'completed'), 'waiting')
  assert.equal(select('idle', 'completed', 'cancelled'), 'completed')
})

test('optional status subscription stops and resumes once without resetting the source', () => {
  let tick: (() => void) | undefined
  let starts = 0
  let stops = 0
  const source = createMockDataSource(5, (callback) => {
    tick = callback
    starts++
    return () => { tick = undefined; stops++ }
  })
  const seen: SceneSnapshot[] = []
  const sync = createGalleryStatusSubscription(source, (state) => { seen.push(state) })
  sync(false)
  assert.equal(starts, 0)
  sync(true)
  sync(true)
  tick?.()
  assert.equal(starts, 1)
  sync(false)
  sync(false)
  assert.equal(tick, undefined)
  assert.equal(stops, 1)
  sync(true)
  assert.equal(seen[2], seen[1])
  sync(false)
  assert.equal(stops, 2)
})
