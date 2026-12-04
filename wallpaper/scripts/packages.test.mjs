import assert from 'node:assert/strict'
import { readFile, readdir, stat } from 'node:fs/promises'
import { basename, join, relative } from 'node:path'
import { test } from 'node:test'
import { fileURLToPath } from 'node:url'

const dist = fileURLToPath(new URL('../dist/', import.meta.url))
const assets = JSON.parse(await readFile(join(dist, '.vite', 'manifest.json'), 'utf8'))
const gallerySource = JSON.parse(await readFile(new URL('../src/gallery/gallery-manifest.json', import.meta.url), 'utf8'))

for (const [role, entry] of [['gallery', 'gallery.html'], ['live', 'index.html']]) {
  test(`${role} package contains its HTML and reachable chunks`, async () => {
    const root = join(dist, role)
    const html = await readFile(join(root, 'index.html'), 'utf8')
    assert.equal(html, await readFile(join(dist, entry), 'utf8'))
    for (const [, url] of html.matchAll(/\b(?:src|href)="([^"]+)"/g)) {
      if (url.startsWith('data:')) continue
      assert.match(url, /^\.\//, url)
      assert.ok(!(relative(root, join(root, url)).startsWith('..')), url)
      assert.ok((await stat(join(root, url))).isFile(), url)
    }
    const sibling = entry === 'index.html' ? 'gallery.html' : 'index.html'
    assert.ok(!(await readdir(join(root, 'assets'))).includes(basename(assets[sibling].file)))
  })
}

test('gallery artwork is present and package stays within 5 MiB', async () => {
  const root = join(dist, 'gallery')
  const localImages = [gallerySource.background, ...gallerySource.labs.flatMap(({ overlay }) => overlay ? [overlay] : [])]
  for (const source of localImages) assert.ok((await stat(join(root, source))).isFile(), source)
  const files = await readdir(root, { recursive: true, withFileTypes: true })
  const sizes = await Promise.all(files.filter((file) => file.isFile())
    .map(async (file) => (await stat(join(file.parentPath, file.name))).size))
  assert.ok(sizes.reduce((total, size) => total + size, 0) <= 5 * 1024 * 1024)
})
