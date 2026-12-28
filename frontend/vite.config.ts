import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

const backend = process.env.MEDSTORY_BACKEND_URL ?? 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [
    react(),
    {
      // React Router uses a localhost base for non-browser history. Use the actual browser origin.
      name: 'browser-navigation-origin',
      apply: 'build',
      transform(code, id) {
        if (id.includes('/react-router/dist/') && code.includes('"http://localhost"')) {
          return code.replaceAll('"http://localhost"', 'window.location.origin')
        }
      },
    },
  ],
  cacheDir: process.env.MEDSTORY_VITE_CACHE,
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
