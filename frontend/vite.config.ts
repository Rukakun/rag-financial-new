import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'

// 固定浏览器来源，保留 Origin 供后端校验。
export default defineConfig({
  plugins: [vue()],
  server: {
    host: '127.0.0.1', port: 5173, strictPort: true,
    proxy: { '/api/v1': 'http://127.0.0.1:8000' },
  },
})
