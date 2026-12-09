import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

export default defineConfig({
    plugins: [react(), tailwindcss()],
    server: {
        host: true,
        port: 5173,
        strictPort: true,
        proxy: {
            '/api': { target: 'http://192.168.1.33:8000', changeOrigin: false },
            '/media': { target: 'http://192.168.1.33:8000', changeOrigin: false },
        },
    },
});
