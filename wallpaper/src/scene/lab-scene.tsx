import { Canvas, useFrame, useThree } from '@react-three/fiber'
import { useEffect, useLayoutEffect, useMemo, useRef } from 'react'
import type { RefObject } from 'react'
import { Group, OrthographicCamera, Vector3 } from 'three'
import { presentStatus, roomLabels } from '../scene-state'
import type { RoomId, SceneAgent, SceneSnapshot } from '../scene-state'
import { Block, Column } from './primitives'
import type { Vec3 } from './primitives'
import { roomPositions } from './room-layout'
import { ControlRoom, LoungeRoom, ServerRoom, WorkspaceRoom } from './rooms'

const MAX_FPS = 20
const characterColors: Record<string, string> = {
  atlas: '#70ac9b',
  relay: '#83acbf',
  nova: '#cb9b71',
}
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

function FramePacer({ animated }: { animated: boolean }) {
  const invalidate = useThree((state) => state.invalidate)
  useEffect(() => {
    if (!animated) return
    const timer = window.setInterval(invalidate, 1000 / MAX_FPS)
    return () => window.clearInterval(timer)
  }, [animated, invalidate])
  return null
}

function agentPosition(agent: SceneAgent): Vec3 {
  const [x, z] = roomPositions[agent.roomId]
  const [dx, dz] = positions[agent.id] ?? [0, 0]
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

function Character({ agent, connection, animated }: {
  agent: SceneAgent
  connection: SceneSnapshot['connection']
  animated: boolean
}) {
  const { status } = presentStatus(connection, agent)
  const identity = characterColors[agent.id] ?? '#a4afa9'
  const body = useRef<Group>(null)
  const phase = useRef(0)

  useFrame((_state, delta) => {
    if (!body.current || !animated || status !== 'working') return
    phase.current += Math.min(delta, 0.08)
    body.current.position.y = Math.sin(phase.current * 3) * 0.034
  })

  return (
    <group position={agentPosition(agent)}>
      <Column at={[0, 0.02, 0]} radius={0.3} height={0.037} color="#394a43" sides={18} />
      <group ref={body} rotation={[0, -0.36, 0]}>
        <Block at={[-0.105, 0.13, 0.03]} size={[0.145, 0.24, 0.205]} color="#444d49" />
        <Block at={[0.105, 0.13, 0.03]} size={[0.145, 0.24, 0.205]} color="#444d49" />
        <Block at={[0, 0.41, 0]} size={[0.41, 0.39, 0.29]} color={identity} />
        <Block at={[-0.25, 0.42, 0.015]} size={[0.12, 0.29, 0.16]} color={identity} />
        <Block at={[0.25, 0.42, 0.015]} size={[0.12, 0.29, 0.16]} color={identity} />
        <Block at={[0, 0.745, 0]} size={[0.32, 0.28, 0.29]} color="#ddc4a2" />
        <Block at={[0, 0.895, -0.025]} size={[0.35, 0.07, 0.32]} color="#4c5650" />
        <Block at={[0, 0.763, 0.15]} size={[0.22, 0.048, 0.022]} color="#4d6059" />
      </group>
    </group>
  )
}

const rooms = Object.keys(roomLabels) as RoomId[]

export function LabScene({ snapshot, animated }: { snapshot: SceneSnapshot; animated: boolean }) {
  const layer = useRef<HTMLDivElement>(null)
  const anchors = useMemo(() => {
    const map = new Map<string, Vec3>()
    for (const room of rooms) {
      const [x, z] = roomPositions[room]
      map.set('room:' + room, [x + 0.94, 0.12, z + 1.99])
    }
    for (const agent of snapshot.agents) {
      const [x, y, z] = agentPosition(agent)
      map.set('agent:' + agent.id, [x, y + 1.19, z + 0.03])
    }
    return map
  }, [snapshot.agents])

  return (
    <div className="scene-view">
      <Canvas orthographic frameloop="demand" dpr={[1, 1.5]}
        gl={{ antialias: true, powerPreference: 'low-power' }}
        camera={{ position: [13, 11, 15], near: 0.1, far: 70 }}
        fallback={<p className="scene-fallback">WebGL is unavailable. The simulated activity is shown below.</p>}>
        <SceneCamera />
        <FramePacer animated={animated} />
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
          <Character key={agent.id} agent={agent} connection={snapshot.connection} animated={animated} />
        ))}
      </Canvas>
      <div className="scene-labels" ref={layer} aria-hidden="true">
        {rooms.map((room) => (
          <span className="room-tag" data-pin={'room:' + room} key={room}>{roomLabels[room]}</span>
        ))}
        {snapshot.agents.map((agent) => (
          <span className="scene-agent-label" data-pin={'agent:' + agent.id} key={agent.id}
            data-status={presentStatus(snapshot.connection, agent).status}>
            <i />{agent.label}
          </span>
        ))}
      </div>
    </div>
  )
}
