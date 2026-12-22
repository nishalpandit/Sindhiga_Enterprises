import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import {
    CheckCircle2,
    MapPin,
    Package,
    Pencil,
    Plus,
    RefreshCw,
    Search,
    Trash2,
    Wrench,
    X,
    XCircle,
} from 'lucide-react';
import { errorText, obj, rows, text, write, type Row } from '../api';
import { showToast, useData } from '../lib/portal';
import { ErrorState, Loading } from '../components/Feedback';
import { Pagination } from '../components/Pagination';

type PincodeForm = {
    id: number | null;
    pincode: string;
    city: string;
    state: string;
    products_available: boolean;
    services_available: boolean;
    is_active: boolean;
    coming_soon_message: string;
};

const EMPTY_FORM: PincodeForm = {
    id: null,
    pincode: '',
    city: '',
    state: '',
    products_available: true,
    services_available: true,
    is_active: true,
    coming_soon_message: '',
};

export function ServiceablePincodesPage() {
    const qc = useQueryClient();
    const [searchParams, setSearchParams] = useSearchParams();
    const params = Object.fromEntries(searchParams.entries());
    const [searchText, setSearchText] = useState(params.q ?? '');
    const [form, setForm] = useState<PincodeForm | null>(null);
    const [formError, setFormError] = useState('');
    const [confirmDelete, setConfirmDelete] = useState<number | null>(null);

    const q = useData('pincodes', params);
    const data = q.data ?? {};
    const summary = obj(data.summary);
    const list = rows(data.pincodes);
    const activeStatus = params.status ?? '';

    const updateParams = (nextObj: Record<string, string>) => {
        const cleaned = Object.fromEntries(Object.entries(nextObj).filter(([, v]) => v !== ''));
        setSearchParams(cleaned);
    };

    const setFilter = (key: string, value: string) => {
        const next = { ...params };
        if (value) next[key] = value;
        else delete next[key];
        delete next.page;
        updateParams(next);
    };

    const saveMut = useMutation({
        mutationFn: (payload: PincodeForm) => {
            const fd = new FormData();
            fd.set('pincode', payload.pincode.trim());
            fd.set('city', payload.city.trim());
            fd.set('state', payload.state.trim());
            fd.set('products_available', payload.products_available ? 'true' : 'false');
            fd.set('services_available', payload.services_available ? 'true' : 'false');
            fd.set('is_active', payload.is_active ? 'true' : 'false');
            fd.set('coming_soon_message', payload.coming_soon_message.trim());
            return write(payload.id ? `pincodes/${payload.id}/edit/` : 'pincodes/create/', fd);
        },
        onSuccess: async res => {
            setFormError('');
            setForm(null);
            if (res?.message) showToast(res.message);
            await qc.invalidateQueries({ queryKey: ['admin'] });
        },
        onError: err => setFormError(errorText(err)),
    });

    const toggleMut = useMutation({
        mutationFn: (id: number) => write(`pincodes/${id}/toggle/`, new FormData()),
        onSuccess: async res => {
            if (res?.message) showToast(res.message);
            await qc.invalidateQueries({ queryKey: ['admin'] });
        },
        onError: err => showToast(errorText(err)),
    });

    const deleteMut = useMutation({
        mutationFn: (id: number) => write(`pincodes/${id}/delete/`, new FormData()),
        onSuccess: async res => {
            setConfirmDelete(null);
            if (res?.message) showToast(res.message);
            await qc.invalidateQueries({ queryKey: ['admin'] });
        },
        onError: err => showToast(errorText(err)),
    });

    const statusCards = [
        { key: '', label: 'All Pincodes', count: Number(summary.all ?? 0), icon: <MapPin size={17} />, tone: 'wine' },
        { key: 'active', label: 'Active', count: Number(summary.active ?? 0), icon: <CheckCircle2 size={17} />, tone: 'green' },
        { key: 'products', label: 'Products Delivery', count: Number(summary.products ?? 0), icon: <Package size={17} />, tone: 'blue' },
        { key: 'services', label: 'Home Services', count: Number(summary.services ?? 0), icon: <Wrench size={17} />, tone: 'amber' },
        { key: 'inactive', label: 'Coming Soon / Inactive', count: Number(summary.inactive ?? 0), icon: <XCircle size={17} />, tone: 'red' },
    ];

    return (
        <div className="ord-page">
            <div className="ord-header">
                <div>
                    <div className="ret-title-row">
                        <h2>Serviceable Pincodes</h2>
                        <span className="count-pill">{Number(summary.all ?? list.length)} Pincodes</span>
                    </div>
                    <p className="muted fine">
                        Manage pincodes where product delivery and home services are live. Any unlisted or inactive pincode displays &quot;Coming Soon&quot; to customers.
                    </p>
                </div>
                <div className="toolbar-actions">
                    <button type="button" className="secondary" onClick={() => q.refetch()} disabled={q.isFetching}>
                        <RefreshCw size={15} /> Refresh
                    </button>
                    <button
                        type="button"
                        className="primary"
                        onClick={() => {
                            setFormError('');
                            setForm({ ...EMPTY_FORM });
                        }}
                    >
                        <Plus size={16} /> Add Pincode
                    </button>
                </div>
            </div>

            <div className="ret-kpi-strip">
                {statusCards.map(card => (
                    <button
                        key={card.label}
                        type="button"
                        className={`ord-kpi-card ${activeStatus === card.key ? 'active' : ''}`}
                        onClick={() => setFilter('status', card.key)}
                    >
                        <div className="ord-kpi-top">
                            <span className={`ord-kpi-icon ${card.tone}`}>{card.icon}</span>
                            <span className={`ord-kpi-badge ${card.tone}`}>{card.count}</span>
                        </div>
                        <strong className="ord-kpi-label">{card.label}</strong>
                    </button>
                ))}
            </div>

            <section className="panel">
                <div className="ord-filter-bar">
                    <form
                        className="ord-search-form"
                        onSubmit={e => {
                            e.preventDefault();
                            setFilter('q', searchText.trim());
                        }}
                    >
                        <Search size={15} className="ord-search-icon" />
                        <input
                            type="text"
                            placeholder="Search by pincode, city, or state..."
                            value={searchText}
                            onChange={e => setSearchText(e.target.value)}
                        />
                        {searchText && (
                            <button
                                type="button"
                                className="ord-clear-btn"
                                onClick={() => {
                                    setSearchText('');
                                    setFilter('q', '');
                                }}
                            >
                                Clear
                            </button>
                        )}
                    </form>
                </div>

                {q.isPending ? (
                    <Loading />
                ) : q.isError ? (
                    <ErrorState error={q.error} retry={() => q.refetch()} />
                ) : (
                    <>
                        <div className="table-wrap">
                            <table>
                                <thead>
                                    <tr>
                                        <th>Pincode</th>
                                        <th>City &amp; State</th>
                                        <th>Products</th>
                                        <th>Home Services</th>
                                        <th>Status</th>
                                        <th>Actions</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {list.length === 0 ? (
                                        <tr>
                                            <td colSpan={6} className="empty">
                                                No pincodes configured yet. Add your first serviceable pincode to enforce availability checks.
                                            </td>
                                        </tr>
                                    ) : list.map((r: Row) => {
                                        const id = Number(r.id);
                                        const active = Boolean(r.is_active);
                                        const area = [text(r.city), text(r.state)].filter(x => x !== '—').join(', ') || '—';
                                        return (
                                            <tr key={id}>
                                                <td><code className="code-badge">{text(r.pincode)}</code></td>
                                                <td>
                                                    <strong>{area}</strong>
                                                    {Boolean(r.coming_soon_message) && (
                                                        <div className="muted fine">{text(r.coming_soon_message)}</div>
                                                    )}
                                                </td>
                                                <td>
                                                    <span className={`badge ${active && r.products_available ? 'ok' : 'warn'}`}>
                                                        {active && r.products_available ? 'Available' : 'Coming Soon'}
                                                    </span>
                                                </td>
                                                <td>
                                                    <span className={`badge ${active && r.services_available ? 'ok' : 'warn'}`}>
                                                        {active && r.services_available ? 'Available' : 'Coming Soon'}
                                                    </span>
                                                </td>
                                                <td>
                                                    <span className={`badge ${active ? 'ok' : 'danger'}`}>
                                                        {active ? 'Active' : 'Inactive'}
                                                    </span>
                                                </td>
                                                <td className="actions">
                                                    <button
                                                        type="button"
                                                        className="btn-edit"
                                                        onClick={() => {
                                                            setFormError('');
                                                            setForm({
                                                                id,
                                                                pincode: String(r.pincode ?? ''),
                                                                city: String(r.city ?? ''),
                                                                state: String(r.state ?? ''),
                                                                products_available: Boolean(r.products_available),
                                                                services_available: Boolean(r.services_available),
                                                                is_active: Boolean(r.is_active),
                                                                coming_soon_message: String(r.coming_soon_message ?? ''),
                                                            });
                                                        }}
                                                    >
                                                        <Pencil size={13} /> Edit
                                                    </button>
                                                    <button
                                                        type="button"
                                                        className="secondary"
                                                        disabled={toggleMut.isPending}
                                                        onClick={() => toggleMut.mutate(id)}
                                                    >
                                                        {active ? 'Deactivate' : 'Activate'}
                                                    </button>
                                                    {confirmDelete === id ? (
                                                        <>
                                                            <button
                                                                type="button"
                                                                className="btn-reject"
                                                                disabled={deleteMut.isPending}
                                                                onClick={() => deleteMut.mutate(id)}
                                                            >
                                                                Confirm
                                                            </button>
                                                            <button
                                                                type="button"
                                                                className="secondary"
                                                                onClick={() => setConfirmDelete(null)}
                                                            >
                                                                Cancel
                                                            </button>
                                                        </>
                                                    ) : (
                                                        <button
                                                            type="button"
                                                            className="btn-reject"
                                                            onClick={() => setConfirmDelete(id)}
                                                        >
                                                            <Trash2 size={13} /> Delete
                                                        </button>
                                                    )}
                                                </td>
                                            </tr>
                                        );
                                    })}
                                </tbody>
                            </table>
                        </div>
                        <Pagination value={data.pincodes} params={params} update={updateParams} />
                    </>
                )}
            </section>

            {form && (
                <div className="modal-backdrop" role="dialog" aria-modal="true" onClick={() => setForm(null)}>
                    <div className="modal-card" onClick={e => e.stopPropagation()}>
                        <div className="detail-card-head">
                            <h3>{form.id ? `Edit Pincode ${form.pincode}` : 'Add Serviceable Pincode'}</h3>
                            <button type="button" className="secondary" onClick={() => setForm(null)}>
                                <X size={15} /> Close
                            </button>
                        </div>
                        <form
                            onSubmit={e => {
                                e.preventDefault();
                                saveMut.mutate(form);
                            }}
                        >
                            <div className="detail-body" style={{ display: 'grid', gap: 12 }}>
                                <label>
                                    Pincode *
                                    <input
                                        type="text"
                                        required
                                        maxLength={10}
                                        value={form.pincode}
                                        onChange={e => setForm({ ...form, pincode: e.target.value.replace(/\D/g, '') })}
                                        placeholder="e.g. 834001"
                                    />
                                </label>
                                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
                                    <label>
                                        City
                                        <input
                                            type="text"
                                            value={form.city}
                                            onChange={e => setForm({ ...form, city: e.target.value })}
                                            placeholder="e.g. Ranchi"
                                        />
                                    </label>
                                    <label>
                                        State
                                        <input
                                            type="text"
                                            value={form.state}
                                            onChange={e => setForm({ ...form, state: e.target.value })}
                                            placeholder="e.g. Jharkhand"
                                        />
                                    </label>
                                </div>
                                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 16 }}>
                                    <label style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
                                        <input
                                            type="checkbox"
                                            checked={form.products_available}
                                            onChange={e => setForm({ ...form, products_available: e.target.checked })}
                                        />
                                        <span>Products Delivery Available</span>
                                    </label>
                                    <label style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
                                        <input
                                            type="checkbox"
                                            checked={form.services_available}
                                            onChange={e => setForm({ ...form, services_available: e.target.checked })}
                                        />
                                        <span>Home Services Available</span>
                                    </label>
                                    <label style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
                                        <input
                                            type="checkbox"
                                            checked={form.is_active}
                                            onChange={e => setForm({ ...form, is_active: e.target.checked })}
                                        />
                                        <span>Active</span>
                                    </label>
                                </div>
                                <label>
                                    Custom &quot;Coming Soon&quot; Message (optional)
                                    <input
                                        type="text"
                                        value={form.coming_soon_message}
                                        onChange={e => setForm({ ...form, coming_soon_message: e.target.value })}
                                        placeholder="Shown when unavailable or inactive"
                                    />
                                </label>
                                {formError && (
                                    <p role="alert" className="small-error">{formError}</p>
                                )}
                            </div>
                            <div className="modal-footer">
                                <button type="button" className="secondary" onClick={() => setForm(null)}>
                                    Cancel
                                </button>
                                <button type="submit" className="primary" disabled={saveMut.isPending}>
                                    {saveMut.isPending ? 'Saving…' : form.id ? 'Save Changes' : 'Add Pincode'}
                                </button>
                            </div>
                        </form>
                    </div>
                </div>
            )}
        </div>
    );
}
