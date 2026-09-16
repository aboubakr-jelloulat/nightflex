import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 3000,
    proxy: {
      // Browse requests are served by the API Gateway; keep existing auth/profile
      // development routing untouched below.
      '/api/movies': {
        target: 'http://localhost:8008',
        changeOrigin: true,
      },
      '/api/torrents': {
        target: 'http://localhost:8008',
        changeOrigin: true,
      },
      '/api/social': {
        target: 'http://localhost:8008',
        changeOrigin: true,
      },
      '/api': {
        target: 'http://localhost:8002',
        changeOrigin: true,
      },
    },
  },
})
