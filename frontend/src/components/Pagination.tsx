import { ChevronLeft, ChevronRight } from 'lucide-react';
import { obj, text } from '../api';

export function Pagination({ value, params, update }: {
    value: unknown;
    params: Record<string, string>;
    update: (p: Record<string, string>) => void;
}) {
    const p = obj(value);
    if (typeof p.page !== 'number' || typeof p.pages !== 'number') return null;

    return (
        <div className="pagination">
            <span>{text(p.total)} records · Page {p.page} of {p.pages}</span>
            <div>
                <button
                    className="secondary"
                    disabled={p.page <= 1}
                    onClick={() => update({ ...params, page: String(Number(p.page) - 1) })}
                >
                    <ChevronLeft size={15} /> Previous
                </button>
                <button
                    className="secondary"
                    disabled={p.page >= p.pages}
                    onClick={() => update({ ...params, page: String(Number(p.page) + 1) })}
                >
                    Next <ChevronRight size={15} />
                </button>
            </div>
        </div>
    );
}
