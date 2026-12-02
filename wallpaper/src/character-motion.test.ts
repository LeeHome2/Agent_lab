import assert from 'node:assert/strict'
import { test } from 'node:test'
import { advanceMotion, BLEND_SECONDS, restingPose, startMotion } from './character-motion.js'
import type { DisplayStatus } from './scene-state.js'

const states = ['idle', 'working', 'completed', 'failed'] as const

test('the four core states have different stationary poses and movement signatures', () => {
  const poses = states.map((status) => restingPose(status))
  assert.equal(new Set(poses.map((pose) => JSON.stringify(pose))).size, 4)

  const active = states.map((status) => advanceMotion(startMotion(status), status, 0.43, 'animated').pose)
  assert.notEqual(active[0].lift, poses[0].lift)
  assert.notEqual(active[1].leftArm, poses[1].leftArm)
  assert.ok(active[2].spread > poses[2].spread)
  assert.notEqual(active[3].turn, poses[3].turn)
})

test('a transition begins at the last pose and blends deterministically', () => {
  const working = advanceMotion(startMotion('working'), 'working', 0.45, 'animated')
  const start = advanceMotion(working, 'failed', 0.05, 'animated')
  assert.equal(start.pose, working.pose)
  const step = BLEND_SECONDS / 2
  const middle = advanceMotion(start, 'failed', step, 'animated')
  assert.notDeepEqual(middle.pose, start.pose)
  assert.notDeepEqual(middle.pose, restingPose('failed'))
  assert.deepEqual(advanceMotion(start, 'failed', step, 'animated'), middle)
  const whole = advanceMotion(start, 'failed', 1, 'animated')
  const split = advanceMotion(advanceMotion(start, 'failed', 0.5, 'animated'), 'failed', 0.5, 'animated')
  assert.deepEqual(whole, split)
  assert.deepEqual(whole.pose, restingPose('failed'))
})

test('completed and failed motion ends while the status pose remains', () => {
  for (const status of ['completed', 'failed'] as const) {
    const settled = advanceMotion(startMotion(status), status, 2, 'animated')
    assert.deepEqual(settled.pose, restingPose(status))
    assert.deepEqual(advanceMotion(settled, status, 20, 'animated').pose, settled.pose)
  }
})

test('pause retains time and pose while reduced motion applies static status changes', () => {
  const active = advanceMotion(startMotion('working'), 'working', 0.7, 'animated')
  assert.equal(advanceMotion(active, 'working', 360, 'paused'), active)

  let reduced = advanceMotion(active, 'failed', 1, 'reduced')
  assert.deepEqual(reduced.pose, restingPose('failed'))
  assert.equal(advanceMotion(reduced, 'failed', 2, 'reduced'), reduced)
  reduced = advanceMotion(reduced, 'completed', 0, 'reduced')
  assert.deepEqual(reduced.pose, restingPose('completed'))

  const restarted = advanceMotion(reduced, 'completed', 0, 'animated')
  assert.equal(restarted.pose, reduced.pose)
  const later = advanceMotion(restarted, 'completed', 0.7, 'animated')
  assert.ok(later.pose.spread > reduced.pose.spread)
})

test('non-activity presentation states remain stationary', () => {
  for (const status of ['offline', 'stale', 'unknown', 'cancelled', 'queued'] satisfies DisplayStatus[]) {
    const active = advanceMotion(startMotion(status), status, 3, 'animated')
    assert.deepEqual(active.pose, restingPose(status))
  }
})
