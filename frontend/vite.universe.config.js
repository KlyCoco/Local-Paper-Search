import { fileURLToPath } from 'node:url';
import { defineConfig, mergeConfig } from 'vite';
import appConfig from './vite.config.js';

export default defineConfig(env => mergeConfig(appConfig(env), {
  build: {
    outDir: 'dist/knowledge-universe',
    rollupOptions: {
      input: {
        universe: fileURLToPath(new URL('./knowledge-universe.html', import.meta.url)),
        library: fileURLToPath(new URL('./index.html', import.meta.url))
      }
    }
  }
}));
