import type { SceneDataSource, SceneSnapshot } from '../scene-state.js'

export function createGalleryStatusSubscription(source: SceneDataSource, render: (snapshot: SceneSnapshot) => void) {
  let unsubscribe: (() => void) | undefined

  return (running: boolean) => {
    if (running) {
      if (unsubscribe === undefined) {
        unsubscribe = source.subscribe(render)
      }
    } else {
      unsubscribe?.()
      unsubscribe = undefined
    }
  }
}
