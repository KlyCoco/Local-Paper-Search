import { defineConfig, loadEnv } from 'vite';
import vue from '@vitejs/plugin-vue';

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '');
  const proxy = {
    '/api/v1': { target: env.PAPER_SEARCH_BACKEND || 'http://127.0.0.1:8000' }
  };

  return {
    plugins: [vue()],
    server: { proxy },
    preview: { proxy },
    test: { environment: 'jsdom' }
  };
});
