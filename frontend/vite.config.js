import { defineConfig } from 'vite';
import vue from '@vitejs/plugin-vue';
import { createMockMiddleware } from './dev/mock-api.mjs';

// VITE_LIVE=1 npm run dev  → Vite proxies /api to the live backend (default 127.0.0.1:18000)
// npm run dev               → dev-only mock middleware serves /api/v1 (no backend needed)
const LIVE = process.env.VITE_LIVE === '1';
const LIVE_TARGET = process.env.VITE_API_TARGET || 'http://127.0.0.1:18000';

// Dev-only mock API middleware. Nothing under dev/ is imported by src/, so the
// production bundle never contains fixture data. `npm run build` only emits
// static files under dist/ which call relative /api/v1.
function mockApiPlugin() {
  return {
    name: 'cpw-dev-mock-api',
    configureServer(server) {
      server.middlewares.use(createMockMiddleware());
    },
    configurePreviewServer(server) {
      server.middlewares.use(createMockMiddleware());
    },
  };
}

export default defineConfig({
  plugins: [vue(), ...(LIVE ? [] : [mockApiPlugin()])],
  base: './',
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy: LIVE ? { '/api': { target: LIVE_TARGET, changeOrigin: true } } : undefined,
  },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    assetsInlineLimit: 0,
    chunkSizeWarningLimit: 1600,
    rollupOptions: {
      output: {
        manualChunks: {
          echarts: ['echarts'],
          vue: ['vue'],
        },
      },
    },
  },
});
