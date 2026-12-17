import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Check, EyeOff, Package, RefreshCw, Search, Star, Trash2, Wrench, CheckCircle2, X } from 'lucide-react';
import { obj, rows, text, write, type Row } from '../api';
import { showToast, useData } from '../lib/portal';
import { ErrorState, Loading } from '../components/Feedback';
import { ImageLightbox } from '../components/ImageLightbox';
import { Pagination } from '../components/Pagination';
import { Value } from '../components/Table';

function formatDate(raw: unknown) {
    if (!raw) return '—';
    return String(raw).replace('T', ' ').slice(0, 16);
}

export function ReviewsPage() {
    const qc = useQueryClient();
    const [searchParams, setSearchParams] = useSearchParams();
    const params = Object.fromEntries(searchParams.entries());
    const [searchText, setSearchText] = useState(params.q ?? '');
    const [lightbox, setLightbox] = useState<{ images: string[]; index: number; title: string } | null>(null);
    const [confirmDeleteKey, setConfirmDeleteKey] = useState<string | null>(null);

    const q = useData('reviews', params);
    const data = q.data ?? {};
    const summary = obj(data.summary);
    const list = rows(data.reviews);
    const activeKind = params.kind ?? 'all';
    const activeRating = params.rating ?? '';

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

    const serviceStatusMutation = useMutation({
        mutationFn: ({ id, status }: { id: string; status: string }) => {
            const fd = new FormData();
            fd.append('status', status);
            return write(`reviews/service/${id}/status/`, fd);
        },
        onSuccess: async res => {
            if (res?.message) showToast(res.message);
            await qc.invalidateQueries({ queryKey: ['admin'] });
        },
    });

    const deleteMutation = useMutation({
        mutationFn: ({ kind, id }: { kind: string; id: string }) => write(`reviews/${kind}/${id}/delete/`),
        onSuccess: async res => {
            if (res?.message) showToast(res.message);
            await qc.invalidateQueries({ queryKey: ['admin'] });
        },
    });

    const kpiCards = [
        { key: 'all', label: 'All Reviews', count: Number(summary.all ?? 0), icon: <Star size={17} />, tone: 'wine' },
        { key: 'product', label: 'Product Reviews', count: Number(summary.product ?? 0), icon: <Package size={17} />, tone: 'blue' },
        { key: 'service', label: 'Service Reviews', count: Number(summary.service ?? 0), icon: <Wrench size={17} />, tone: 'amber' },
    ];

    return (
        <div className="ord-page">
            <div className="ord-header">
                <div>
                    <div className="ret-title-row">
                        <h2>Customer Reviews &amp; Ratings</h2>
                        <span className="count-pill">Avg {text(summary.avg_rating ?? 0)} ★</span>
                    </div>
                    <p className="muted fine">
                        Moderate e-commerce product reviews and home service ratings; changes update customer-facing averages automatically.
                    </p>
                </div>
                <div className="toolbar-actions">
                    <button type="button" className="secondary" onClick={() => q.refetch()} disabled={q.isFetching}>
                        <RefreshCw size={15} /> Refresh
                    </button>
                </div>
            </div>

            <div className="cust-kpi-strip">
                {kpiCards.map(card => {
                    const isActive = activeKind === card.key;
                    return (
                        <button
                            key={card.label}
                            type="button"
                            className={`ord-kpi-card ${isActive ? 'active' : ''}`}
                            onClick={() => setFilter('kind', card.key === 'all' ? '' : card.key)}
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
                                placeholder="Search product, service, customer, comment..."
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
                            {['', '5', '4', '3', '2', '1'].map(star => (
                                <button
                                    key={star || 'all'}
                                    type="button"
                                    className={`chip-btn ${activeRating === star ? 'active' : ''}`}
                                    onClick={() => setFilter('rating', star)}
                                >
                                    {star ? `${star} ★` : 'All Ratings'}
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
                                        <th>Type</th>
                                        <th>Product / Service</th>
                                        <th>Customer</th>
                                        <th>Rating</th>
                                        <th>Review</th>
                                        <th>Status</th>
                                        <th>Date</th>
                                        <th className="col-actions">Actions</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {list.length === 0 ? (
                                        <tr>
                                            <td colSpan={8} className="empty">
                                                No customer reviews match the selected filters.
                                            </td>
                                        </tr>
                                    ) : (
                                        list.map((row: Row) => {
                                            const kind = String(row.kind ?? 'product');
                                            const rid = String(row.id ?? '');
                                            const st = String(row.status ?? 'published');
                                            return (
                                                <tr key={String(row.uid ?? `${kind}-${rid}`)}>
                                                    <td>
                                                        <span className="cust-title-chip">
                                                            {kind === 'product' ? 'Product' : 'Service'}
                                                        </span>
                                                    </td>
                                                    <td>
                                                        <strong>{text(row.target_title)}</strong>
                                                        {row.provider_name ? (
                                                            <div>
                                                                <small className="muted">Provider: {text(row.provider_name)}</small>
                                                            </div>
                                                        ) : null}
                                                    </td>
                                                    <td>{text(row.customer_name)}</td>
                                                    <td>
                                                        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontWeight: 700, color: '#b45309' }}>
                                                            <Star size={14} fill="#f59e0b" color="#f59e0b" />
                                                            {text(row.rating)}
                                                        </span>
                                                    </td>
                                                    <td style={{ maxWidth: 320 }}>
                                                        {row.title ? (
                                                            <div>
                                                                <strong>{text(row.title)}</strong>
                                                            </div>
                                                        ) : null}
                                                        <div className="muted" style={{ whiteSpace: 'normal' }}>
                                                            {text(row.comment)}
                                                        </div>
                                                        {row.image ? (
                                                            <button
                                                                type="button"
                                                                className="btn-inline"
                                                                style={{ marginTop: 4 }}
                                                                onClick={() =>
                                                                    setLightbox({
                                                                        images: [String(row.image)],
                                                                        index: 0,
                                                                        title: text(row.target_title),
                                                                    })
                                                                }
                                                            >
                                                                View Photo
                                                            </button>
                                                        ) : null}
                                                    </td>
                                                    <td>
                                                        <Value v={st} kind="status" />
                                                    </td>
                                                    <td>{formatDate(row.created_at)}</td>
                                                    <td className="col-actions">
                                                        <div className="row-actions">
                                                            {kind === 'service' && (
                                                                <button
                                                                    type="button"
                                                                    className="btn-action"
                                                                    disabled={serviceStatusMutation.isPending}
                                                                    onClick={() =>
                                                                        serviceStatusMutation.mutate({
                                                                            id: rid,
                                                                            status: st === 'hidden' ? 'published' : 'hidden',
                                                                        })
                                                                    }
                                                                >
                                                                    {st === 'hidden' ? (
                                                                        <>
                                                                            <CheckCircle2 size={13} /> Publish
                                                                        </>
                                                                    ) : (
                                                                        <>
                                                                            <EyeOff size={13} /> Hide
                                                                        </>
                                                                    )}
                                                                </button>
                                                            )}
                                                            {confirmDeleteKey === `${kind}-${rid}` ? (
                                                                <span className="confirm-strip" role="group" aria-label="Confirm deletion">
                                                                    <button
                                                                        type="button"
                                                                        className="btn-delete btn-delete-confirm"
                                                                        disabled={deleteMutation.isPending}
                                                                        onClick={() => {
                                                                            deleteMutation.mutate(
                                                                                { kind, id: rid },
                                                                                { onSettled: () => setConfirmDeleteKey(null) },
                                                                            );
                                                                        }}
                                                                    >
                                                                        <Check size={12} /> {deleteMutation.isPending ? 'Deleting…' : 'Confirm'}
                                                                    </button>
                                                                    <button
                                                                        type="button"
                                                                        className="btn-cancel-sm"
                                                                        disabled={deleteMutation.isPending}
                                                                        onClick={() => setConfirmDeleteKey(null)}
                                                                        title="Cancel"
                                                                    >
                                                                        <X size={12} />
                                                                    </button>
                                                                </span>
                                                            ) : (
                                                                <button
                                                                    type="button"
                                                                    className="btn-delete"
                                                                    disabled={deleteMutation.isPending}
                                                                    onClick={() => setConfirmDeleteKey(`${kind}-${rid}`)}
                                                                >
                                                                    <Trash2 size={13} /> Delete
                                                                </button>
                                                            )}
                                                        </div>
                                                    </td>
                                                </tr>
                                            );
                                        })
                                    )}
                                </tbody>
                            </table>
                        </div>
                        <Pagination value={data.reviews} params={params} update={updateParams} />
                    </>
                )}
            </section>

            {lightbox && (
                <ImageLightbox
                    images={lightbox.images}
                    initialIndex={lightbox.index}
                    title={lightbox.title}
                    onClose={() => setLightbox(null)}
                />
            )}
        </div>
    );
}
