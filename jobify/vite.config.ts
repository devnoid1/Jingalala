import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import {fileURLToPath} from 'node:url';
import {defineConfig} from 'vite';

export default defineConfig(({isSsrBuild}) => ({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      // `@/foo` -> `src/foo`
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  build: {
    sourcemap: false, // never ship source maps publicly; upload to Sentry in CI instead
    target: 'es2022',
    // The static pre-render build (vite build --ssr) keeps node_modules external, so it needs no vendor chunking.
    rolldownOptions: isSsrBuild ? undefined : {
      output: {
        // Chunk by how it is loaded, so a first visit downloads only what the page it lands on needs:
        //  - supabase: the auth SDK, only for sign-in / app routes and returning users (components/AuthGate.jsx);
        //  - react, motion: stable vendor files that stay cached across app deploys.
        codeSplitting: {
          groups: [
            { name: 'vendor-supabase', test: /node_modules[\/]@supabase[\/]/, priority: 30 },
            { name: 'vendor-react', test: /node_modules[\/](react|react-dom|react-router|react-router-dom|scheduler)[\/]/, priority: 20 },
            { name: 'vendor-motion', test: /node_modules[\/](motion|motion-dom|motion-utils|framer-motion)[\/]/, priority: 10 },
          ],
        },
      },
    },
  },
}));
