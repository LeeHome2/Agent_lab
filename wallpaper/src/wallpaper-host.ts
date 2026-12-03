import { MAX_ANIMATION_FPS } from './character-motion.js'

type HostPlayback = Readonly<{ paused: boolean; fps: number }>
type HostListener = {
  setPaused: (paused: boolean) => void
  applyGeneralProperties: (properties: { fps?: unknown }) => void
}

export function createWallpaperHost() {
  let snapshot: HostPlayback = { paused: false, fps: MAX_ANIMATION_FPS }
  const subscribers = new Set<() => void>()

  const update = (next: HostPlayback) => {
    if (snapshot.paused === next.paused && snapshot.fps === next.fps) return
    snapshot = next
    subscribers.forEach((notify) => notify())
  }

  const listener: HostListener = {
    setPaused(paused) {
      update({ ...snapshot, paused })
    },
    applyGeneralProperties({ fps }) {
      if (typeof fps === 'number' && Number.isFinite(fps) && fps > 0) {
        update({ ...snapshot, fps: Math.min(MAX_ANIMATION_FPS, Math.max(1, fps)) })
      }
    },
  }

  return {
    listener,
    getSnapshot: () => snapshot,
    subscribe(notify: () => void) {
      subscribers.add(notify)
      return () => { subscribers.delete(notify) }
    },
  }
}

export function installWallpaperHost(host: Window & { wallpaperPropertyListener?: HostListener }) {
  const playback = createWallpaperHost()
  host.wallpaperPropertyListener = playback.listener
  return playback
}
