import { defineConfig, type Plugin } from 'vite'
import react from '@vitejs/plugin-react'

function staticMediaCachePlugin(): Plugin {
  return {
    name: 'dineflow-media-cache-headers',
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        if (req.url && (req.url.startsWith('/food-images/') || req.url.startsWith('/food/'))) {
          res.setHeader('Cache-Control', 'public, max-age=604800')
        }
        next()
      })
    },
    configurePreviewServer(server) {
      server.middlewares.use((req, res, next) => {
        if (req.url && (req.url.startsWith('/food-images/') || req.url.startsWith('/food/'))) {
          res.setHeader('Cache-Control', 'public, max-age=604800')
        }
        next()
      })
    },
  }
}

export default defineConfig({
  plugins: [react(), staticMediaCachePlugin()],
  server: { port: 5173, host: '0.0.0.0' },
  build: {
    rollupOptions: {
      output: {
        manualChunks: {
          'vendor-react': ['react', 'react-dom', 'react-router-dom'],
          'vendor-motion': ['framer-motion'],
          'vendor-icons': ['lucide-react'],
        },
      },
    },
  },
})
