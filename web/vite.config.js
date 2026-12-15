import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// The build lands inside the Python package so `vibedapps serve` can serve it
// without Node at runtime. `npm run dev` proxies /api to a running server.
export default defineConfig({
  plugins: [react()],
  build: {
    outDir: '../vibedapps/web/static',
    emptyOutDir: true,
  },
  server: {
    proxy: {
      '/api': 'http://127.0.0.1:8000',
    },
  },
})
