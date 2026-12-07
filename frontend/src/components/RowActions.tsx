import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Eye, Pencil, Trash2 } from 'lucide-react';
import { errorText, rows, text, write, type Data, type Row } from '../api';
import type { ListSpec } from '../scope';
import { href, showToast } from '../lib/portal';

export function Action({ path, label, body, onDone }: {
    path: string;
    label: string;
    body?: FormData;
    confirmText?: string;
    onDone?: () => void;
}) {
    const qc = useQueryClient();
    const mutation = useMutation({
        mutationFn: () => write(path + '/', body),
        onSuccess: async res => {
            if (res?.message) showToast(res.message);
            await qc.invalidateQueries({ queryKey: ['admin'] });
            onDone?.();
        },
    });
    const isDel = label === 'Delete';
    const isWarn = ['Disable', 'Revoke verification'].includes(label);
    return (
        <span className="action-wrap">
            <button
                type="button"
                className={isDel ? 'btn-delete' : isWarn ? 'btn-action btn-action-warn' : 'btn-action'}
                disabled={mutation.isPending}
                onClick={() => mutation.mutate()}
            >
                {isDel && <Trash2 size={13} />}
                {mutation.isPending ? 'Working…' : label}
            </button>
            {mutation.isError && <span role="alert" className="small-error">{errorText(mutation.error)}</span>}
        </span>
    );
}

export function StockAction({ path, row }: { path: string; row: Row }) {
    const qc = useQueryClient();
    const mutation = useMutation({
        mutationFn: (body: FormData) => write(`${path}/${row.id}/stock/`, body),
        onSuccess: res => {
            if (res?.message) showToast(res.message);
            qc.invalidateQueries({ queryKey: ['admin'] });
        },
    });
    return (
        <form
            className="stock-form"
            onSubmit={e => {
                e.preventDefault();
                mutation.mutate(new FormData(e.currentTarget));
            }}
        >
            <input
                name="stock_quantity"
                aria-label={`Stock quantity for ${text(row.title)}`}
                type="number"
                min="0"
                step="1"
                required
                defaultValue={String(row.stock_quantity ?? '')}
            />
            <button className="btn-inline" disabled={mutation.isPending}>Save</button>
            {mutation.isError && <span className="small-error" role="alert">{errorText(mutation.error)}</span>}
        </form>
    );
}

export function RowActions({ spec, row, onEdit }: {
    spec: ListSpec;
    row: Row;
    onEdit?: (row: Row) => void;
}) {
    const id = String(row.id);
    return (
        <>
            {spec.detail && (
                <Link className="btn-view" to={href(`${spec.path}/${id}`)}>
                    <Eye size={13} /> View
                </Link>
            )}
            {spec.edit && (
                onEdit ? (
                    <button type="button" className="btn-edit" onClick={() => onEdit(row)}>
                        <Pencil size={13} /> Edit
                    </button>
                ) : (
                    <Link className="btn-edit" to={href(`${spec.path}/${id}/edit`)}>
                        <Pencil size={13} /> Edit
                    </Link>
                )
            )}
            {spec.actions?.map(action =>
                action === 'stock' ? (
                    <StockAction key={action} path={spec.path} row={row} />
                ) : (
                    <Action
                        key={action}
                        path={`${spec.path}/${id}/${action}`}
                        label={
                            action === 'delete'
                                ? 'Delete'
                                : action === 'verify'
                                    ? (row.is_verified ? 'Revoke verification' : 'Verify')
                                    : row.is_active === undefined
                                        ? 'Toggle status'
                                        : row.is_active
                                            ? 'Disable'
                                            : 'Enable'
                        }
                    />
                )
            )}
        </>
    );
}

export function DispatchAction({ path, field, candidates, idKey }: {
    path: string;
    field: string;
    candidates: Row[];
    idKey: string;
}) {
    const qc = useQueryClient();
    const mutation = useMutation({
        mutationFn: (body: FormData) => write(path, body),
        onSuccess: res => {
            if (res?.message) showToast(res.message);
            qc.invalidateQueries({ queryKey: ['admin'] });
        },
    });
    if (!candidates.length) return <span className="muted fine">No eligible accounts</span>;

    return (
        <form
            className="dispatch-form"
            onSubmit={e => {
                e.preventDefault();
                mutation.mutate(new FormData(e.currentTarget));
            }}
        >
            <select aria-label="Select assignee" name={field} required defaultValue="">
                <option value="">Select assignee</option>
                {candidates.map(c => (
                    <option key={String(c[idKey])} value={String(c[idKey])}>
                        {text(c.name ?? c.username)}
                    </option>
                ))}
            </select>
            <button className="btn-inline" disabled={mutation.isPending}>
                {mutation.isPending ? 'Assigning…' : 'Assign'}
            </button>
            {mutation.isError && <span className="small-error" role="alert">{errorText(mutation.error)}</span>}
        </form>
    );
}

export function workflowActions(spec: ListSpec, row: Row, data: Data): ReactNode {
    if (spec.path === 'services/bookings' && ['pending', 'rejected'].includes(String(row.status)) && !row.vendor_id) {
        return (
            <DispatchAction
                path={`services/bookings/${row.id}/assign/`}
                field="provider_id"
                candidates={rows(data.available_providers)}
                idKey="id"
            />
        );
    }
    if (spec.path === 'delivery/assignments' && !row.delivery_partner_id) {
        return (
            <DispatchAction
                path={`delivery/assignments/${row.id}/`}
                field="partner_id"
                candidates={rows(data.riders)}
                idKey="user_id"
            />
        );
    }
    if (spec.path === 'ecom/returns' && row.status === 'REQUESTED') {
        return <Action path={`ecom/returns/${row.id}/approve`} label="Approve return" />;
    }
    return null;
}
