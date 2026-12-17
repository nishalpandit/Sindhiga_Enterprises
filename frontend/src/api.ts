import axios from 'axios';
export type Row = Record<string, unknown>;
export type Data = Record<string, unknown>;
export type Session = {
    authenticated: boolean;
    username: string | null;
    csrf_token: string;
};
const configuredOrigin = (import.meta.env.VITE_API_ORIGIN ?? '').replace(/\/+$/, '');
const DEFAULT_PROD_API_ORIGIN = 'https://sindhigaenterprise.brightcodeapp.com';
export const apiOrigin = configuredOrigin || (
    import.meta.env.PROD &&
    typeof window !== 'undefined' &&
    window.location.origin !== DEFAULT_PROD_API_ORIGIN &&
    !['127.0.0.1', 'localhost'].includes(window.location.hostname)
        ? DEFAULT_PROD_API_ORIGIN
        : ''
);
export const portalUrl = (path: string) => `${apiOrigin}/api/admin/portal/${path.replace(/^\/+/, '')}`;
const client = axios.create({ baseURL: `${apiOrigin}/api/admin/portal/`, withCredentials: true, headers: { Accept: 'application/json' } });
let csrf = '';
client.interceptors.request.use(config => { if (csrf && config.method?.toLowerCase() !== 'get')
    config.headers.set('X-CSRFToken', csrf); return config; });

function normalizeMediaUrls<T>(value: T): T {
    if (!apiOrigin || value === null || value === undefined) return value;
    if (typeof value === 'string') {
        if (value.startsWith('/media/')) return `${apiOrigin}${value}` as unknown as T;
        if (value.startsWith('media/')) return `${apiOrigin}/${value}` as unknown as T;
        return value as unknown as T;
    }
    if (Array.isArray(value)) {
        return value.map(item => normalizeMediaUrls(item)) as unknown as T;
    }
    if (typeof value === 'object') {
        const out: Record<string, unknown> = {};
        for (const [k, v] of Object.entries(value as Record<string, unknown>)) {
            out[k] = normalizeMediaUrls(v);
        }
        return out as T;
    }
    return value;
}

export const read = async (path: string, params: Record<string, string> = {}) => {
    const res = await client.get<{ status?: string; data?: Data }>(path, { params });
    if (!res.data || typeof res.data !== 'object' || !res.data.data || typeof res.data.data !== 'object') {
        throw new Error(`Invalid API response from ${portalUrl(path)}. Check VITE_API_ORIGIN or server routing.`);
    }
    return normalizeMediaUrls(res.data.data);
};
export const session = async () => {
    const { data } = await client.get<Session>('auth/session/');
    if (!data || typeof data !== 'object' || typeof data.authenticated !== 'boolean') {
        throw new Error(`Invalid session response from ${portalUrl('auth/session/')}. Check VITE_API_ORIGIN or server routing.`);
    }
    csrf = data.csrf_token;
    return data;
};
export const login = async (body: FormData) => { const { data } = await client.post<{
    csrf_token: string;
}>('auth/login/', body); csrf = data.csrf_token; };
export const logout = async () => { await client.post('auth/logout/'); csrf = ''; };
export const write = async (path: string, body?: FormData) => (await client.post<{
    message: string;
}>(path, body ?? null)).data;
export const errorText = (e: unknown) => {
    if (!axios.isAxiosError(e)) return e instanceof Error ? e.message : 'Unexpected error.';
    if (typeof e.response?.data?.message === 'string') return e.response.data.message;
    const status = e.response?.status;
    if (status === 403) return 'Access denied or session expired. Sign in again.';
    if (status === 404) return 'API endpoint not found on the server (HTTP 404).';
    if (status === 405) return 'Request method not allowed.';
    if (status && status >= 500) return `Backend server error (HTTP ${status}). Check server logs or deployment status.`;
    if (status) return `Request failed (HTTP ${status}).`;
    return 'Unable to complete the request. Check the server connection.';
};
export const csv = async (params: Record<string, string>) => { const { data } = await client.get<Blob>('reports/', { params: { ...params, export: 'csv' }, responseType: 'blob' }); const url = URL.createObjectURL(data); const a = document.createElement('a'); a.href = url; a.download = 'sindhiga-financial-report.csv'; a.click(); URL.revokeObjectURL(url); };
export const obj = (v: unknown): Row => v !== null && typeof v === 'object' && !Array.isArray(v) ? v as Row : {};
export const rows = (v: unknown): Row[] => Array.isArray(v) ? v.map(obj) : Array.isArray(obj(v).items) ? (obj(v).items as unknown[]).map(obj) : [];
export const text = (v: unknown): string => v === null || v === undefined || v === '' ? '—' : typeof v === 'boolean' ? (v ? 'Yes' : 'No') : typeof v === 'object' ? '—' : String(v);
export const money = (v: unknown): string => v === null || v === undefined || v === '' || !Number.isFinite(Number(v)) ? '—' : new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 2 }).format(Number(v));
export const itemImages = (row: Row): string[] => {
    const arr = Array.isArray(row.product_images) ? row.product_images.filter((x): x is string => typeof x === 'string' && x.length > 0) : [];
    if (arr.length > 0) return arr;
    return typeof row.product_image === 'string' && row.product_image ? [row.product_image] : [];
};
