import { useQuery } from '@tanstack/react-query';
import { read } from '../api';

export const BASE = '/super-admin/';
export const href = (path: string) => BASE + path;
export const titleCase = (s: string) => s.replaceAll('_', ' ').replace(/^./, x => x.toUpperCase());

type ToastListener = (msg: string) => void;
let toastListener: ToastListener = () => {};

export function registerToastListener(fn: ToastListener) {
    toastListener = fn;
    return () => {
        if (toastListener === fn) toastListener = () => {};
    };
}

export function showToast(msg: string) {
    toastListener(msg);
}

export function useData(path: string, params: Record<string, string> = {}) {
    return useQuery({
        queryKey: ['admin', path, params],
        queryFn: () => read(path + '/', params),
    });
}
