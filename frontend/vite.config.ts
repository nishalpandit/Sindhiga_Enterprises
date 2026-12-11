import https from 'node:https';
import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

export default defineConfig(({ mode }) => {
    const env = loadEnv(mode, process.cwd(), '');
    const backendUrl = (env.VITE_BACKEND_URL || 'https://sindhigaenterprise.brightcodeapp.com').replace(/\/+$/, '');
    const isHttps = backendUrl.startsWith('https://');

    const proxyOptions = {
        target: backendUrl,
        changeOrigin: true,
        secure: true,
        // Match servers that close connections (e.g. Apache + Passenger) so Node does not reuse dead keep-alive sockets.
        agent: isHttps ? new https.Agent({ keepAlive: false }) : undefined,
        timeout: 30000,
        proxyTimeout: 30000,
        cookieDomainRewrite: '',
        configure: (proxy: {
            on: (event: string, listener: (...args: unknown[]) => void) => void;
        }) => {
            proxy.on('proxyReq', (proxyReq: unknown) => {
                const req = proxyReq as { setHeader: (name: string, value: string) => void };
                req.setHeader('origin', backendUrl);
            });
            proxy.on('proxyRes', (proxyRes: unknown) => {
                const res = proxyRes as { headers?: Record<string, string | string[] | undefined> };
                const cookies = res.headers?.['set-cookie'];
                if (Array.isArray(cookies)) {
                    res.headers!['set-cookie'] = cookies.map(c =>
                        c.replace(/;\s*Secure/gi, '').replace(/;\s*SameSite=None/gi, '; SameSite=Lax'),
                    );
                }
            });
            proxy.on('error', (err: unknown, _req: unknown, res: unknown) => {
                const httpRes = res as {
                    headersSent?: boolean;
                    writableEnded?: boolean;
                    writeHead?: (status: number, headers: Record<string, string>) => void;
                    end?: (body: string) => void;
                };
                if (!httpRes || httpRes.headersSent || httpRes.writableEnded) return;
                const detail = err instanceof Error ? err.message : 'Proxy request failed.';
                httpRes.writeHead?.(502, { 'Content-Type': 'application/json' });
                httpRes.end?.(JSON.stringify({
                    status: 'error',
                    message: `Unable to reach backend (${backendUrl}): ${detail}`,
                }));
            });
        },
    };

    return {
        plugins: [react(), tailwindcss()],
        server: {
            host: true,
            port: 5173,
            strictPort: true,
            proxy: {
                '/api': proxyOptions,
                '/media': proxyOptions,
            },
        },
    };
});
