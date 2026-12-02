import type { ReactNode } from 'react'
import type { RoomId } from '../scene-state'
import { Block, Chair, Column, Monitor, Plant, Table } from './primitives'
import { roomPositions } from './room-layout'

const WIDTH = 5.15
const DEPTH = 4.65
const WALL = '#c3c4ad'

const roomStyle: Record<RoomId, { floor: string; accent: string }> = {
  control: { floor: '#557f73', accent: '#9fc7ab' },
  workspace: { floor: '#897851', accent: '#e0bd7c' },
  server: { floor: '#516879', accent: '#a9c9d0' },
  lounge: { floor: '#896c60', accent: '#d6a083' },
}

function RoomShell({ id, children }: { id: RoomId; children: ReactNode }) {
  const [x, z] = roomPositions[id]
  const { floor, accent } = roomStyle[id]
  const back = z < 0
  const left = x < 0
  return (
    <group position={[x, 0, z]}>
      <Block at={[0, -0.12, 0]} size={[WIDTH, 0.31, DEPTH]} color="#3b4741" />
      <Block at={[0, 0.015, 0]} size={[WIDTH - 0.035, 0.10, DEPTH - 0.035]} color={floor} />
      <Block at={[0, 0.065, 2.2]} size={[4.94, 0.025, 0.045]} color={accent} />
      <Block at={[2.48, 0.065, 0]} size={[0.05, 0.025, 4.4]} color={accent} />
      {back ? (
        <>
          <Block at={[0, 0.61, -2.24]} size={[5.13, 1.1, 0.15]} color={WALL} />
          <Block at={[0, 1.17, -2.24]} size={[5.13, 0.055, 0.20]} color={accent} />
          <Block at={[-2.2, 0.35, -2.14]} size={[0.61, 0.40, 0.06]} color={floor} />
        </>
      ) : (
        <Block at={[-1.63, 0.32, -2.22]} size={[1.79, 0.53, 0.15]} color={WALL} />
      )}
      {left ? (
        <>
          <Block at={[-2.51, 0.59, 0]} size={[0.15, 1.04, DEPTH]} color={WALL} />
          <Block at={[-2.51, 1.13, 0]} size={[0.19, 0.05, DEPTH]} color={accent} />
        </>
      ) : (
        <Block at={[-2.49, 0.26, -1.57]} size={[0.13, 0.42, 1.33]} color={WALL} />
      )}
      {children}
    </group>
  )
}

export function ControlRoom() {
  return (
    <RoomShell id="control">
      <Block at={[0.25, 0.071, -0.64]} size={[2.4, 0.02, 2.04]} color="#749487" />
      <Table x={0.1} z={-1.27} width={3.14} depth={0.74} color="#b2b39a" />
      {[-0.94, 0.1, 1.14].map((x) => <Monitor key={x} x={x} z={-1.4} display="#7cb6a3" />)}
      <Chair x={0.61} z={-0.52} color="#315c56" />
      <Block at={[1.25, 0.7, -1.03]} size={[0.39, 0.045, 0.21]} color="#544e43" />
      <Block at={[-1.79, 0.3, 0.18]} size={[0.65, 0.47, 0.77]} color="#ac8d6e" />
      <Block at={[-1.78, 0.55, 0.18]} size={[0.68, 0.05, 0.8]} color="#d1af81" />
      <Plant x={1.99} z={-1.7} />
    </RoomShell>
  )
}

