import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  server: {
    host: '127.0.0.1',
    strictPort: true,
    proxy: {
      // Preserve the browser's Host so it matches Origin in the backend check.
      '/api': { target: 'http://127.0.0.1:8765', changeOrigin: false },
    },
  },
})
