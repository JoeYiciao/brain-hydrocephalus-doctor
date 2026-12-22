import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const DEFAULT_DEV_PORT = 5174;

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: DEFAULT_DEV_PORT,
    strictPort: true,
  },
})
