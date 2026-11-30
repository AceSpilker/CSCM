import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import tailwindcss from '@tailwindcss/vite'

// docs/frontend.html：开发端口 3007，/api 代理到后端 8010
export default defineConfig({
  plugins: [vue(), tailwindcss()],
  server: {
    port: 3007,
    host: '127.0.0.1',
    proxy: {
      '/api': { target: 'http://127.0.0.1:8010', changeOrigin: true },
      '/media': { target: 'http://127.0.0.1:8010', changeOrigin: true },
    },
  },
  resolve: { alias: { '@': '/src' } },
})
