import { Canvas, useFrame, useThree } from '@react-three/fiber'
import { useEffect, useLayoutEffect, useMemo, useRef } from 'react'
import type { RefObject } from 'react'
import { OrthographicCamera, Vector3 } from 'three'
import type { MotionMode } from '../character-motion'
import { presentStatus, roomLabels } from '../scene-state'
import type { RoomId, SceneAgent, SceneSnapshot } from '../scene-state'
import { Character } from './character'
import { Block } from './primitives'
import type { Vec3 } from './primitives'
import { roomPositions } from './room-layout'
import { ControlRoom, LoungeRoom, ServerRoom, WorkspaceRoom } from './rooms'

const positions: Record<string, readonly [number, number]> = {
  atlas: [-0.32, 0.65],
  relay: [-0.36, 0.58],
  nova: [0.48, 0.72],
}

function SceneCamera() {
  const { camera, size, invalidate } = useThree()
  useLayoutEffect(() => {
    if (!(camera instanceof OrthographicCamera)) return
    camera.zoom = Math.min(size.width / 16.7, size.height / 12)
    camera.lookAt(0, 0.33, 0)
    camera.updateMatrixWorld()
    camera.updateProjectionMatrix()
    invalidate()
  }, [camera, size.width, size.height, invalidate])
  return null
}

function FramePacer({ animated, fps }: { animated: boolean; fps: number }) {
  const invalidate = useThree((state) => state.invalidate)
  useEffect(() => {
    if (!animated) return
    const timer = window.setInterval(invalidate, 1000 / fps)
    return () => window.clearInterval(timer)
  }, [animated, fps, invalidate])
  return null
}

function agentPosition(agent: SceneAgent, index: number): Vec3 {
  const [x, z] = roomPositions[agent.roomId]
  const [dx, dz] = positions[agent.id] ?? [(index % 4 - 1.5) * 0.92, Math.floor(index / 4) * 0.92 - 0.25]
  return [x + dx, 0.07, z + dz]
}

function ProjectLabels({ layer, anchors }: {
  layer: RefObject<HTMLDivElement | null>
  anchors: ReadonlyMap<string, Vec3>
}) {
  const point = useMemo(() => new Vector3(), [])
  const invalidate = useThree((state) => state.invalidate)

  useLayoutEffect(() => invalidate(), [anchors, invalidate])

  useFrame(({ camera, size }) => {
    if (!layer.current) return
    for (const child of layer.current.children) {
      const label = child as HTMLElement
      const coordinates = anchors.get(label.dataset.pin ?? '')
      if (!coordinates) continue
      point.set(...coordinates).project(camera)
      const left = ((point.x + 1) * size.width / 2).toFixed(1) + 'px'
      const top = ((1 - point.y) * size.height / 2).toFixed(1) + 'px'
      if (label.style.left !== left) label.style.left = left
      if (label.style.top !== top) label.style.top = top
    }
  })

  return null
}

const rooms = Object.keys(roomLabels) as RoomId[]

export function LabScene({ snapshot, motion, fps }: { snapshot: SceneSnapshot; motion: MotionMode; fps: number }) {
  const layer = useRef<HTMLDivElement>(null)
  const { anchors, characterPositions } = useMemo(() => {
    const counts = new Map<RoomId, number>()
    const characterPositions = new Map<string, Vec3>()
    const map = new Map<string, Vec3>()
    for (const room of rooms) {
      const [x, z] = roomPositions[room]
      map.set('room:' + room, [x + 0.94, 0.12, z + 1.99])
    }
    for (const agent of snapshot.agents) {
      const index = counts.get(agent.roomId) ?? 0
      counts.set(agent.roomId, index + 1)
      const position = agentPosition(agent, index)
      characterPositions.set(agent.id, position)
      const [x, y, z] = position
      map.set('agent:' + agent.id, [x, y + 1.43, z + 0.03])
    }
    return { anchors: map, characterPositions }
  }, [snapshot.agents])

  return (
    <div className="scene-view">
      <Canvas orthographic frameloop="demand" dpr={[1, 1.5]}
        gl={{ antialias: true, powerPreference: 'low-power' }}
        camera={{ position: [13, 11, 15], near: 0.1, far: 70 }}
        fallback={<p className="scene-fallback">WebGL is unavailable. Activity is shown below.</p>}>
        <SceneCamera />
        <FramePacer animated={motion === 'animated'} fps={fps} />
        <ProjectLabels layer={layer} anchors={anchors} />
        <hemisphereLight args={['#fcf5dc', '#526865', 2.15]} />
        <directionalLight position={[3, 9, 6]} color="#fff0d3" intensity={2.0} />
        <directionalLight position={[-6, 3, -4]} color="#b8d8c9" intensity={0.55} />
        <Block at={[0, -0.43, 0]} size={[10.84, 0.36, 9.83]} color="#3d514a" />
        <Block at={[0, -0.66, 0]} size={[11.10, 0.13, 10.06]} color="#628071" />
        <ControlRoom />
        <WorkspaceRoom />
        <ServerRoom />
        <LoungeRoom />
        {snapshot.agents.map((agent) => (
          <Character key={agent.id} id={agent.id} position={characterPositions.get(agent.id)!}
            status={presentStatus(snapshot.connection, agent).status} mode={motion} />
        ))}
      </Canvas>
      <div className="scene-labels" ref={layer} aria-hidden="true">
        {rooms.map((room) => (
          <span className="room-tag" data-pin={'room:' + room} key={room}>{roomLabels[room]}</span>
        ))}
        {snapshot.agents.map((agent) => {
          const { status, glyph } = presentStatus(snapshot.connection, agent)
          return (
            <span className="scene-agent-label" data-pin={'agent:' + agent.id} key={agent.id} data-status={status}>
              <i className="status-symbol">{glyph}</i>{agent.label}
            </span>
          )
        })}
      </div>
    </div>
  )
}
