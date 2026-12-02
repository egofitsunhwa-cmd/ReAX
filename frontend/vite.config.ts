/// <reference types="vitest/config" />
import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';

// 개발 서버는 /api 요청을 백엔드로 넘긴다 (CORS 설정 없이 동작). 대상은 VITE_API_TARGET 으로 바꾼다.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '');
  return {
    plugins: [react()],
    server: {
      port: 5173,
      proxy: { '/api': { target: env.VITE_API_TARGET || 'http://127.0.0.1:8001', changeOrigin: true } },
    },
    test: { environment: 'jsdom', globals: true, setupFiles: ['./src/test/setup.ts'], css: false },
  };
});
