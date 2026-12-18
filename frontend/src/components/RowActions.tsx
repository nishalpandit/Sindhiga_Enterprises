import { useEffect, useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Check, Eye, Minus, Pencil, Plus, Trash2, X } from 'lucide-react';
import { errorText, rows, text, write, type Data, type Row } from '../api';
import type { ListSpec } from '../scope';
import { href, showToast } from '../lib/portal';

export function Action({ path, label, body, onDone, disabledReason }: {
    path: string;
    label: string;
    body?: FormData;
    confirmText?: string;
    onDone?: () => void;
    disabledReason?: string;
}) {
    const qc = useQueryClient();
    const [confirming, setConfirming] = useState(false);
    const mutation = useMutation({
        mutationFn: () => write(path + '/', body),
        onSuccess: async res => {
            setConfirming(false);
            if (res?.message) showToast(res.message);
            await qc.invalidateQueries({ queryKey: ['admin'] });
            onDone?.();
        },
    });
    const isDel = label === 'Delete';
    const isWarn = ['Disable', 'Revoke verification', 'Unassign', 'Unassign Partner', 'Cancel Order', 'Reject'].includes(label);
    if (isDel && confirming) {
        return (
            <span className="action-wrap">
                <span className="confirm-strip" role="group" aria-label="Confirm deletion">
                    <button
                        type="button"
                        className="btn-delete btn-delete-confirm"
                        disabled={mutation.isPending}
                        onClick={() => mutation.mutate()}
                    >
                        <Check size={12} /> {mutation.isPending ? 'Deleting…' : 'Confirm'}
                    </button>
                    <button
                        type="button"
                        className="btn-cancel-sm"
                        disabled={mutation.isPending}
                        onClick={() => setConfirming(false)}
                    >
                        <X size={12} />
                    </button>
                </span>
                {mutation.isError && <span role="alert" className="small-error">{errorText(mutation.error)}</span>}
            </span>
        );
    }
    return (
        <span className="action-wrap">
            <button
                type="button"
                className={isDel ? 'btn-delete' : isWarn ? 'btn-action btn-action-warn' : 'btn-action'}
                disabled={mutation.isPending || Boolean(disabledReason)}
                title={disabledReason}
                onClick={() => (isDel ? setConfirming(true) : mutation.mutate())}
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
    const initialQty = String(row.stock_quantity ?? '0');
    const [qty, setQty] = useState(initialQty);

    useEffect(() => {
        setQty(initialQty);
    }, [initialQty, row.id]);

    const dirty = qty !== initialQty;
    const mutation = useMutation({
        mutationFn: (body: FormData) => write(`${path}/${row.id}/stock/`, body),
        onSuccess: res => {
            if (res?.message) showToast(res.message);
            qc.invalidateQueries({ queryKey: ['admin'] });
        },
    });
    const stepQty = (delta: number) => {
        const cur = Number.parseInt(qty || '0', 10);
        const next = Math.max(0, (Number.isFinite(cur) ? cur : 0) + delta);
        setQty(String(next));
    };
    return (
        <form
            className="stock-form"
            title="Adjust stock quantity"
            onSubmit={e => {
                e.preventDefault();
                const body = new FormData();
                body.set('stock_quantity', String(Math.max(0, Number.parseInt(qty || '0', 10) || 0)));
                mutation.mutate(body);
            }}
        >
            <div className="stock-stepper">
                <button
                    type="button"
                    className="stock-step-btn"
                    aria-label={`Decrease stock for ${text(row.title)}`}
                    disabled={mutation.isPending || Number(qty) <= 0}
                    onClick={() => stepQty(-1)}
                >
                    <Minus size={11} />
                </button>
                <input
                    name="stock_quantity"
                    aria-label={`Stock quantity for ${text(row.title)}`}
                    type="number"
                    min="0"
                    step="1"
                    required
                    value={qty}
                    onChange={e => setQty(e.target.value)}
                />
                <button
                    type="button"
                    className="stock-step-btn"
                    aria-label={`Increase stock for ${text(row.title)}`}
                    disabled={mutation.isPending}
                    onClick={() => stepQty(1)}
                >
                    <Plus size={11} />
                </button>
            </div>
            <button
                className={`btn-inline${dirty ? ' btn-inline-dirty' : ''}`}
                disabled={mutation.isPending || !dirty}
                title={dirty ? 'Save updated stock' : 'Change stock quantity to save'}
            >
                {mutation.isPending ? 'Saving…' : 'Save'}
            </button>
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
            {spec.actions?.map(action => {
                if (action === 'stock') return <StockAction key={action} path={spec.path} row={row} />;
                let disabledReason: string | undefined;
                if (action === 'delete' && spec.path === 'ecom/categories') {
                    const cnt = Number(row.product_count ?? 0);
                    if (cnt > 0) {
                        disabledReason = `Cannot delete: ${cnt} product${cnt === 1 ? '' : 's'} exist in this category.`;
                    }
                } else if (action === 'delete' && spec.path === 'services/categories') {
                    const cnt = Number(row.service_count ?? 0);
                    if (cnt > 0) {
                        disabledReason = `Cannot delete: ${cnt} service${cnt === 1 ? '' : 's'} exist in this category.`;
                    }
                }
                return (
                    <Action
                        key={action}
                        path={`${spec.path}/${id}/${action}`}
                        disabledReason={disabledReason}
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
                );
            })}
        </>
    );
}

export function DispatchAction({ path, field, candidates, idKey, defaultValue = '', label = 'Assign' }: {
    path: string;
    field: string;
    candidates: Row[];
    idKey: string;
    defaultValue?: string;
    label?: string;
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
            <select aria-label="Select assignee" name={field} required defaultValue={defaultValue}>
                <option value="">Select assignee</option>
                {candidates.map(c => (
                    <option key={String(c[idKey])} value={String(c[idKey])}>
                        {text(c.name ?? c.username)}
                    </option>
                ))}
            </select>
            <button className="btn-inline" disabled={mutation.isPending}>
                {mutation.isPending ? 'Saving…' : label}
            </button>
            {mutation.isError && <span className="small-error" role="alert">{errorText(mutation.error)}</span>}
        </form>
    );
}

export function workflowActions(spec: ListSpec, row: Row, data: Data): ReactNode {
    if (spec.path === 'services/bookings' && ['pending', 'rejected', 'assigned'].includes(String(row.status))) {
        return (
            <DispatchAction
                path={`services/bookings/${row.id}/assign/`}
                field="provider_id"
                candidates={rows(data.available_providers)}
                idKey="id"
                defaultValue={row.vendor_id ? String(row.vendor_id) : ''}
                label={row.vendor_id ? 'Reassign' : 'Assign'}
            />
        );
    }
    if (spec.path === 'delivery/assignments') {
        const assignedPartnerId = row.delivery_partner_id ? String(row.delivery_partner_id) : '';
        return (
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center' }}>
                <DispatchAction
                    path={`delivery/assignments/${row.id}/`}
                    field="partner_id"
                    candidates={rows(data.riders)}
                    idKey="user_id"
                    defaultValue={assignedPartnerId}
                    label={assignedPartnerId ? 'Reassign' : 'Assign'}
                />
                {assignedPartnerId && <Action path={`ecom/orders/${row.id}/unassign`} label="Unassign" />}
            </div>
        );
    }
    if (spec.path === 'ecom/returns' && row.status === 'REQUESTED') {
        return <Action path={`ecom/returns/${row.id}/approve`} label="Approve return" />;
    }
    return null;
}
