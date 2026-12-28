import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

const backend = process.env.MEDSTORY_BACKEND_URL ?? 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': backend,
      '/media': backend,
      '/docs': backend,
      '/openapi.json': backend,
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: './src/testSetup.ts',
  },
})
