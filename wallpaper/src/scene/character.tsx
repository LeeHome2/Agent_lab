import { useFrame } from '@react-three/fiber'
import { useRef } from 'react'
import type { Group } from 'three'
import { advanceMotion, startMotion } from '../character-motion'
import type { MotionMode } from '../character-motion'
import type { DisplayStatus } from '../scene-state'
import { Block, Column } from './primitives'
import type { Vec3 } from './primitives'

const identities: Record<string, { color: string; beat: number }> = {
  atlas: { color: '#70ac9b', beat: 0 },
  relay: { color: '#83acbf', beat: 0.41 },
  nova: { color: '#cb9b71', beat: 0.78 },
}
const fallbackIdentity = { color: '#a4afa9', beat: 0 }
const ringColors: Partial<Record<DisplayStatus, string>> = {
  working: '#91bb9d',
  completed: '#a6dce2',
  failed: '#dc9a88',
  queued: '#e1bb84',
}

export function Character({ id, status, position, mode }: {
  id: string
  status: DisplayStatus
  position: Vec3
  mode: MotionMode
}) {
  const identity = identities[id] ?? fallbackIdentity
  const ring = ringColors[status]
  const body = useRef<Group>(null)
  const head = useRef<Group>(null)
  const left = useRef<Group>(null)
  const right = useRef<Group>(null)
  const motion = useRef(startMotion(status))

  useFrame((_state, delta) => {
    if (!body.current || !head.current || !left.current || !right.current) return
    motion.current = advanceMotion(motion.current, status, Math.min(delta, 0.08), mode, identity.beat)
    const pose = motion.current.pose
    body.current.position.y = pose.lift
    body.current.rotation.set(pose.lean, -0.36 + pose.turn, 0)
    head.current.rotation.set(pose.gaze, pose.lookSide, 0)
    left.current.rotation.set(pose.leftArm, 0, -pose.spread)
    right.current.rotation.set(pose.rightArm, 0, pose.spread)
  })

  return (
    <group position={position}>
      <Column at={[0, 0.02, 0]} radius={0.3} height={0.037} color="#394a43" sides={18} />
      {ring && (
        <mesh position={[0, 0.043, 0]} rotation={[-Math.PI / 2, 0, 0]}>
          <ringGeometry args={[0.245, 0.294, 24]} />
          <meshBasicMaterial color={ring} />
        </mesh>
      )}
      <group ref={body}>
        <Block at={[-0.105, 0.13, 0.03]} size={[0.145, 0.24, 0.205]} color="#444d49" />
        <Block at={[0.105, 0.13, 0.03]} size={[0.145, 0.24, 0.205]} color="#444d49" />
        <Block at={[0, 0.41, 0]} size={[0.41, 0.39, 0.29]} color={identity.color} />
        <group ref={left} position={[-0.25, 0.57, 0.015]}>
          <Block at={[0, -0.15, 0]} size={[0.12, 0.30, 0.16]} color={identity.color} />
        </group>
        <group ref={right} position={[0.25, 0.57, 0.015]}>
          <Block at={[0, -0.15, 0]} size={[0.12, 0.30, 0.16]} color={identity.color} />
        </group>
        <group ref={head} position={[0, 0.60, 0]}>
          <Block at={[0, 0.145, 0]} size={[0.32, 0.28, 0.29]} color="#ddc4a2" />
          <Block at={[0, 0.295, -0.025]} size={[0.35, 0.07, 0.32]} color="#4c5650" />
          <Block at={[0, 0.163, 0.15]} size={[0.22, 0.048, 0.022]} color="#4d6059" />
        </group>
      </group>
    </group>
  )
}
