type Point = { readonly x: number; readonly y: number }
type Rectangle = Point & { readonly w: number; readonly h: number }

export interface GalleryLab {
  readonly id: string
  readonly label: string
  readonly anchor: Point
  readonly projectIds: readonly string[]
  readonly glow?: Rectangle
  readonly overlay?: string
}

export interface GalleryManifest {
  readonly version: 1
  readonly width: number
  readonly height: number
  readonly background: string
  readonly placeholder: boolean
  readonly asset: { readonly version: string; readonly credit: string; readonly license: string }
  readonly labs: readonly GalleryLab[]
}

const isRecord = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === 'object' && !Array.isArray(value)
const nonEmpty = (value: unknown): value is string => typeof value === 'string' && value.trim().length > 0
const normalized = (value: unknown): value is number =>
  typeof value === 'number' && Number.isFinite(value) && value >= 0 && value <= 1
const pixelSize = (value: unknown): value is number =>
  typeof value === 'number' && Number.isSafeInteger(value) && value > 0
const localImage = (value: unknown): value is string =>
  typeof value === 'string' && /^gallery-art\/(?:[a-z0-9_-]+\/)*[a-z0-9_-]+\.(?:svg|webp|png|jpe?g)$/i.test(value)
const point = (value: unknown): value is Point =>
  isRecord(value) && normalized(value.x) && normalized(value.y)
const rectangle = (value: unknown): value is Rectangle =>
  isRecord(value) && normalized(value.x) && normalized(value.y) &&
  normalized(value.w) && normalized(value.h) && value.w > 0 && value.h > 0 &&
  value.x + value.w <= 1 && value.y + value.h <= 1

function lab(value: unknown): value is GalleryLab {
  return isRecord(value) && typeof value.id === 'string' && /^[a-z][a-z0-9-]*$/.test(value.id) &&
    nonEmpty(value.label) && point(value.anchor) && Array.isArray(value.projectIds) &&
    value.projectIds.every(nonEmpty) && new Set(value.projectIds).size === value.projectIds.length &&
    (value.glow === undefined || rectangle(value.glow)) &&
    (value.overlay === undefined || localImage(value.overlay))
}

export function parseGalleryManifest(value: unknown): GalleryManifest | undefined {
  if (!isRecord(value) || value.version !== 1 || !pixelSize(value.width) || !pixelSize(value.height) ||
      !localImage(value.background) || typeof value.placeholder !== 'boolean' || !isRecord(value.asset) ||
      !nonEmpty(value.asset.version) || !nonEmpty(value.asset.credit) || !nonEmpty(value.asset.license) ||
      !Array.isArray(value.labs) || !value.labs.every(lab)) return undefined

  const labs: GalleryLab[] = value.labs
  if (new Set(labs.map(({ id }) => id)).size !== labs.length) return undefined
  return {
    version: 1, width: value.width, height: value.height, background: value.background,
    placeholder: value.placeholder,
    asset: { version: value.asset.version, credit: value.asset.credit, license: value.asset.license },
    labs,
  }
}
