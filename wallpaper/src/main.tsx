import { Component, StrictMode, useEffect, useState, useSyncExternalStore } from 'react'
import type { ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import { createMockDataSource } from './mock-scene'
import { createRestDataSource } from './rest-scene'
import { LabScene } from './scene/lab-scene'
import type { MotionMode } from './character-motion'
import { presentStatus, roomLabels } from './scene-state'
import { installWallpaperHost } from './wallpaper-host'
import { WorkerOperations } from './worker-operations'
import './styles.css'

const host = installWallpaperHost(window)
const useCore = new URLSearchParams(location.search).get('status') === 'live'

function useReducedMotion() {
  const query = '(prefers-reduced-motion: reduce)'
  const [reduced, setReduced] = useState(() => window.matchMedia(query).matches)
  useEffect(() => {
    const media = window.matchMedia(query)
    const sync = () => setReduced(media.matches)
    media.addEventListener('change', sync)
    sync()
    return () => media.removeEventListener('change', sync)
  }, [])
  return reduced
}

function usePageVisibility() {
  const [visible, setVisible] = useState(() => !document.hidden)
  useEffect(() => {
    const sync = () => setVisible(!document.hidden)
    document.addEventListener('visibilitychange', sync)
    sync()
    return () => document.removeEventListener('visibilitychange', sync)
  }, [])
  return visible
}

class SceneBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  render() {
    if (this.state.failed) {
      return <p className="scene-fallback">The 3D scene could not start. Activity is shown below.</p>
    }
    return this.props.children
  }
}

function App() {
  const [source] = useState(useCore ? createRestDataSource : createMockDataSource)
  const [snapshot, setSnapshot] = useState(source.getSnapshot)
  const [paused, setPaused] = useState(false)
  const [selectedId, selectAgent] = useState<string>()
  const reduced = useReducedMotion()
  const visible = usePageVisibility()
  const hostPlayback = useSyncExternalStore(host.subscribe, host.getSnapshot)
  const running = visible && !paused && !hostPlayback.paused
  const motion: MotionMode = !running ? 'paused' : reduced ? 'reduced' : 'animated'
  const selected = snapshot.agents.find(({ id }) => id === selectedId)
  const selectedStatus = selected && presentStatus(snapshot.connection, selected)

  useEffect(() => {
    if (running) return source.subscribe(setSnapshot)
  }, [running, source])

  return (
    <main className="wallpaper" data-motion={motion === 'animated' ? 'on' : 'off'}>
      <header className="hero">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true"><i /><i /><i /></span>
          <div>
            <h1>Agent Living Lab</h1>
            <p>Live Operations</p>
          </div>
        </div>
        <div className="tools">
          <span className="mode"><i aria-hidden="true" /> {useCore ? 'Core status' : 'Mock simulation'} · {snapshot.connection}</span>
          <button className="playback" type="button" onClick={() => setPaused((current) => !current)}>
            <span className={paused ? 'play-icon' : 'pause-icon'} aria-hidden="true" />
            {paused ? 'Resume' : 'Pause'}
          </button>
        </div>
      </header>

      <section className="stage" aria-label="Isometric model of control, workspace, server and lounge">
        <SceneBoundary>
          <LabScene snapshot={snapshot} motion={motion} fps={Math.min(hostPlayback.fps, 15)} />
        </SceneBoundary>
      </section>

      <section className="activity" aria-label="Agent activity">
        {useCore && <WorkerOperations running={running} />}
        {selected && selectedStatus && (
          <div className="agent-detail" id="agent-detail">
            <strong>{selected.label}</strong>
            <span>{selectedStatus.label} · {roomLabels[selected.roomId]}</span>
            <span>{selected.activity}</span>
            {selected.taskId && <span>Task {selected.taskId}</span>}
            {selected.runId && <span>Run {selected.runId}</span>}
          </div>
        )}
        {useCore && snapshot.connection === 'connected' && snapshot.agents.length === 0 && (
          <p>No projects are configured for the wallpaper.</p>
        )}
        <ul className="agents">
          {snapshot.agents.map((agent) => {
            const { status, label, glyph } = presentStatus(snapshot.connection, agent)
            return (
              <li className="agent-card" data-status={status} key={agent.id}>
                <div className="agent-avatar" data-agent={agent.id} aria-hidden="true">{agent.label[0]}</div>
                <div className="agent-copy">
                  <h2>
                    <button className="agent-select" type="button" aria-pressed={selectedId === agent.id}
                      aria-controls={selected ? 'agent-detail' : undefined}
                      onClick={() => selectAgent((current) => current === agent.id ? undefined : agent.id)}>
                      {agent.label}
                    </button>
                  </h2>
                  <p>{agent.activity}</p>
                </div>
                <div className="agent-meta">
                  <span className="status"><i className="status-symbol" aria-hidden="true">{glyph}</i>{label}</span>
                  <span>{roomLabels[agent.roomId]}</span>
                </div>
              </li>
            )
          })}
        </ul>
      </section>
    </main>
  )
}

createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>)
