import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import cesium from 'vite-plugin-cesium'

export default defineConfig({
  plugins: [react(), tailwindcss(), cesium()],
  build: {
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (!id.includes('node_modules')) return undefined
          if (id.includes('/react/') || id.includes('/react-dom/')) return 'react'
          if (id.includes('/mapbox-gl/')) return 'maps'
          if (id.includes('/recharts/')) return 'charts'
          if (id.includes('/react-markdown/') || id.includes('/remark-gfm/')) return 'markdown'
          if (id.includes('/socket.io-client/')) return 'realtime'
          return undefined
        },
      },
    },
  },
  server: {
    port: 5173,
    allowedHosts: ['.ngrok-free.app', '.ngrok-free.dev'],
    proxy: {
      '/api': 'http://localhost:3000',
      '/jurnal': 'http://localhost:3000',
      '/images': 'http://localhost:3000',
      '/ai-api': {
        target: 'http://localhost:8000',
        rewrite: (path) => path.replace(/^\/ai-api/, '/api'),
      },
      '/socket.io': {
        target: 'http://localhost:3000',
        ws: true,
      },
    },
  },
})
