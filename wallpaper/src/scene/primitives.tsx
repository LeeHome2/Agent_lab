export type Vec3 = [number, number, number]

export function Block({ at, size, color, light = false }: {
  at: Vec3
  size: Vec3
  color: string
  light?: boolean
}) {
  return (
    <mesh position={at}>
      <boxGeometry args={size} />
      {light ? <meshBasicMaterial color={color} /> : <meshStandardMaterial color={color} roughness={0.82} />}
    </mesh>
  )
}

export function Column({ at, radius, height, color, top = radius, sides = 12 }: {
  at: Vec3
  radius: number
  height: number
  color: string
  top?: number
  sides?: number
}) {
  return (
    <mesh position={at}>
      <cylinderGeometry args={[top, radius, height, sides]} />
      <meshStandardMaterial color={color} roughness={0.85} />
    </mesh>
  )
}

export function Plant({ x, z }: { x: number; z: number }) {
  return (
    <group position={[x, 0, z]}>
      <Column at={[0, 0.2, 0]} radius={0.15} top={0.21} height={0.23} color="#aa7058" />
      <Column at={[0, 0.38, 0]} radius={0.018} height={0.27} color="#537457" />
      <mesh position={[0, 0.58, 0]}>
        <icosahedronGeometry args={[0.24, 0]} />
        <meshStandardMaterial color="#698574" roughness={1} />
      </mesh>
      <mesh position={[0.15, 0.42, -0.07]}>
        <icosahedronGeometry args={[0.16, 0]} />
        <meshStandardMaterial color="#88a482" roughness={1} />
      </mesh>
    </group>
  )
}

export function Monitor({ x, z, display = '#70b9a6' }: {
  x: number
  z: number
  display?: string
}) {
  return (
    <group position={[x, 0, z]}>
      <Block at={[0, 0.68, 0]} size={[0.32, 0.045, 0.24]} color="#46524f" />
      <Block at={[0, 0.8, 0]} size={[0.07, 0.27, 0.08]} color="#46524f" />
      <Block at={[0, 0.94, 0]} size={[0.69, 0.4, 0.07]} color="#2c3736" />
      <Block at={[0, 0.94, 0.041]} size={[0.59, 0.3, 0.012]} color={display} light />
      <Block at={[-0.11, 0.98, 0.052]} size={[0.29, 0.035, 0.008]} color="#253f3d" light />
      <Block at={[-0.19, 0.91, 0.052]} size={[0.13, 0.022, 0.008]} color="#e0e4bd" light />
    </group>
  )
}

export function Table({ x, z, width, depth, color = '#c8a37c' }: {
  x: number
  z: number
  width: number
  depth: number
  color?: string
}) {
  return (
    <group position={[x, 0, z]}>
      <Block at={[0, 0.63, 0]} size={[width, 0.12, depth]} color={color} />
      {[-1, 1].map((side) => (
        <Block key={side} at={[side * (width / 2 - 0.14), 0.32, 0]}
          size={[0.09, 0.52, depth - 0.18]} color="#5c6057" />
      ))}
    </group>
  )
}

export function Chair({ x, z, color }: { x: number; z: number; color: string }) {
  return (
    <group position={[x, 0, z]}>
      <Block at={[0, 0.3, 0]} size={[0.48, 0.12, 0.46]} color={color} />
      <Block at={[0, 0.47, 0.19]} size={[0.48, 0.37, 0.11]} color={color} />
      <Column at={[0, 0.17, 0]} radius={0.055} height={0.22} color="#4b514c" />
      <Block at={[0, 0.08, 0]} size={[0.49, 0.06, 0.47]} color="#4b514c" />
    </group>
  )
}
