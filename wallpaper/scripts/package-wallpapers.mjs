import { cp, mkdir, readFile } from 'node:fs/promises'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const dist = fileURLToPath(new URL('../dist/', import.meta.url))
const manifest = JSON.parse(await readFile(join(dist, '.vite', 'manifest.json'), 'utf8'))

for (const { folder, entry } of [
  { folder: 'gallery', entry: 'gallery.html' },
  { folder: 'live', entry: 'index.html' },
]) {
  const output = join(dist, folder)
  const files = new Set()
  const visited = new Set()

  function collect(key) {
    if (visited.has(key)) return
    visited.add(key)
    const chunk = manifest[key]
    if (!chunk) throw new Error(`Missing emitted chunk: ${key}`)
    for (const file of [chunk.file, ...(chunk.css ?? []), ...(chunk.assets ?? [])]) files.add(file)
    for (const dependency of [...(chunk.imports ?? []), ...(chunk.dynamicImports ?? [])]) collect(dependency)
  }

  collect(entry)
  await mkdir(output, { recursive: true })
  for (const file of files) {
    const destination = join(output, file)
    await mkdir(dirname(destination), { recursive: true })
    await cp(join(dist, file), destination)
  }
  if (folder === 'gallery') {
    await cp(join(dist, 'gallery-art'), join(output, 'gallery-art'), { recursive: true })
  }
  await cp(join(dist, entry), join(output, 'index.html'))
}
