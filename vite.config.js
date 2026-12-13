import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { resolve } from 'path'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    watch: {
      ignored: [
        resolve(__dirname, 'backend'),
        resolve(__dirname, 'graph_output'),
        resolve(__dirname, 'user_tokens.json'),
        resolve(__dirname, '.fallback_encryption_key'),
        resolve(__dirname, '.fallback_encryption_key.tmp')
      ]
    },
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ''),
      },
    },
  },
})
