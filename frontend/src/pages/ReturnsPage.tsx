import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import {
    AlertCircle,
    Check,
    CheckCircle2,
    Clock,
    Download,
    Eye,
    FileText,
    RotateCcw,
    Search,
    User,
    X,
    XCircle,
} from 'lucide-react';
import { errorText, itemImages, money, obj, portalUrl, rows, text, write, type Row } from '../api';
import { href, showToast, useData } from '../lib/portal';
import { ErrorState, Loading } from '../components/Feedback';
import { ImageLightbox, ThumbStrip } from '../components/ImageLightbox';
import { Pagination } from '../components/Pagination';
import { SafeImage } from '../components/SafeImage';
import { Value } from '../components/Table';

function formatDate(raw: unknown) {
    if (!raw) return '—';
    const s = String(raw).replace('T', ' ').slice(0, 16);
    const [d, t] = s.split(' ');
    return t ? `${d} · ${t}` : d;
}

export function ReturnsPage() {
    const qc = useQueryClient();
    const [searchParams, setSearchParams] = useSearchParams();
    const params = Object.fromEntries(searchParams.entries());
    const [searchText, setSearchText] = useState(params.q ?? '');
    const [viewing, setViewing] = useState<Row | null>(null);
    const [noteText, setNoteText] = useState('');
    const [lightbox, setLightbox] = useState<{ images: string[]; index: number; title: string } | null>(null);

    const q = useData('ecom/returns', params);
    const data = q.data ?? {};
    const summary = obj(data.return_summary);
    const list = rows(data.returns);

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

    const actionMutation = useMutation({
        mutationFn: ({ retId, action, notes }: { retId: string; action: string; notes?: string }) => {
            const fd = new FormData();
            if (notes !== undefined) fd.append('admin_notes', notes);
            return write(`ecom/returns/${retId}/${action}/`, fd);
        },
        onSuccess: async (res, vars) => {
            if (res?.message) showToast(res.message);
            await qc.invalidateQueries({ queryKey: ['admin'] });
            if (vars.action !== 'note') setViewing(null);
        },
    });

    const openReturnModal = (row: Row) => {
        setViewing(row);
        setNoteText(typeof row.admin_notes === 'string' ? row.admin_notes : '');
    };

    const statusCards = [
        { key: '', label: 'All Returns', count: Number(summary.all ?? 0), icon: <RotateCcw size={17} />, tone: 'wine' },
        { key: 'REQUESTED', label: 'Requested', count: Number(summary.requested ?? 0), icon: <Clock size={17} />, tone: 'amber' },
        { key: 'APPROVED', label: 'Approved', count: Number(summary.approved ?? 0), icon: <CheckCircle2 size={17} />, tone: 'blue' },
        { key: 'COMPLETED', label: 'Completed', count: Number(summary.completed ?? 0), icon: <Check size={17} />, tone: 'green' },
        { key: 'REJECTED', label: 'Rejected', count: Number(summary.rejected ?? 0), icon: <XCircle size={17} />, tone: 'red' },
    ];

    const exportHref = portalUrl(`ecom/returns/?export=csv${searchParams.toString() ? `&${searchParams.toString()}` : ''}`);

    return (
        <div className="ord-page">
            <div className="ord-header">
                <div>
                    <div className="ret-title-row">
                        <h2>Returns &amp; Refunds</h2>
                        <span className="count-pill">{Number(summary.all ?? list.length)} Requests</span>
                    </div>
                    <p className="muted fine">Process return requests, issue wallet refunds, and track item returns.</p>
                </div>
                <div className="ret-header-tools">
                    <a className="secondary" href={exportHref}>
                        <Download size={15} /> Export CSV
                    </a>
                    <form
                        className="ret-search-form"
                        onSubmit={e => {
                            e.preventDefault();
                            setFilter('q', searchText.trim());
                        }}
                    >
                        <Search size={15} className="ord-search-icon" />
                        <input
                            type="text"
                            placeholder="Search by Order ID, customer..."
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
            </div>

            {/* 5 KPI Cards */}
            <div className="ret-kpi-strip">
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

            {/* Returns Table */}
            <section className="panel">
                <div className="panel-toolbar compact">
                    <div className="toolbar-meta">
                        <strong>Returns &amp; refunds</strong>
                        <span className="count-pill">{list.length}</span>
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
                                        <th>Order</th>
                                        <th>Customer</th>
                                        <th>Reason</th>
                                        <th>Status</th>
                                        <th>Refund</th>
                                        <th>Requested</th>
                                        <th>Actions</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {list.length === 0 ? (
                                        <tr>
                                            <td colSpan={7} className="empty">No return requests found.</td>
                                        </tr>
                                    ) : list.map((r: Row) => {
                                        const rid = String(r.id);
                                        const custImg = typeof r.customer_image === 'string' && r.customer_image ? r.customer_image : null;
                                        const rStatus = String(r.status ?? '').toUpperCase();
                                        return (
                                            <tr key={rid}>
                                                <td>
                                                    <code className="code-badge">{text(r.order_number)}</code>
                                                </td>
                                                <td>
                                                    <div className="order-item-cell">
                                                        <SafeImage
                                                            src={custImg}
                                                            alt={text(r.customer)}
                                                            className="provider-avatar"
                                                            fallback={<span className="provider-avatar-empty"><User size={15} /></span>}
                                                        />
                                                        <div>
                                                            <strong className="cell-primary">{text(r.customer)}</strong>
                                                            {Boolean(r.customer_phone) && (
                                                                <div className="muted fine">{text(r.customer_phone)}</div>
                                                            )}
                                                        </div>
                                                    </div>
                                                </td>
                                                <td className="ret-reason-cell">{text(r.reason)}</td>
                                                <td><Value v={r.status} kind="status" /></td>
                                                <td><span className="amount">{money(r.refund_amount)}</span></td>
                                                <td><span className="date-cell">{formatDate(r.created_at)}</span></td>
                                                <td className="actions">
                                                    <button type="button" className="btn-view" onClick={() => openReturnModal(r)}>
                                                        <Eye size={13} /> View
                                                    </button>
                                                    {rStatus === 'REQUESTED' && (
                                                        <button
                                                            type="button"
                                                            className="btn-action"
                                                            disabled={actionMutation.isPending}
                                                            onClick={() => actionMutation.mutate({ retId: rid, action: 'approve' })}
                                                        >
                                                            Approve Return
                                                        </button>
                                                    )}
                                                    {['APPROVED', 'PICKED_UP'].includes(rStatus) && (
                                                        <button
                                                            type="button"
                                                            className="btn-action"
                                                            disabled={actionMutation.isPending}
                                                            onClick={() => actionMutation.mutate({ retId: rid, action: 'refund' })}
                                                        >
                                                            Process Refund
                                                        </button>
                                                    )}
                                                </td>
                                            </tr>
                                        );
                                    })}
                                </tbody>
                            </table>
                        </div>
                        <Pagination value={data.returns} params={params} update={updateParams} />
                    </>
                )}
            </section>

            {/* Return Request Details Modal */}
            {viewing && (
                <div className="modal-backdrop" role="dialog" aria-modal="true" onClick={() => setViewing(null)}>
                    <div className="modal-card ret-modal-card" onClick={e => e.stopPropagation()}>
                        <div className="detail-card-head">
                            <div className="detail-title-group">
                                <span className="code-badge">{text(viewing.order_number)}</span>
                                <h2>Return Request Details</h2>
                                <Value v={viewing.status} kind="status" />
                            </div>
                            <button type="button" className="secondary" onClick={() => setViewing(null)}>
                                <X size={15} /> Close
                            </button>
                        </div>

                        <div className="ret-modal-body">
                            {/* Top 2 Info Boxes */}
                            <div className="ret-top-grid">
                                <div className="ret-info-box">
                                    <span className="ret-box-label">Customer Information</span>
                                    <div className="order-item-cell">
                                        <SafeImage
                                            src={typeof viewing.customer_image === 'string' ? viewing.customer_image : null}
                                            alt={text(viewing.customer)}
                                            className="ord-avatar-lg"
                                            fallback={<span className="ord-avatar-lg-empty"><User size={19} /></span>}
                                        />
                                        <div>
                                            <strong className="ord-person-name">{text(viewing.customer)}</strong>
                                            <div className="muted fine">
                                                {Number(viewing.customer_orders_count ?? 0) > 3 ? 'Regular Buyer · ' : ''}
                                                {Boolean(viewing.customer_phone) ? `Contact: ${text(viewing.customer_phone)}` : 'Registered Customer'}
                                            </div>
                                        </div>
                                    </div>
                                </div>

                                <div className="ret-info-box ret-req-info">
                                    <span className="ret-box-label">Request Info</span>
                                    <div className="ret-req-split">
                                        <div>
                                            <span className="muted fine">Requested On</span>
                                            <div className="ret-req-date">{formatDate(viewing.created_at)}</div>
                                        </div>
                                        <div className="ret-refund-box">
                                            <strong className="ret-refund-amt">{money(viewing.refund_amount)}</strong>
                                            <span className="muted fine">
                                                {String(viewing.status).toUpperCase() === 'REFUNDED' ? 'Refunded Amount' : 'Requested Refund'}
                                            </span>
                                        </div>
                                    </div>
                                </div>
                            </div>

                            {/* Return Reason */}
                            <div>
                                <span className="ret-section-label">Return Reason</span>
                                <div className="ret-reason-card">
                                    <span className="ret-reason-icon"><AlertCircle size={16} /></span>
                                    <div>
                                        <strong>Customer Return Reason</strong>
                                        <p className="muted">{text(viewing.reason)}</p>
                                    </div>
                                </div>
                            </div>

                            {/* Order Items Affected */}
                            {rows(viewing.items).length > 0 && (
                                <div>
                                    <span className="ret-section-label">Order Items Affected</span>
                                    <div className="ret-items-list">
                                        {rows(viewing.items).map((item, idx) => {
                                            const imgs = itemImages(item);
                                            return (
                                                <div key={String(item.id ?? idx)} className="ret-item-card">
                                                    <ThumbStrip
                                                        images={imgs}
                                                        alt={text(item.product_title)}
                                                        onOpen={i => setLightbox({ images: imgs, index: i, title: text(item.product_title) })}
                                                    />
                                                    <div>
                                                        <strong>{text(item.product_title)}</strong>
                                                        <div className="muted fine">
                                                            Qty: {text(item.quantity)} · Item Total: {money(item.total_price)}
                                                            {viewing.order_total != null ? ` · Order Total: ${money(viewing.order_total)}` : ''}
                                                        </div>
                                                    </div>
                                                </div>
                                            );
                                        })}
                                    </div>
                                </div>
                            )}

                            {/* Admin Notes */}
                            <div className="ret-notes-block">
                                <span className="ret-section-label">Admin Notes</span>
                                <textarea
                                    rows={2}
                                    placeholder="Add internal notes (e.g., packaging damage verified with delivery partner)..."
                                    value={noteText}
                                    onChange={e => setNoteText(e.target.value)}
                                />
                                <div>
                                    <button
                                        type="button"
                                        className="secondary ret-save-note-btn"
                                        disabled={actionMutation.isPending}
                                        onClick={() => actionMutation.mutate({ retId: String(viewing.id), action: 'note', notes: noteText })}
                                    >
                                        + Save Note
                                    </button>
                                </div>
                            </div>

                            {actionMutation.isError && <p className="small-error">{errorText(actionMutation.error)}</p>}
                        </div>

                        <div className="modal-footer ret-modal-footer">
                            <Link className="secondary" to={href(`ecom/orders/${viewing.order_id}`)}>
                                <FileText size={14} /> View Full Order
                            </Link>
                            <div className="toolbar-actions">
                                {String(viewing.status).toUpperCase() !== 'REFUNDED' && String(viewing.status).toUpperCase() !== 'REJECTED' && (
                                    <button
                                        type="button"
                                        className="btn-delete"
                                        disabled={actionMutation.isPending}
                                        onClick={() => actionMutation.mutate({ retId: String(viewing.id), action: 'reject', notes: noteText })}
                                    >
                                        <X size={14} /> Decline Request
                                    </button>
                                )}
                                {String(viewing.status).toUpperCase() === 'REQUESTED' && (
                                    <button
                                        type="button"
                                        className="secondary"
                                        disabled={actionMutation.isPending}
                                        onClick={() => actionMutation.mutate({ retId: String(viewing.id), action: 'approve', notes: noteText })}
                                    >
                                        Approve Only
                                    </button>
                                )}
                                {['REQUESTED', 'APPROVED', 'PICKED_UP'].includes(String(viewing.status).toUpperCase()) && (
                                    <button
                                        type="button"
                                        className="primary"
                                        disabled={actionMutation.isPending}
                                        onClick={() => actionMutation.mutate({ retId: String(viewing.id), action: 'refund', notes: noteText })}
                                    >
                                        <Check size={14} /> Approve Return &amp; Refund {money(viewing.refund_amount)}
                                    </button>
                                )}
                            </div>
                        </div>
                    </div>
                </div>
            )}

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
