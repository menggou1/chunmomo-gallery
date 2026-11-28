import { defineConfig } from 'vite';
export default defineConfig(({ mode }) => ({
  base: '/chunmomo-gallery/',
  publicDir: mode === 'integration' ? 'tests/fixtures/public' : 'public',
}));
