import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/auth': 'http://127.0.0.1:8001',
      '/mcp': 'http://127.0.0.1:8001',
      '/restaurants': 'http://127.0.0.1:8001',
      '/dishes': 'http://127.0.0.1:8001',
      '/users': 'http://127.0.0.1:8001',
      '/search': 'http://127.0.0.1:8001',
      '/cart': 'http://127.0.0.1:8001',
      '/orders': 'http://127.0.0.1:8001',
      '/genie': 'http://127.0.0.1:8001',
      '/remote-mcp': 'http://127.0.0.1:8002',
      '/health': 'http://127.0.0.1:8001',
    },
  },
})
