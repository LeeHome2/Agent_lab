import { createMockDataSource } from '../mock-scene'
import { createRestDataSource } from '../rest-scene'
import { installWallpaperHost } from '../wallpaper-host'
import manifestData from './gallery-manifest.json'
import { parseGalleryManifest } from './manifest'
import { selectGalleryPresentation } from './presentation'
import { createGalleryStatusSubscription } from './status-subscription'
import './styles.css'

const host = installWallpaperHost(window)
const manifest = parseGalleryManifest(manifestData)
const statusMode = new URLSearchParams(location.search).get('status')

if (manifest) {
  const installation = document.querySelector<HTMLElement>('.installation')!
  const art = document.querySelector<HTMLImageElement>('.art')!
  const fallback = document.querySelector<HTMLElement>('.art-fallback')!
  const caption = document.querySelector<HTMLElement>('.gallery-caption')!
  installation.style.setProperty('--art-ratio', String(manifest.width / manifest.height))
  caption.hidden = !manifest.placeholder

  art.addEventListener('load', () => {
    art.hidden = false
    fallback.hidden = true
  })
  art.addEventListener('error', () => {
    art.hidden = true
    fallback.hidden = false
  })
  art.src = new URL(manifest.background, document.baseURI).href

  if (statusMode === 'mock' || statusMode === 'live') {
    const layer = document.querySelector<HTMLElement>('.marks')!
    const sourceLabel = document.querySelector<HTMLElement>('.source')!
    sourceLabel.hidden = layer.hidden = false

    const overlays = new Map<string, HTMLImageElement>()
    for (const lab of manifest.labs) {
      if (!lab.overlay) continue
      const overlay = document.createElement('img')
      overlay.alt = ''
      overlay.className = 'glow'
      overlay.hidden = true
      if (lab.glow) {
        overlay.style.left = `${lab.glow.x * 100}%`
        overlay.style.top = `${lab.glow.y * 100}%`
        overlay.style.width = `${lab.glow.w * 100}%`
        overlay.style.height = `${lab.glow.h * 100}%`
      }
      overlay.addEventListener('load', () => {
        overlay.dataset.loaded = 'true'
        overlay.hidden = overlay.dataset.active !== 'true'
      })
      overlay.src = new URL(lab.overlay, document.baseURI).href
      layer.append(overlay)
      overlays.set(lab.id, overlay)
    }

    const chips = new Map(manifest.labs.map((lab) => {
      const chip = document.createElement('span')
      chip.className = 'mark'
      chip.style.setProperty('--mark-x', `${lab.anchor.x * 100}%`)
      chip.style.setProperty('--mark-y', `${lab.anchor.y * 100}%`)
      layer.append(chip)
      return [lab.id, { chip, label: lab.label }] as const
    }))
    const mockProjects = new Map([['atlas', 'mock-iso'], ['relay', 'mock-security'], ['nova', 'mock-core']])
    const source = statusMode === 'live' ? createRestDataSource() : createMockDataSource()
    const render = (snapshot: ReturnType<typeof source.getSnapshot>) => {
      if (statusMode === 'live') sourceLabel.textContent = 'Core status · ' + snapshot.connection
      for (const { id, status, label } of selectGalleryPresentation(manifest, snapshot, mockProjects)) {
        const { chip, label: lab } = chips.get(id)!
        chip.dataset.status = status
        const overlay = overlays.get(id)
        if (overlay) {
          const active = status === 'active' || status === 'attention'
          overlay.dataset.active = String(active)
          overlay.hidden = !active || overlay.dataset.loaded !== 'true'
        }
        const text = `${lab} · ${label}`
        if (chip.textContent !== text) chip.textContent = text
      }
    }
    const subscription = createGalleryStatusSubscription(source, render)
    const sync = () => {
      const running = !document.hidden && !host.getSnapshot().paused
      installation.toggleAttribute('data-paused', !running)
      subscription(running)
    }
    let detachHost: (() => void) | undefined
    const connect = () => {
      detachHost ??= host.subscribe(sync)
      document.addEventListener('visibilitychange', sync)
      sync()
    }
    window.addEventListener('pagehide', () => {
      subscription(false)
      detachHost?.()
      detachHost = undefined
      document.removeEventListener('visibilitychange', sync)
    })
    window.addEventListener('pageshow', connect)
    render(source.getSnapshot())
    connect()
  }
}
