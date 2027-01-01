// PROTOTYPE - throwaway. Keeps its own cache, so it does not disturb the app's dev server.
import { mergeConfig } from 'vite';
import app from '../../vite.config.ts';

export default mergeConfig(app, {
  cacheDir: 'node_modules/.vite-prototype-citations',
  server: { port: 5199, strictPort: true },
});