export function WorkspaceRoom() {
  return (
    <RoomShell id="workspace">
      <Block at={[-0.27, 0.071, -0.48]} size={[2.8, 0.02, 2.15]} color="#a19067" />
      <Table x={-0.12} z={-0.91} width={2.9} depth={0.99} />
      <Monitor x={-0.94} z={-1.06} display="#a7c6a3" />
      <Monitor x={0.24} z={-1.06} display="#94b8af" />
      <Chair x={-0.93} z={-0.17} color="#4a5651" />
      <Chair x={0.5} z={-0.17} color="#5d6960" />
      <Block at={[1.0, 0.705, -0.67]} size={[0.55, 0.02, 0.34]} color="#efdbac" />
      <Block at={[1.82, 0.34, -1.41]} size={[0.53, 0.55, 0.71]} color="#d7c5a7" />
      <Block at={[1.82, 0.57, -1.04]} size={[0.30, 0.035, 0.08]} color="#737465" />
      <Plant x={1.91} z={0.92} />
      <Block at={[-1.58, 0.57, -2.13]} size={[0.72, 0.54, 0.09]} color="#d8ba81" />
      <Block at={[-1.58, 0.57, -2.08]} size={[0.58, 0.4, 0.025]} color="#e1cda2" />
    </RoomShell>
  )
}

function Rack({ x, z, variant }: { x: number; z: number; variant: number }) {
  return (
    <group position={[x, 0, z]}>
      <Block at={[0, 0.62, 0]} size={[0.74, 1.12, 0.64]} color="#34454b" />
      <Block at={[0, 1.2, 0]} size={[0.77, 0.055, 0.66]} color="#829ca0" />
      {[0.25, 0.43, 0.61, 0.79, 0.97].map((height, index) => (
        <group key={height} position={[0, height, 0.333]}>
          <Block at={[0, 0, 0]} size={[0.62, 0.115, 0.035]} color="#536972" />
          <Block at={[-0.135, 0, 0.024]} size={[0.32, 0.025, 0.013]} color="#2d4249" />
          <Block at={[0.21, 0, 0.027]} size={[0.043, 0.036, 0.015]} light
            color={(variant + index) % 4 === 0 ? '#dfa15e' : '#9fdec2'} />
        </group>
      ))}
    </group>
  )
}

export function ServerRoom() {
  return (
    <RoomShell id="server">
      <Block at={[-0.15, 0.07, 0.19]} size={[3.64, 0.025, 3.06]} color="#678390" />
      <Block at={[-0.1, 0.085, -0.24]} size={[3.56, 0.03, 0.075]} color="#b7ab72" />
      {[-1.68, -0.78, 0.12, 1.02].map((x, index) => (
        <Rack key={x} x={x} z={-1.23} variant={index} />
      ))}
      <Block at={[1.75, 0.28, -0.47]} size={[0.49, 0.39, 0.57]} color="#90a3a1" />
      <Block at={[1.75, 0.5, -0.47]} size={[0.51, 0.055, 0.59]} color="#ced0ba" />
    </RoomShell>
  )
}

export function LoungeRoom() {
  const textile = '#b77860'
  return (
    <RoomShell id="lounge">
      <Block at={[-0.29, 0.076, -0.18]} size={[3.0, 0.026, 2.14]} color="#c4a489" />
      <Block at={[-0.47, 0.29, -1.3]} size={[2.47, 0.43, 0.77]} color={textile} />
      <Block at={[-0.47, 0.58, -1.61]} size={[2.47, 0.42, 0.21]} color={textile} />
      {[-1.38, -0.48, 0.43].map((x) => (
        <Block key={x} at={[x, 0.52, -1.26]} size={[0.73, 0.18, 0.49]} color="#d2a082" />
      ))}
      <Block at={[-1.7, 0.49, -1.3]} size={[0.17, 0.40, 0.76]} color={textile} />
      <Block at={[0.76, 0.49, -1.3]} size={[0.17, 0.40, 0.76]} color={textile} />
      <Column at={[-0.35, 0.23, -0.31]} radius={0.41} height={0.12} color="#bea185" />
      <Column at={[-0.35, 0.14, -0.31]} radius={0.12} height={0.16} color="#745a48" />
      <Block at={[-0.48, 0.309, -0.27]} size={[0.19, 0.025, 0.15]} color="#567a74" />
      <Column at={[0.98, 0.19, -0.77]} radius={0.23} height={0.23} color="#967a70" />
      <Plant x={1.80} z={-1.38} />
      <Plant x={-1.8} z={0.93} />
    </RoomShell>
  )
}
