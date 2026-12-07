import axios from 'axios';
export type Row = Record<string, unknown>;
export type Data = Record<string, unknown>;
export type Session = {
    authenticated: boolean;
    username: string | null;
    csrf_token: string;
};
const client = axios.create({ baseURL: '/api/admin/portal/', withCredentials: true, headers: { Accept: 'application/json' } });
let csrf = '';
client.interceptors.request.use(config => { if (csrf && config.method?.toLowerCase() !== 'get')
    config.headers.set('X-CSRFToken', csrf); return config; });
export const read = async (path: string, params: Record<string, string> = {}) => (await client.get<{
    status: string;
    data: Data;
}>(path, { params })).data.data;
export const session = async () => { const { data } = await client.get<Session>('auth/session/'); csrf = data.csrf_token; return data; };
export const login = async (body: FormData) => { const { data } = await client.post<{
    csrf_token: string;
}>('auth/login/', body); csrf = data.csrf_token; };
export const logout = async () => { await client.post('auth/logout/'); csrf = ''; };
export const write = async (path: string, body?: FormData) => (await client.post<{
    message: string;
}>(path, body ?? null)).data;
export const errorText = (e: unknown) => axios.isAxiosError(e) ? (typeof e.response?.data?.message === 'string' ? e.response.data.message : e.response?.status === 403 ? 'Access denied or session expired. Sign in again.' : e.response?.status === 405 ? 'Request method not allowed.' : 'Unable to complete the request. Check the server connection.') : e instanceof Error ? e.message : 'Unexpected error.';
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
