import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
export default defineConfig({ plugins: [react(), tailwindcss()], server: { host: '192.168.1.36', port: 5173, strictPort: true, proxy: { '/api': { target: 'http://192.168.1.36:8000', changeOrigin: false }, '/media': { target: 'http://192.168.1.36:8000', changeOrigin: false } } } });
