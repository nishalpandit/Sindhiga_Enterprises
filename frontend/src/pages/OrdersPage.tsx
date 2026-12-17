import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
    Bike,
    CheckCircle2,
    Clock,
    Download,
    Eye,
    FileText,
    Package,
    RefreshCw,
    Search,
    ShoppingCart,
    User,
    UserCheck,
} from 'lucide-react';
import { itemImages, money, obj, portalUrl, rows, text, type Row } from '../api';
import { href, useData } from '../lib/portal';
import { printOrderInvoice } from '../lib/invoice';
import { ErrorState, Loading } from '../components/Feedback';
import { ImageLightbox, ThumbStrip } from '../components/ImageLightbox';
import { Pagination } from '../components/Pagination';
import { Action, DispatchAction } from '../components/RowActions';
import { SafeImage } from '../components/SafeImage';
import { Value } from '../components/Table';

function formatOrderDate(raw: unknown) {
    const s = String(raw ?? '').replace('T', ' ').slice(0, 16);
    if (!s) return '—';
    const [d, t] = s.split(' ');
    return t ? `${d} · ${t}` : d;
}

export function OrdersPage() {
    const [searchParams, setSearchParams] = useSearchParams();
    const params = Object.fromEntries(searchParams.entries());
    const [searchText, setSearchText] = useState(params.q ?? '');
    const [quickAssignId, setQuickAssignId] = useState<string | null>(null);
    const [lightbox, setLightbox] = useState<{ images: string[]; index: number; title: string } | null>(null);

    const q = useData('ecom/orders', params);
    const data = q.data ?? {};
    const summary = obj(data.order_summary);
    const list = rows(data.orders);
    const riders = rows(data.available_riders);

    const activeStatus = params.status ?? '';
    const activeDate = params.date_range ?? '';
    const activeMethod = params.method ?? '';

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
        { key: '', label: 'All Orders', count: Number(summary.all ?? 0), icon: <ShoppingCart size={18} />, tone: 'wine' },
        { key: 'PENDING', label: 'Pending', count: Number(summary.pending ?? 0), icon: <Clock size={18} />, tone: 'amber' },
        { key: 'PACKED', label: 'Packed', count: Number(summary.packed ?? 0), icon: <Package size={18} />, tone: 'orange' },
        { key: 'ASSIGNED', label: 'Assigned', count: Number(summary.assigned ?? 0), icon: <UserCheck size={18} />, tone: 'blue' },
        { key: 'OUT_FOR_DELIVERY', label: 'Out for Delivery', count: Number(summary.out_for_delivery ?? 0), icon: <Bike size={18} />, tone: 'indigo' },
        { key: 'DELIVERED', label: 'Delivered', count: Number(summary.delivered ?? 0), icon: <CheckCircle2 size={18} />, tone: 'green' },
    ];

    const exportHref = portalUrl(`ecom/orders/?export=csv${searchParams.toString() ? `&${searchParams.toString()}` : ''}`);

    return (
        <div className="ord-page">
            <div className="ord-header">
                <div>
                    <h2>Orders Management</h2>
                    <p className="muted fine">Track customer orders, manage packing statuses, and dispatch delivery partners.</p>
                </div>
                <div className="toolbar-actions">
                    <a className="secondary" href={exportHref}>
                        <Download size={15} /> Export Orders
                    </a>
                    <button type="button" className="secondary" onClick={() => q.refetch()} disabled={q.isFetching}>
                        <RefreshCw size={15} /> Refresh
                    </button>
                </div>
            </div>

            {/* KPI Status Strip */}
            <div className="ord-kpi-strip">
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

            {/* Filters + Table Panel */}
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
                            placeholder="Search by Order ID, customer name, phone, or city..."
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
                            { value: '', label: 'All Time' },
                            { value: 'today', label: 'Today' },
                            { value: 'yesterday', label: 'Yesterday' },
                            { value: 'last_7', label: 'Last 7 Days' },
                        ].map(d => (
                            <button
                                key={d.label}
                                type="button"
                                className={`chip-btn ${activeDate === d.value ? 'active' : ''}`}
                                onClick={() => setFilter('date_range', d.value)}
                            >
                                {d.label}
                            </button>
                        ))}
                    </div>

                    <div className="ord-chip-filters">
                        {[
                            { value: '', label: 'All Payments' },
                            { value: 'ONLINE', label: 'Online' },
                            { value: 'COD', label: 'COD' },
                        ].map(m => (
                            <button
                                key={m.label}
                                type="button"
                                className={`chip-btn ${activeMethod === m.value ? 'active' : ''}`}
                                onClick={() => setFilter('method', m.value)}
                            >
                                {m.label}
                            </button>
                        ))}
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
                                        <th>Order ID &amp; Date</th>
                                        <th>Customer</th>
                                        <th>Items Ordered</th>
                                        <th>Amount &amp; Payment</th>
                                        <th>Delivery Partner</th>
                                        <th>Status</th>
                                        <th>Actions</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {list.length === 0 ? (
                                        <tr>
                                            <td colSpan={7} className="empty">No matching orders found.</td>
                                        </tr>
                                    ) : list.map((r: Row) => {
                                        const orderId = String(r.id);
                                        const orderItems = rows(r.items);
                                        const firstItem = orderItems[0];
                                        const firstImgs = firstItem ? itemImages(firstItem) : [];
                                        const totalQty = orderItems.reduce((sum, it) => sum + Number(it.quantity ?? 0), 0);
                                        const custImg = typeof r.customer_image === 'string' && r.customer_image ? r.customer_image : null;
                                        const dpImg = typeof r.delivery_partner_image === 'string' && r.delivery_partner_image ? r.delivery_partner_image : null;
                                        const hasPartner = Boolean(r.delivery_partner_id) && text(r.delivery_partner) !== '—';
                                        const orderStatus = String(r.order_status);
                                        const canPack = ['PENDING', 'CONFIRMED'].includes(orderStatus);
                                        const canAssign = orderStatus === 'PACKED' && !r.delivery_partner_id;
                                        const canReassign = ['PACKED', 'ASSIGNED'].includes(orderStatus) && hasPartner;

                                        return (
                                            <tr key={orderId}>
                                                <td>
                                                    <Link className="ord-id-link" to={href(`ecom/orders/${orderId}`)}>
                                                        {text(r.order_number)}
                                                    </Link>
                                                    <div className="muted fine">{formatOrderDate(r.created_at)}</div>
                                                </td>
                                                <td>
                                                    <div className="order-item-cell">
                                                        <SafeImage
                                                            src={custImg}
                                                            alt={text(r.customer_name)}
                                                            className="provider-avatar"
                                                            fallback={<span className="provider-avatar-empty"><User size={15} /></span>}
                                                        />
                                                        <div>
                                                            <strong className="cell-primary">{text(r.customer_name)}</strong>
                                                            <div className="muted fine">
                                                                {[text(r.delivery_city), text(r.customer_phone)].filter(v => v !== '—').join(' · ')}
                                                            </div>
                                                        </div>
                                                    </div>
                                                </td>
                                                <td>
                                                    {firstItem ? (
                                                        <div className="order-item-cell">
                                                            <ThumbStrip
                                                                images={firstImgs.slice(0, 1)}
                                                                alt={text(firstItem.product_title)}
                                                                onOpen={() => {
                                                                    if (firstImgs.length) setLightbox({ images: firstImgs, index: 0, title: text(firstItem.product_title) });
                                                                }}
                                                            />
                                                            <div>
                                                                <strong className="cell-primary">{text(firstItem.product_title)}</strong>
                                                                <div className="muted fine">
                                                                    Qty: {totalQty}{orderItems.length > 1 ? ` · ${orderItems.length} items` : ''}
                                                                </div>
                                                            </div>
                                                        </div>
                                                    ) : (
                                                        <span className="muted">—</span>
                                                    )}
                                                </td>
                                                <td>
                                                    <div className="ord-amt-cell">
                                                        <strong className="amount">{money(r.total_amount)}</strong>
                                                        <span className={`ord-pay-pill ${String(r.payment_status).toUpperCase() === 'PAID' ? 'paid' : 'pending'}`}>
                                                            {text(r.payment_method)} · {text(r.payment_status)}
                                                        </span>
                                                    </div>
                                                </td>
                                                <td>
                                                    {hasPartner ? (
                                                        <div className="ord-partner-stack">
                                                            <div className="order-item-cell">
                                                                <SafeImage
                                                                    src={dpImg}
                                                                    alt={text(r.delivery_partner)}
                                                                    className="provider-avatar"
                                                                    fallback={<span className="provider-avatar-empty"><User size={14} /></span>}
                                                                />
                                                                <div>
                                                                    <span className="cell-primary">{text(r.delivery_partner)}</span>
                                                                    {r.delivery_partner_rating != null && (
                                                                        <div className="muted fine">★ {Number(r.delivery_partner_rating).toFixed(1)}</div>
                                                                    )}
                                                                </div>
                                                            </div>
                                                            {canReassign && (
                                                                quickAssignId === orderId ? (
                                                                    <div className="ord-quick-assign" style={{ display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center' }}>
                                                                        <DispatchAction
                                                                            path={`delivery/assignments/${orderId}/`}
                                                                            field="partner_id"
                                                                            candidates={riders}
                                                                            idKey="user_id"
                                                                            defaultValue={r.delivery_partner_id ? String(r.delivery_partner_id) : ''}
                                                                            label="Reassign"
                                                                        />
                                                                        <Action path={`ecom/orders/${orderId}/unassign`} label="Unassign" />
                                                                    </div>
                                                                ) : (
                                                                    <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginTop: 4 }}>
                                                                        <button
                                                                            type="button"
                                                                            className="btn-assign ord-quick-btn"
                                                                            onClick={() => setQuickAssignId(orderId)}
                                                                        >
                                                                            Reassign
                                                                        </button>
                                                                        <Action path={`ecom/orders/${orderId}/unassign`} label="Unassign" />
                                                                    </div>
                                                                )
                                                            )}
                                                        </div>
                                                    ) : canAssign ? (
                                                        quickAssignId === orderId ? (
                                                            <div className="ord-quick-assign">
                                                                <DispatchAction
                                                                    path={`delivery/assignments/${orderId}/`}
                                                                    field="partner_id"
                                                                    candidates={riders}
                                                                    idKey="user_id"
                                                                    label="Assign"
                                                                />
                                                            </div>
                                                        ) : (
                                                            <div className="ord-partner-stack">
                                                                <span className="ord-unassigned-pill">— Unassigned</span>
                                                                <button
                                                                    type="button"
                                                                    className="btn-assign ord-quick-btn"
                                                                    onClick={() => setQuickAssignId(orderId)}
                                                                >
                                                                    + Quick Assign
                                                                </button>
                                                            </div>
                                                        )
                                                    ) : canPack ? (
                                                        <div className="ord-partner-stack">
                                                            <span className="ord-unassigned-pill">— Needs Packing</span>
                                                            <Action path={`ecom/orders/${orderId}/pack`} label="Mark Packed" />
                                                        </div>
                                                    ) : (
                                                        <span className="ord-unassigned-pill">— Unassigned</span>
                                                    )}
                                                </td>
                                                <td>
                                                    <Value v={r.order_status} kind="status" />
                                                </td>
                                                <td className="actions">
                                                    <Link className="btn-view" to={href(`ecom/orders/${orderId}`)}>
                                                        <Eye size={13} /> View
                                                    </Link>
                                                    <button
                                                        type="button"
                                                        className="secondary ord-inv-btn"
                                                        onClick={() => printOrderInvoice(r, orderItems)}
                                                    >
                                                        <FileText size={13} /> Invoice
                                                    </button>
                                                </td>
                                            </tr>
                                        );
                                    })}
                                </tbody>
                            </table>
                        </div>
                        <Pagination value={data.orders} params={params} update={updateParams} />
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
