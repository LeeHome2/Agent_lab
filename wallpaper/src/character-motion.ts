import type { DisplayStatus } from './scene-state.js'

export type MotionMode = 'animated' | 'paused' | 'reduced'

export interface CharacterPose {
  lift: number
  lean: number
  turn: number
  gaze: number
  lookSide: number
  leftArm: number
  rightArm: number
  spread: number
}

const neutral: CharacterPose = {
  lift: 0, lean: 0, turn: 0, gaze: 0, lookSide: 0, leftArm: 0, rightArm: 0, spread: 0,
}

export const BLEND_SECONDS = 0.35
export const MAX_ANIMATION_FPS = 20

export function restingPose(status: DisplayStatus): CharacterPose {
  switch (status) {
    case 'idle':
      return { ...neutral, lookSide: 0.16, spread: 0.10 }
    case 'working':
      return { ...neutral, lean: 0.16, gaze: 0.13, leftArm: -0.75, rightArm: -0.57 }
    case 'completed':
      return { ...neutral, gaze: -0.14, lean: -0.055, spread: 0.42 }
    case 'failed':
      return { ...neutral, lift: -0.035, lean: 0.24, gaze: 0.34, leftArm: 0.18, rightArm: 0.12 }
    case 'queued':
      return { ...neutral, lookSide: -0.20 }
    default:
      return neutral
  }
}

function animatedPose(status: DisplayStatus, base: CharacterPose, seconds: number, offset: number): CharacterPose {
  const clock = seconds + offset
  switch (status) {
    case 'idle':
      return { ...base, lift: Math.sin(clock * 2) * 0.024, lookSide: base.lookSide + Math.sin(clock * 1.4) * 0.16 }
    case 'working': {
      const reach = Math.sin(clock * 7) * 0.25
      return {
        ...base,
        lean: base.lean + Math.sin(clock * 3.5) * 0.035,
        leftArm: base.leftArm + reach,
        rightArm: base.rightArm - reach,
      }
    }
    case 'completed': {
      if (seconds >= 1.5) return base
      const flourish = Math.sin(Math.PI * seconds / 1.5)
      return { ...base, lift: flourish * 0.10, spread: base.spread + flourish * 1.25 }
    }
    case 'failed': {
      if (seconds >= 0.78) return base
      const recoil = Math.sin(seconds * 16) * (1 - seconds / 0.78)
      return { ...base, turn: recoil * 0.20, lookSide: recoil * 0.25 }
    }
    default:
      return base
  }
}

export interface MotionState {
  readonly status: DisplayStatus
  readonly seconds: number
  readonly from: CharacterPose
  readonly rest: CharacterPose
  readonly pose: CharacterPose
  readonly reduced: boolean
}

export function startMotion(status: DisplayStatus, reduced = false): MotionState {
  const pose = restingPose(status)
  return { status, seconds: 0, from: pose, rest: pose, pose, reduced }
}

function blend(from: CharacterPose, to: CharacterPose, amount: number): CharacterPose {
  const weight = amount * amount * (3 - 2 * amount)
  const mix = (a: number, b: number) => a + (b - a) * weight
  return {
    lift: mix(from.lift, to.lift), lean: mix(from.lean, to.lean), turn: mix(from.turn, to.turn),
    gaze: mix(from.gaze, to.gaze), lookSide: mix(from.lookSide, to.lookSide),
    leftArm: mix(from.leftArm, to.leftArm), rightArm: mix(from.rightArm, to.rightArm),
    spread: mix(from.spread, to.spread),
  }
}

export function advanceMotion(previous: MotionState, status: DisplayStatus, delta: number, mode: MotionMode, offset = 0): MotionState {
  if (mode === 'paused') return previous
  if (mode === 'reduced') {
    return previous.status === status && previous.reduced ? previous : startMotion(status, true)
  }

  if (previous.status !== status || previous.reduced) {
    const next = startMotion(status)
    return { ...next, from: previous.pose, pose: previous.pose }
  }
  const seconds = previous.seconds + Math.max(0, delta)
  const target = animatedPose(status, previous.rest, seconds, offset)
  const pose = seconds < BLEND_SECONDS ? blend(previous.from, target, seconds / BLEND_SECONDS) : target
  return { ...previous, seconds, pose }
}
