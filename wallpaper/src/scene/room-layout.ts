import type { RoomId } from '../scene-state'

export const roomPositions: Record<RoomId, readonly [number, number]> = {
  control: [-2.67, -2.42],
  workspace: [2.67, -2.42],
  server: [-2.67, 2.42],
  lounge: [2.67, 2.42],
}
