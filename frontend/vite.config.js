import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// В режиме разработки запросы к API проксируются на бэкенд FastAPI
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': 'http://localhost:8000',
      '/go': 'http://localhost:8000',
      '/webhooks': 'http://localhost:8000',
    },
  },
})
