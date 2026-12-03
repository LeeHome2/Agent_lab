import assert from 'node:assert/strict'
import { test } from 'node:test'
import { createWallpaperHost } from './wallpaper-host.js'

test('host properties delivered before subscription are retained', () => {
  const host = createWallpaperHost()
  host.listener.setPaused(true)
  host.listener.applyGeneralProperties({ fps: 8 })
  assert.deepEqual(host.getSnapshot(), { paused: true, fps: 8 })

  let changes = 0
  const unsubscribe = host.subscribe(() => { changes += 1 })
  host.listener.setPaused(true)
  host.listener.setPaused(false)
  assert.equal(changes, 1)
  unsubscribe()
  host.listener.setPaused(true)
  assert.equal(changes, 1)
})

test('host FPS is constrained and invalid or missing values retain the current limit', () => {
  const host = createWallpaperHost()
  assert.equal(host.getSnapshot().fps, 20)
  host.listener.applyGeneralProperties({ fps: 60 })
  assert.equal(host.getSnapshot().fps, 20)
  host.listener.applyGeneralProperties({ fps: 8 })
  for (const fps of [undefined, 0, -5, NaN, Infinity, '12']) {
    host.listener.applyGeneralProperties({ fps })
    assert.equal(host.getSnapshot().fps, 8)
  }
  host.listener.applyGeneralProperties({ fps: 0.5 })
  assert.equal(host.getSnapshot().fps, 1)
})
