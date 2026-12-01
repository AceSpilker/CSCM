import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'
import tailwindcss from '@tailwindcss/vite'

// docs/frontend.html：开发端口 3007，/api 代理到后端 8010。
// VITE_BASE_URL：部署前缀（二级路径部署，如 UAMP 统一入口 /cscm/），生产在 .env.production 里配置；
// 只影响构建产物里的资源 URL，开发态保持根路径。
export default defineConfig(({mode}) => {
  const env = loadEnv(mode, process.cwd(), '')
  return {
    base: env.VITE_BASE_URL || '/',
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
  }
})
