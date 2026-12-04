import type { SceneAgent, SceneSnapshot } from '../scene-state.js'
import type { GalleryManifest } from './manifest.js'

export type GalleryStatus = 'attention' | 'active' | 'waiting' | 'completed' | 'idle' | 'cancelled' |
  'offline' | 'stale' | 'unknown'

const activity: Record<SceneAgent['status'], GalleryStatus> = {
  failed: 'attention', working: 'active', queued: 'waiting', completed: 'completed',
  idle: 'idle', cancelled: 'cancelled', offline: 'offline', unknown: 'unknown',
}

const priority: Record<GalleryStatus, number> = {
  attention: 5, active: 4, waiting: 3, completed: 2, idle: 1, cancelled: 1, offline: 0, stale: 0, unknown: 0,
}

export const galleryStatusLabels: Record<GalleryStatus, string> = {
  attention: 'Needs attention', active: 'Active', waiting: 'Queued', completed: 'Completed',
  idle: 'Idle', cancelled: 'Cancelled', offline: 'Offline', stale: 'Stale', unknown: 'Unknown',
}

type ProjectMapping = ReadonlyMap<string, string>

export function selectGalleryPresentation(manifest: GalleryManifest, snapshot: SceneSnapshot, projects: ProjectMapping) {
  return manifest.labs.map((lab) => {
    let status: GalleryStatus = 'unknown'
    for (const agent of snapshot.agents) {
      const project = snapshot.source === 'live' ? agent.projectId : projects.get(agent.id)
      const matches = snapshot.source === 'live' && agent.galleryId !== undefined
        ? agent.galleryId === lab.id
        : project !== undefined && lab.projectIds.includes(project)
      if (!matches) continue
      const candidate = activity[agent.status]
      if (status === 'unknown' || priority[candidate] > priority[status] ||
          (candidate === 'cancelled' && status === 'idle')) status = candidate
    }
    if (snapshot.connection === 'disconnected') status = 'offline'
    if (snapshot.connection === 'stale') status = 'stale'
    return { id: lab.id, status, label: galleryStatusLabels[status] }
  })
}
