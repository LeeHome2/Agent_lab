import { fileURLToPath } from 'node:url'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  base: './',
  plugins: [react()],
  build: {
    manifest: true,
    rolldownOptions: {
      input: [fileURLToPath(new URL('./index.html', import.meta.url)),
        fileURLToPath(new URL('./gallery.html', import.meta.url))],
    },
  },
})
