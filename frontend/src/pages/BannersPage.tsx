import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2, Image as ImageIcon, Megaphone, Pencil, Plus, Search, Trash2, X, XCircle } from 'lucide-react';
import { errorText, obj, rows, text, write, type Row } from '../api';
import { showToast, useData } from '../lib/portal';
import { ErrorState, Loading } from '../components/Feedback';
import { Pagination } from '../components/Pagination';
import { Value } from '../components/Table';

type BannerDraft = {
    id?: string;
    title: string;
    subtitle: string;
    badge_text: string;
    banner_type: string;
    target_type: string;
    target_id: string;
    coupon_id: string;
    image_url: string;
    order: string;
    valid_until: string;
    is_active: boolean;
    imageFile: File | null;
};

const emptyDraft = (): BannerDraft => ({
    title: '',
    subtitle: '',
    badge_text: '',
    banner_type: 'general',
    target_type: 'none',
    target_id: '',
    coupon_id: '',
    image_url: '',
    order: '0',
    valid_until: '',
    is_active: true,
    imageFile: null,
});

export function BannersPage() {
    const qc = useQueryClient();
    const [searchParams, setSearchParams] = useSearchParams();
    const params = Object.fromEntries(searchParams.entries());
    const [searchText, setSearchText] = useState(params.q ?? '');
    const [draft, setDraft] = useState<BannerDraft | null>(null);

    const q = useData('ecom/banners', params);
    const data = q.data ?? {};
    const summary = obj(data.summary);
    const list = rows(data.banners);
    const coupons = rows(data.coupons);
    const activeStatus = params.status ?? '';
    const activeType = params.banner_type ?? '';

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

    const saveMutation = useMutation({
        mutationFn: (b: BannerDraft) => {
            const fd = new FormData();
            fd.append('title', b.title.trim());
            fd.append('subtitle', b.subtitle.trim());
            fd.append('badge_text', b.badge_text.trim());
            fd.append('banner_type', b.banner_type);
            fd.append('target_type', b.target_type);
            fd.append('target_id', b.target_id.trim());
            fd.append('coupon_id', b.coupon_id);
            fd.append('image_url', b.image_url.trim());
            fd.append('order', b.order || '0');
            fd.append('valid_until', b.valid_until);
            if (b.is_active) fd.append('is_active', 'on');
            if (b.imageFile) fd.append('image', b.imageFile);
            const path = b.id ? `ecom/banners/${b.id}/edit/` : 'ecom/banners/create/';
            return write(path, fd);
        },
        onSuccess: async res => {
            if (res?.message) showToast(res.message);
            setDraft(null);
            await qc.invalidateQueries({ queryKey: ['admin'] });
        },
    });

    const toggleMutation = useMutation({
        mutationFn: (id: string) => write(`ecom/banners/${id}/toggle/`),
        onSuccess: async res => {
            if (res?.message) showToast(res.message);
            await qc.invalidateQueries({ queryKey: ['admin'] });
        },
    });

    const deleteMutation = useMutation({
        mutationFn: (id: string) => write(`ecom/banners/${id}/delete/`),
        onSuccess: async res => {
            if (res?.message) showToast(res.message);
            await qc.invalidateQueries({ queryKey: ['admin'] });
        },
    });

    const openEdit = (row: Row) => {
        setDraft({
            id: String(row.id ?? ''),
            title: String(row.title ?? ''),
            subtitle: String(row.subtitle ?? ''),
            badge_text: String(row.badge_text ?? ''),
            banner_type: String(row.banner_type ?? 'general'),
            target_type: String(row.target_type ?? 'none'),
            target_id: row.target_id ? String(row.target_id) : '',
            coupon_id: row.coupon_id ? String(row.coupon_id) : '',
            image_url: String(row.image_url ?? ''),
            order: String(row.order ?? 0),
            valid_until: String(row.valid_until ?? ''),
            is_active: Boolean(row.is_active),
            imageFile: null,
        });
    };

    const kpiCards = [
        { key: '', label: 'All Banners', count: Number(summary.all ?? 0), icon: <Megaphone size={17} />, tone: 'wine' },
        { key: 'active', label: 'Active', count: Number(summary.active ?? 0), icon: <CheckCircle2 size={17} />, tone: 'green' },
        { key: 'inactive', label: 'Inactive', count: Number(summary.inactive ?? 0), icon: <XCircle size={17} />, tone: 'slate' },
    ];

    return (
        <div className="ord-page">
            <div className="ord-header">
                <div>
                    <div className="ret-title-row">
                        <h2>Promotional Banners &amp; Offers</h2>
                        <span className="count-pill">{Number(summary.all ?? list.length)} Banners</span>
                    </div>
                    <p className="muted fine">
                        Manage Customer App home/category promotional banners linked to products, services, and coupons.
                    </p>
                </div>
                <div className="toolbar-actions">
                    <button type="button" className="primary" onClick={() => setDraft(emptyDraft())}>
                        <Plus size={15} /> Add Banner
                    </button>
                </div>
            </div>

            <div className="cust-kpi-strip" style={{ gridTemplateColumns: 'repeat(3, minmax(0, 1fr))' }}>
                {kpiCards.map(card => {
                    const isActive = activeStatus === card.key;
                    return (
                        <button
                            key={card.label}
                            type="button"
                            className={`ord-kpi-card ${isActive ? 'active' : ''}`}
                            onClick={() => setFilter('status', card.key)}
                        >
                            <div className="ord-kpi-top">
                                <span className={`ord-kpi-icon ${card.tone}`}>{card.icon}</span>
                                <span className={`ord-kpi-badge ${card.tone}`}>{card.count}</span>
                            </div>
                            <strong className="ord-kpi-label">{card.label}</strong>
                        </button>
                    );
                })}
            </div>

            <section className="panel">
                <div className="ord-filter-bar cust-filter-bar">
                    <div className="cust-filter-left">
                        <form
                            className="ord-search-form cust-search-form"
                            onSubmit={e => {
                                e.preventDefault();
                                setFilter('q', searchText.trim());
                            }}
                        >
                            <Search size={15} className="ord-search-icon" />
                            <input
                                type="text"
                                placeholder="Search banner title, subtitle, badge..."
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

                        <div className="ord-chip-filters">
                            {[
                                ['', 'All Types'],
                                ['general', 'General'],
                                ['ecommerce', 'E-Commerce'],
                                ['service', 'Home Services'],
                            ].map(([val, lbl]) => (
                                <button
                                    key={lbl}
                                    type="button"
                                    className={`chip-btn ${activeType === val ? 'active' : ''}`}
                                    onClick={() => setFilter('banner_type', val)}
                                >
                                    {lbl}
                                </button>
                            ))}
                        </div>
                    </div>
                </div>

                {q.isPending && <Loading />}
                {q.isError && <ErrorState error={q.error} retry={() => void q.refetch()} />}

                {!q.isPending && !q.isError && (
                    <>
                        <div className="table-wrap">
                            <table>
                                <thead>
                                    <tr>
                                        <th>Banner</th>
                                        <th>Type</th>
                                        <th>Target / Coupon</th>
                                        <th>Order</th>
                                        <th>Valid Until</th>
                                        <th>Status</th>
                                        <th className="col-actions">Actions</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {list.length === 0 ? (
                                        <tr>
                                            <td colSpan={7} className="empty">
                                                No promotional banners yet. Click “Add Banner” to publish one to the Customer App.
                                            </td>
                                        </tr>
                                    ) : (
                                        list.map(row => (
                                            <tr key={String(row.id)}>
                                                <td>
                                                    <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                                                        {row.image ? (
                                                            <img
                                                                src={String(row.image)}
                                                                alt={text(row.title)}
                                                                style={{ width: 52, height: 36, objectFit: 'cover', borderRadius: 6, border: '1px solid var(--border)' }}
                                                            />
                                                        ) : (
                                                            <span
                                                                style={{
                                                                    width: 52,
                                                                    height: 36,
                                                                    borderRadius: 6,
                                                                    border: '1px dashed #cbd5e1',
                                                                    display: 'inline-flex',
                                                                    alignItems: 'center',
                                                                    justifyContent: 'center',
                                                                    color: '#94a3b8',
                                                                }}
                                                            >
                                                                <ImageIcon size={15} />
                                                            </span>
                                                        )}
                                                        <div>
                                                            <strong>{text(row.title)}</strong>
                                                            {row.badge_text ? (
                                                                <span className="cust-title-chip" style={{ marginLeft: 6 }}>
                                                                    {text(row.badge_text)}
                                                                </span>
                                                            ) : null}
                                                            <div>
                                                                <small className="muted">{text(row.subtitle)}</small>
                                                            </div>
                                                        </div>
                                                    </div>
                                                </td>
                                                <td>{text(row.banner_type_display || row.banner_type)}</td>
                                                <td>
                                                    <div>{text(row.target_type)}{row.target_id ? ` #${text(row.target_id)}` : ''}</div>
                                                    {row.coupon_code ? <small className="muted">Coupon: {text(row.coupon_code)}</small> : null}
                                                </td>
                                                <td>{text(row.order)}</td>
                                                <td>{row.valid_until ? text(row.valid_until) : 'No expiry'}</td>
                                                <td>
                                                    <Value v={row.is_active} kind="status" />
                                                </td>
                                                <td className="col-actions">
                                                    <div className="row-actions">
                                                        <button type="button" className="btn-edit" onClick={() => openEdit(row)}>
                                                            <Pencil size={13} /> Edit
                                                        </button>
                                                        <button
                                                            type="button"
                                                            className="btn-action"
                                                            disabled={toggleMutation.isPending}
                                                            onClick={() => toggleMutation.mutate(String(row.id))}
                                                        >
                                                            {row.is_active ? 'Deactivate' : 'Activate'}
                                                        </button>
                                                        <button
                                                            type="button"
                                                            className="btn-delete"
                                                            disabled={deleteMutation.isPending}
                                                            onClick={() => {
                                                                if (window.confirm(`Delete banner "${text(row.title)}"?`)) {
                                                                    deleteMutation.mutate(String(row.id));
                                                                }
                                                            }}
                                                        >
                                                            <Trash2 size={13} /> Delete
                                                        </button>
                                                    </div>
                                                </td>
                                            </tr>
                                        ))
                                    )}
                                </tbody>
                            </table>
                        </div>
                        <Pagination value={data.banners} params={params} update={updateParams} />
                    </>
                )}
            </section>

            {draft && (
                <div className="modal-backdrop" onClick={() => setDraft(null)}>
                    <div className="modal-card modal-form-card" onClick={e => e.stopPropagation()}>
                        <div className="panel-toolbar" style={{ padding: '16px 24px', borderBottom: '1px solid var(--border)' }}>
                            <strong>{draft.id ? 'Edit Promotional Banner' : 'Create Promotional Banner'}</strong>
                            <button type="button" className="secondary" onClick={() => setDraft(null)}>
                                <X size={15} /> Close
                            </button>
                        </div>

                        <form
                            className="edit-form"
                            onSubmit={e => {
                                e.preventDefault();
                                saveMutation.mutate(draft);
                            }}
                        >
                            <div className="form-grid">
                                <label>
                                    <span>Title *</span>
                                    <input
                                        required
                                        value={draft.title}
                                        onChange={e => setDraft({ ...draft, title: e.target.value })}
                                        placeholder="e.g. Festive Electrical Sale"
                                    />
                                </label>
                                <label>
                                    <span>Badge Text</span>
                                    <input
                                        value={draft.badge_text}
                                        onChange={e => setDraft({ ...draft, badge_text: e.target.value })}
                                        placeholder="e.g. UP TO 25% OFF"
                                    />
                                </label>
                                <label style={{ gridColumn: '1 / -1' }}>
                                    <span>Subtitle</span>
                                    <input
                                        value={draft.subtitle}
                                        onChange={e => setDraft({ ...draft, subtitle: e.target.value })}
                                        placeholder="Short promotional tagline"
                                    />
                                </label>
                                <label>
                                    <span>Banner Type</span>
                                    <select value={draft.banner_type} onChange={e => setDraft({ ...draft, banner_type: e.target.value })}>
                                        <option value="general">General</option>
                                        <option value="ecommerce">E-Commerce</option>
                                        <option value="service">Home Services</option>
                                    </select>
                                </label>
                                <label>
                                    <span>Linked Coupon</span>
                                    <select value={draft.coupon_id} onChange={e => setDraft({ ...draft, coupon_id: e.target.value })}>
                                        <option value="">None</option>
                                        {coupons.map(c => (
                                            <option key={String(c.id)} value={String(c.id)}>
                                                {text(c.code)} {c.description ? `— ${text(c.description)}` : ''}
                                            </option>
                                        ))}
                                    </select>
                                </label>
                                <label>
                                    <span>Target Type</span>
                                    <select value={draft.target_type} onChange={e => setDraft({ ...draft, target_type: e.target.value })}>
                                        <option value="none">None</option>
                                        <option value="category">Product Category</option>
                                        <option value="product">Product</option>
                                        <option value="service_category">Service Category</option>
                                        <option value="service">Home Service</option>
                                        <option value="coupon">Coupon Offer</option>
                                    </select>
                                </label>
                                <label>
                                    <span>Target ID (optional)</span>
                                    <input
                                        type="number"
                                        min="1"
                                        value={draft.target_id}
                                        onChange={e => setDraft({ ...draft, target_id: e.target.value })}
                                        placeholder="Category / Product / Service ID"
                                    />
                                </label>
                                <label>
                                    <span>Sort Order</span>
                                    <input
                                        type="number"
                                        min="0"
                                        value={draft.order}
                                        onChange={e => setDraft({ ...draft, order: e.target.value })}
                                    />
                                </label>
                                <label>
                                    <span>Valid Until</span>
                                    <input
                                        type="date"
                                        value={draft.valid_until}
                                        onChange={e => setDraft({ ...draft, valid_until: e.target.value })}
                                    />
                                </label>
                                <label>
                                    <span>Upload Banner Image</span>
                                    <input
                                        type="file"
                                        accept="image/*"
                                        onChange={e => setDraft({ ...draft, imageFile: e.target.files?.[0] ?? null })}
                                    />
                                </label>
                                <label>
                                    <span>Or Image URL</span>
                                    <input
                                        value={draft.image_url}
                                        onChange={e => setDraft({ ...draft, image_url: e.target.value })}
                                        placeholder="https://..."
                                    />
                                </label>
                                <label className="checkbox-field">
                                    <input
                                        type="checkbox"
                                        checked={draft.is_active}
                                        onChange={e => setDraft({ ...draft, is_active: e.target.checked })}
                                    />
                                    <span>Active (visible in Customer App)</span>
                                </label>
                            </div>

                            {saveMutation.isError && <p className="small-error">{errorText(saveMutation.error)}</p>}

                            <div className="form-footer">
                                <button type="button" className="secondary" onClick={() => setDraft(null)}>
                                    Cancel
                                </button>
                                <button type="submit" className="primary" disabled={saveMutation.isPending}>
                                    {saveMutation.isPending ? 'Saving...' : draft.id ? 'Save Banner' : 'Create Banner'}
                                </button>
                            </div>
                        </form>
                    </div>
                </div>
            )}
        </div>
    );
}
