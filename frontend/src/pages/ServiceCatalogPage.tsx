import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
    Check,
    CheckCircle2,
    Clock,
    Download,
    Eye,
    FileText,
    PauseCircle,
    Pencil,
    Plus,
    RefreshCw,
    Search,
    ShieldCheck,
    ShieldX,
    User,
    Wrench,
    X,
    Zap,
} from 'lucide-react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { errorText, money, obj, portalUrl, rows, text, write, type Row } from '../api';
import { href, showToast, titleCase, useData } from '../lib/portal';
import { ErrorState, Loading } from '../components/Feedback';
import { ImageLightbox, ThumbStrip } from '../components/ImageLightbox';
import { Pagination } from '../components/Pagination';
import { Action } from '../components/RowActions';
import { SafeImage } from '../components/SafeImage';
import { Value } from '../components/Table';

function toList(raw: unknown): string[] {
    if (Array.isArray(raw)) return raw.map(x => String(x).trim()).filter(Boolean);
    if (typeof raw === 'string' && raw.trim()) return raw.split(/[\n,]+/).map(x => x.trim()).filter(Boolean);
    return [];
}

export function ServiceCatalogPage() {
    const [searchParams, setSearchParams] = useSearchParams();
    const params = Object.fromEntries(searchParams.entries());
    const qc = useQueryClient();
    const [searchText, setSearchText] = useState(params.q ?? '');
    const [viewing, setViewing] = useState<Row | null>(null);
    const [rejecting, setRejecting] = useState<Row | null>(null);
    const [rejectReason, setRejectReason] = useState('');
    const [lightbox, setLightbox] = useState<{ images: string[]; index: number; title: string } | null>(null);

    const approveMut = useMutation({
        mutationFn: (id: string) => write(`services/catalog/${id}/approve/`, new FormData()),
        onSuccess: async res => {
            if (res?.message) showToast(res.message);
            await qc.invalidateQueries({ queryKey: ['admin'] });
        },
        onError: err => showToast(errorText(err)),
    });

    const rejectMut = useMutation({
        mutationFn: ({ id, reason }: { id: string; reason: string }) => {
            const fd = new FormData();
            if (reason.trim()) fd.set('reason', reason.trim());
            return write(`services/catalog/${id}/reject/`, fd);
        },
        onSuccess: async res => {
            if (res?.message) showToast(res.message);
            setRejecting(null);
            setRejectReason('');
            await qc.invalidateQueries({ queryKey: ['admin'] });
        },
        onError: err => showToast(errorText(err)),
    });

    const q = useData('services/catalog', params);
    const data = q.data ?? {};
    const summary = obj(data.catalog_summary);
    const list = rows(data.services);
    const categories = rows(data.categories);

    const activeStatus = params.status ?? '';
    const activeCat = params.category ?? '';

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

    const statusCards = [
        { key: '', label: 'All Services', count: Number(summary.all ?? 0), icon: <Wrench size={17} />, tone: 'wine' },
        { key: 'active', label: 'Active', count: Number(summary.active ?? 0), icon: <CheckCircle2 size={17} />, tone: 'green' },
        { key: 'pending_approval', label: 'Pending Approval', count: Number(summary.pending_approval ?? 0), icon: <Clock size={17} />, tone: 'amber' },
        { key: 'rejected', label: 'Rejected', count: Number(summary.rejected ?? 0), icon: <ShieldX size={17} />, tone: 'red' },
        { key: 'paused', label: 'Paused', count: Number(summary.paused ?? 0), icon: <PauseCircle size={17} />, tone: 'amber' },
        { key: 'draft', label: 'Drafts', count: Number(summary.draft ?? 0), icon: <FileText size={17} />, tone: 'blue' },
    ];

    const exportHref = portalUrl(`services/catalog/?export=csv${searchParams.toString() ? `&${searchParams.toString()}` : ''}`);

    return (
        <div className="ord-page">
            <div className="ord-header">
                <div>
                    <div className="ret-title-row">
                        <h2>Service Listings &amp; Pricing</h2>
                        <span className="count-pill">{Number(summary.all ?? list.length)} Services</span>
                    </div>
                    <p className="muted fine">Maintain fixed-price home services, pricing, photos, inclusions, and catalog status.</p>
                </div>
                <div className="toolbar-actions">
                    <a className="secondary" href={exportHref}>
                        <Download size={15} /> Export CSV
                    </a>
                    <button type="button" className="secondary" onClick={() => q.refetch()} disabled={q.isFetching}>
                        <RefreshCw size={15} /> Refresh
                    </button>
                    <Link className="primary" to={href('services/catalog/create')}>
                        <Plus size={16} /> Add New Service
                    </Link>
                </div>
            </div>

            {/* 4 KPI Cards */}
            <div className="svc-cat-kpi-strip">
                {statusCards.map(card => {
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

            {/* Filters + Table */}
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
                            placeholder="Search by service title, category, description, or provider..."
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
                        <button
                            type="button"
                            className={`chip-btn ${activeCat === '' ? 'active' : ''}`}
                            onClick={() => setFilter('category', '')}
                        >
                            All Categories
                        </button>
                        {categories.map(c => {
                            const cid = String(c.id);
                            return (
                                <button
                                    key={cid}
                                    type="button"
                                    className={`chip-btn ${activeCat === cid ? 'active' : ''}`}
                                    onClick={() => setFilter('category', cid)}
                                >
                                    {titleCase(String(c.name ?? ''))}
                                </button>
                            );
                        })}
                    </div>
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
                                        <th>Service</th>
                                        <th>Category</th>
                                        <th>Provider</th>
                                        <th>Base Price</th>
                                        <th>Duration</th>
                                        <th>Bookings</th>
                                        <th>Status</th>
                                        <th>Actions</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {list.length === 0 ? (
                                        <tr>
                                            <td colSpan={8} className="empty">No services match your filters.</td>
                                        </tr>
                                    ) : list.map((r: Row) => {
                                        const sid = String(r.id);
                                        const imgs = Array.isArray(r.images)
                                            ? r.images.filter((u): u is string => typeof u === 'string' && u.length > 0)
                                            : typeof r.image === 'string' && r.image
                                                ? [r.image]
                                                : [];
                                        const titleStr = text(r.title);
                                        const provImg = typeof r.provider_image === 'string' && r.provider_image ? r.provider_image : null;
                                        const hasProvider = text(r.provider) !== '—';
                                        const incCount = toList(r.inclusions).length;

                                        return (
                                            <tr key={sid}>
                                                <td>
                                                    <div className="order-item-cell">
                                                        {imgs.length > 0 ? (
                                                            <ThumbStrip
                                                                images={imgs.slice(0, 1)}
                                                                alt={titleStr}
                                                                onOpen={() => setLightbox({ images: imgs, index: 0, title: titleStr })}
                                                            />
                                                        ) : (
                                                            <span className="order-thumb-empty"><Zap size={16} /></span>
                                                        )}
                                                        <div>
                                                            <strong className="cell-primary">{titleStr}</strong>
                                                            {(imgs.length > 1 || incCount > 0) && (
                                                                <div className="muted fine">
                                                                    {incCount > 0 ? `${incCount} inclusions` : ''}
                                                                    {incCount > 0 && imgs.length > 1 ? ' · ' : ''}
                                                                    {imgs.length > 1 ? `${imgs.length} photos` : ''}
                                                                </div>
                                                            )}
                                                        </div>
                                                    </div>
                                                </td>
                                                <td>
                                                    <span className="svc-cat-badge">{text(r.category_name)}</span>
                                                </td>
                                                <td>
                                                    {hasProvider ? (
                                                        <div className="order-item-cell">
                                                            <SafeImage
                                                                src={provImg}
                                                                alt={text(r.provider)}
                                                                className="provider-avatar"
                                                                fallback={<span className="provider-avatar-empty"><User size={14} /></span>}
                                                            />
                                                            <div>
                                                                <span className="cell-primary">{text(r.provider)}</span>
                                                                {r.provider_rating != null && (
                                                                    <div className="muted fine">★ {Number(r.provider_rating).toFixed(1)}</div>
                                                                )}
                                                            </div>
                                                        </div>
                                                    ) : (
                                                        <span className="ord-unassigned-pill">— Unassigned</span>
                                                    )}
                                                </td>
                                                <td>
                                                    <strong className="amount">{money(r.base_price)}</strong>
                                                </td>
                                                <td>
                                                    <span className="svc-dur-inline"><Clock size={12} /> {text(r.duration)}</span>
                                                </td>
                                                <td>
                                                    <span className="count-pill">{Number(r.bookings_count ?? 0)}</span>
                                                </td>
                                                <td>
                                                    <div className="ord-amt-cell">
                                                        <Value v={r.status} kind="status" colKey="status" />
                                                        {r.approval_status === 'pending' && (
                                                            <span className="badge warn">Pending Approval</span>
                                                        )}
                                                        {r.approval_status === 'rejected' && (
                                                            <span className="badge danger" title={text(r.rejection_reason)}>Rejected</span>
                                                        )}
                                                    </div>
                                                </td>
                                                <td className="actions">
                                                    <button type="button" className="btn-view" onClick={() => setViewing(r)}>
                                                        <Eye size={13} /> View
                                                    </button>
                                                    {r.approval_status !== 'approved' && (
                                                        <button
                                                            type="button"
                                                            className="btn-action"
                                                            disabled={approveMut.isPending}
                                                            onClick={() => approveMut.mutate(sid)}
                                                        >
                                                            <ShieldCheck size={13} /> Approve
                                                        </button>
                                                    )}
                                                    {r.approval_status === 'pending' && (
                                                        <button
                                                            type="button"
                                                            className="btn-reject"
                                                            onClick={() => { setRejecting(r); setRejectReason(''); }}
                                                        >
                                                            <ShieldX size={13} /> Reject
                                                        </button>
                                                    )}
                                                    <Link className="btn-edit" to={href(`services/catalog/${sid}/edit`)}>
                                                        <Pencil size={13} /> Edit
                                                    </Link>
                                                    {r.approval_status === 'approved' && (
                                                        <Action
                                                            path={`services/catalog/${sid}/toggle`}
                                                            label={String(r.status).toLowerCase() === 'active' ? 'Pause' : 'Activate'}
                                                        />
                                                    )}
                                                    <Action path={`services/catalog/${sid}/delete`} label="Delete" />
                                                </td>
                                            </tr>
                                        );
                                    })}
                                </tbody>
                            </table>
                        </div>
                        <Pagination value={data.services} params={params} update={updateParams} />
                    </>
                )}
            </section>

            {/* Service Preview Modal */}
            {viewing && (() => {
                const vid = String(viewing.id);
                const imgs = Array.isArray(viewing.images)
                    ? viewing.images.filter((u): u is string => typeof u === 'string' && u.length > 0)
                    : typeof viewing.image === 'string' && viewing.image
                        ? [viewing.image]
                        : [];
                const incs = toList(viewing.inclusions);
                const excs = toList(viewing.exclusions);
                const vTitle = text(viewing.title);
                return (
                    <div className="modal-backdrop" role="dialog" aria-modal="true" onClick={() => setViewing(null)}>
                        <div className="modal-card ret-modal-card" onClick={e => e.stopPropagation()}>
                            <div className="detail-card-head">
                                <div className="detail-title-group">
                                    <span className="svc-cat-badge">{text(viewing.category_name)}</span>
                                    <h2>{vTitle}</h2>
                                    <Value v={viewing.status} kind="status" colKey="status" />
                                </div>
                                <button type="button" className="secondary" onClick={() => setViewing(null)}>
                                    <X size={15} /> Close
                                </button>
                            </div>

                            <div className="ret-modal-body">
                                {imgs.length > 0 && (
                                    <div className="svc-modal-gallery">
                                        {imgs.map((url, idx) => (
                                            <button
                                                key={`${url}-${idx}`}
                                                type="button"
                                                className="svc-modal-thumb"
                                                onClick={() => setLightbox({ images: imgs, index: idx, title: vTitle })}
                                            >
                                                <img src={url} alt={vTitle} />
                                            </button>
                                        ))}
                                    </div>
                                )}

                                <div className="ret-top-grid">
                                    <div className="ret-info-box">
                                        <span className="ret-box-label">Pricing &amp; Duration</span>
                                        <div className="ret-req-split">
                                            <div>
                                                <strong className="amount-highlight" style={{ fontSize: '18px' }}>{money(viewing.base_price)}</strong>
                                                <div className="muted fine"><Clock size={12} style={{ verticalAlign: 'middle' }} /> {text(viewing.duration)}</div>
                                            </div>
                                            <div className="count-pill">{Number(viewing.bookings_count ?? 0)} bookings</div>
                                        </div>
                                    </div>
                                    <div className="ret-info-box">
                                        <span className="ret-box-label">Assigned Provider</span>
                                        <div>
                                            <strong>{text(viewing.provider) !== '—' ? text(viewing.provider) : 'Unassigned'}</strong>
                                            {viewing.provider_rating != null && (
                                                <div className="muted fine">★ {Number(viewing.provider_rating).toFixed(1)} rating</div>
                                            )}
                                        </div>
                                    </div>
                                </div>

                                {text(viewing.description) !== '—' && (
                                    <div>
                                        <span className="ret-section-label">Description</span>
                                        <div className="bk-note-read">{text(viewing.description)}</div>
                                    </div>
                                )}

                                {(incs.length > 0 || excs.length > 0) && (
                                    <div className="svc-inc-exc-grid">
                                        <div>
                                            <div className="svc-sub-label inc"><Check size={13} /> Inclusions</div>
                                            <div className="svc-tag-list">
                                                {incs.length > 0 ? incs.map((x, i) => (
                                                    <span key={`${x}-${i}`} className="svc-tag inc"><Check size={11} /> {x}</span>
                                                )) : <span className="muted fine">— None specified</span>}
                                            </div>
                                        </div>
                                        <div>
                                            <div className="svc-sub-label exc"><X size={13} /> Exclusions</div>
                                            <div className="svc-tag-list">
                                                {excs.length > 0 ? excs.map((x, i) => (
                                                    <span key={`${x}-${i}`} className="svc-tag exc"><X size={11} /> {x}</span>
                                                )) : <span className="muted fine">— None specified</span>}
                                            </div>
                                        </div>
                                    </div>
                                )}
                            </div>

                            <div className="modal-footer ret-modal-footer">
                                <button type="button" className="secondary" onClick={() => setViewing(null)}>Close</button>
                                <Link className="primary" to={href(`services/catalog/${vid}/edit`)}>
                                    <Pencil size={14} /> Edit Service Listing
                                </Link>
                            </div>
                        </div>
                    </div>
                );
            })()}

            {lightbox && (
                <ImageLightbox
                    images={lightbox.images}
                    initialIndex={lightbox.index}
                    title={lightbox.title}
                    onClose={() => setLightbox(null)}
                />
            )}

            {rejecting && (
                <div className="modal-backdrop" role="dialog" aria-modal="true" onClick={() => setRejecting(null)}>
                    <div className="modal-card" onClick={e => e.stopPropagation()}>
                        <div className="detail-card-head">
                            <h3>Reject Service: {text(rejecting.title)}</h3>
                            <button type="button" className="secondary" onClick={() => setRejecting(null)}>
                                <X size={15} /> Close
                            </button>
                        </div>
                        <div className="detail-body">
                            <label className="kyc-notes-field">
                                Rejection Reason (shown to provider)
                                <textarea
                                    rows={3}
                                    value={rejectReason}
                                    onChange={e => setRejectReason(e.target.value)}
                                    placeholder="Explain what needs to be fixed before approval..."
                                    disabled={rejectMut.isPending}
                                />
                            </label>
                        </div>
                        <div className="modal-footer">
                            <button type="button" className="secondary" onClick={() => setRejecting(null)}>
                                Cancel
                            </button>
                            <button
                                type="button"
                                className="btn-reject"
                                disabled={rejectMut.isPending}
                                onClick={() => rejectMut.mutate({ id: String(rejecting.id), reason: rejectReason })}
                            >
                                <ShieldX size={15} /> {rejectMut.isPending ? 'Rejecting…' : 'Confirm Reject'}
                            </button>
                        </div>
                    </div>
                </div>
            )}
        </div>
    );
}
