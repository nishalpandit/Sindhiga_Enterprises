import type { ReactNode } from 'react';
import { money, text, type Row } from '../api';
import type { Column } from '../scope';
import { titleCase } from '../lib/portal';

export function Value({ v, kind, colKey }: {
    v: unknown;
    kind?: Column['kind'];
    colKey?: string;
}) {
    if (kind === 'money') {
        return <span className="amount">{money(v)}</span>;
    }
    if (kind === 'status') {
        const val = typeof v === 'boolean'
            ? (colKey === 'is_verified' ? (v ? 'Verified' : 'Unverified') : (v ? 'Active' : 'Inactive'))
            : text(v);
        const low = val.toLowerCase();
        const good = ['active', 'paid', 'delivered', 'completed', 'accepted', 'true', 'verified', 'available', 'approved'].includes(low);
        const bad = ['inactive', 'unverified', 'blocked', 'cancelled', 'rejected', 'failed', 'suspended', 'offline'].includes(low);
        const warn = ['pending', 'pending_approval', 'processing', 'assigned', 'packed', 'picked_up', 'shipped', 'out_for_delivery', 'in_progress', 'heading', 'requested', 'unassigned', 'busy'].includes(low);
        return <span className={`status ${good ? 'good' : bad ? 'bad' : warn ? 'warn' : 'neutral'}`}>{titleCase(val)}</span>;
    }
    if (kind === 'date' && typeof v === 'string') {
        return <span className="date-cell">{v.replace('T', ' ').slice(0, 16)}</span>;
    }
    return <>{text(v)}</>;
}

const CODE_KEYS = new Set(['order_number', 'booking_number', 'code', 'sku', 'partner_code', 'id']);
const COUNT_KEYS = new Set(['product_count', 'service_count', 'order']);

function DefaultCell({ r, c, colIndex }: { r: Row; c: Column; colIndex: number }) {
    if (c.kind) return <Value v={r[c.key]} kind={c.kind} colKey={c.key} />;
    const raw = r[c.key];
    if (CODE_KEYS.has(c.key)) return <code className="code-badge">{text(raw)}</code>;
    if (c.key === 'stock_quantity') {
        const n = Number(raw ?? 0);
        return <span className={`count-pill ${n <= 0 ? 'stock-out' : n <= 10 ? 'stock-low' : 'stock-ok'}`}>{text(raw)}</span>;
    }
    if (COUNT_KEYS.has(c.key)) return <span className="count-pill">{text(raw)}</span>;
    if (colIndex === 0) return <strong className="cell-primary">{text(raw)}</strong>;
    const t = text(raw);
    return t === '—' ? <span className="muted">—</span> : <>{t}</>;
}

export function Table({ data, columns, actions, empty = 'No records found.', rowClassName, renderCell }: {
    data: Row[];
    columns: Column[];
    actions?: (r: Row) => ReactNode;
    empty?: string;
    rowClassName?: (r: Row) => string;
    renderCell?: (r: Row, c: Column) => ReactNode;
}) {
    return (
        <div className="table-wrap">
            <table>
                <thead>
                    <tr>
                        {columns.map(c => <th key={c.key}>{c.label}</th>)}
                        {actions && <th className="actions-col">Actions</th>}
                    </tr>
                </thead>
                <tbody>
                    {data.map((r, i) => (
                        <tr key={`${String(r._kind ?? 'row')}-${String(r.id ?? i)}`} className={rowClassName?.(r)}>
                            {columns.map((c, ci) => (
                                <td key={c.key}>
                                    {renderCell ? renderCell(r, c) : <DefaultCell r={r} c={c} colIndex={ci} />}
                                </td>
                            ))}
                            {actions && (
                                <td>
                                    <div className="row-actions">{actions(r)}</div>
                                </td>
                            )}
                        </tr>
                    ))}
                    {data.length === 0 && (
                        <tr>
                            <td colSpan={columns.length + (actions ? 1 : 0)} className="empty">
                                {empty}
                            </td>
                        </tr>
                    )}
                </tbody>
            </table>
        </div>
    );
}
