import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import {
    ArrowLeft,
    CheckCircle2,
    Clock,
    MapPin,
    Package,
    Phone,
    Printer,
    Star,
    Truck,
    User,
    UserCheck,
    XCircle,
} from 'lucide-react';
import { errorText, itemImages, money, obj, rows, text, write, type Row } from '../api';
import { href, showToast, useData } from '../lib/portal';
import { printOrderInvoice } from '../lib/invoice';
import { ErrorState, Loading } from '../components/Feedback';
import { ImageLightbox, ThumbStrip } from '../components/ImageLightbox';
import { Action, DispatchAction } from '../components/RowActions';
import { SafeImage } from '../components/SafeImage';
import { Value } from '../components/Table';

function formatTs(raw: unknown) {
    if (!raw) return null;
    const s = String(raw).replace('T', ' ').slice(0, 16);
    return s || null;
}

const STEP_RANK: Record<string, number> = {
    PENDING: 1,
    CONFIRMED: 1,
    PACKED: 2,
    ASSIGNED: 3,
    PICKED_UP: 4,
    OUT_FOR_DELIVERY: 4,
    DELIVERED: 5,
    RETURN_REQUESTED: 5,
    RETURNED: 5,
    CANCELLED: 0,
};

function SubOrderCard({ sub, riders }: { sub: Row; riders: Row[] }) {
    const qc = useQueryClient();
    const [mode, setMode] = useState(String(sub.fulfillment_mode ?? 'third_party'));
    const [courier, setCourier] = useState(String(sub.courier_name ?? ''));
    const [trackingNo, setTrackingNo] = useState(String(sub.tracking_number ?? ''));
    const [trackingUrl, setTrackingUrl] = useState(String(sub.tracking_url ?? ''));
    const [status, setStatus] = useState(String(sub.status ?? 'PENDING'));
    const [partnerId, setPartnerId] = useState(sub.delivery_partner_id ? String(sub.delivery_partner_id) : '');

    const updateMutation = useMutation({
        mutationFn: () => {
            const fd = new FormData();
            fd.set('fulfillment_mode', mode);
            fd.set('status', status);
            fd.set('courier_name', courier.trim());
            fd.set('tracking_number', trackingNo.trim());
            fd.set('tracking_url', trackingUrl.trim());
            if (mode === 'platform_delivery' && partnerId) fd.set('partner_id', partnerId);
            return write(`ecom/sub-orders/${sub.id}/dispatch/`, fd);
        },
        onSuccess: async res => {
            if (res?.message) showToast(res.message);
            await qc.invalidateQueries({ queryKey: ['admin'] });
        },
    });

    const subItems = rows(sub.items);

    return (
        <div className="ord-item-row" style={{ gap: 10 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                    <code className="code-badge">{text(sub.sub_order_number)}</code>
                    <strong>{text(sub.seller_name)}</strong>
                </div>
                <Value v={sub.status} kind="status" />
            </div>
            <div className="muted fine">
                {subItems.map(it => `${text(it.product_title)} ×${text(it.quantity)}`).join(', ')}
            </div>
            <div className="muted fine">
                Subtotal: <strong>{money(sub.items_subtotal)}</strong> · Commission ({text(sub.commission_percent)}%): <strong>{money(sub.commission_amount)}</strong> · Net Payout: <strong>{money(sub.net_seller_payout)}</strong>
            </div>
            <form
                style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: 8 }}
                onSubmit={e => {
                    e.preventDefault();
                    updateMutation.mutate();
                }}
            >
                <label>
                    <span className="field-label">Fulfillment</span>
                    <select value={mode} onChange={e => setMode(e.target.value)}>
                        <option value="third_party">3rd-Party Courier</option>
                        <option value="self_delivery">Seller Self-Delivery</option>
                        <option value="platform_delivery">Platform Delivery Partner</option>
                    </select>
                </label>
                <label>
                    <span className="field-label">Sub-Order Status</span>
                    <select value={status} onChange={e => setStatus(e.target.value)}>
                        {['PENDING', 'CONFIRMED', 'PACKED', 'SHIPPED', 'OUT_FOR_DELIVERY', 'DELIVERED', 'CANCELLED'].map(st => (
                            <option key={st} value={st}>{st.replace(/_/g, ' ')}</option>
                        ))}
                    </select>
                </label>
                {mode === 'third_party' ? (
                    <>
                        <label>
                            <span className="field-label">Courier Name</span>
                            <input type="text" placeholder="e.g. Delhivery, BlueDart" value={courier} onChange={e => setCourier(e.target.value)} />
                        </label>
                        <label>
                            <span className="field-label">Tracking #</span>
                            <input type="text" placeholder="AWB / Tracking number" value={trackingNo} onChange={e => setTrackingNo(e.target.value)} />
                        </label>
                        <label style={{ gridColumn: '1 / -1' }}>
                            <span className="field-label">Tracking URL (optional)</span>
                            <input type="url" placeholder="https://..." value={trackingUrl} onChange={e => setTrackingUrl(e.target.value)} />
                        </label>
                    </>
                ) : mode === 'platform_delivery' ? (
                    <label style={{ gridColumn: '1 / -1' }}>
                        <span className="field-label">Delivery Partner Fallback</span>
                        <select value={partnerId} onChange={e => setPartnerId(e.target.value)}>
                            <option value="">Select delivery partner</option>
                            {riders.map(r => (
                                <option key={String(r.user_id)} value={String(r.user_id)}>{text(r.name ?? r.username)}</option>
                            ))}
                        </select>
                    </label>
                ) : null}
                <div style={{ gridColumn: '1 / -1', display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                    {trackingUrl ? (
                        <a className="link-button" href={trackingUrl} target="_blank" rel="noreferrer">Open Tracking Link</a>
                    ) : <span />}
                    <button className="btn-inline btn-inline-dirty" disabled={updateMutation.isPending}>
                        {updateMutation.isPending ? 'Saving…' : 'Update Fulfillment'}
                    </button>
                </div>
                {updateMutation.isError && <span className="small-error" style={{ gridColumn: '1 / -1' }}>{errorText(updateMutation.error)}</span>}
            </form>
        </div>
    );
}

export function OrderDetail() {
    const { id } = useParams();
    const qc = useQueryClient();
    const q = useData(`ecom/orders/${id}`);
    const [lightbox, setLightbox] = useState<{ images: string[]; index: number; title: string } | null>(null);
    const [cancelling, setCancelling] = useState(false);
    const [cancelReason, setCancelReason] = useState('');
    const cancelMutation = useMutation({
        mutationFn: () => {
            const fd = new FormData();
            if (cancelReason.trim()) fd.set('reason', cancelReason.trim());
            return write(`ecom/orders/${id}/cancel/`, fd);
        },
        onSuccess: async res => {
            if (res?.message) showToast(res.message);
            setCancelling(false);
            setCancelReason('');
            await qc.invalidateQueries({ queryKey: ['admin'] });
        },
    });
    const data = q.data ?? {};
    const order = obj(data.order);
    const itemRows = rows(data.items);
    const subOrders = rows(order.sub_orders);
    const riders = rows(data.available_riders);

    if (q.isPending) return <Loading />;
    if (q.isError) return <ErrorState error={q.error} retry={() => q.refetch()} />;

    const orderStatus = String(order.order_status ?? 'PENDING').toUpperCase();
    const rank = STEP_RANK[orderStatus] ?? 1;
    const hasPartner = Boolean(order.delivery_partner_id) && text(order.delivery_partner) !== '—';
    const canPack = ['PENDING', 'CONFIRMED'].includes(orderStatus);
    const canAssign = ['PACKED', 'ASSIGNED'].includes(orderStatus);
    const canUnassign = ['PACKED', 'ASSIGNED'].includes(orderStatus) && hasPartner;
    const canCancel = ['PENDING', 'CONFIRMED', 'PACKED', 'ASSIGNED'].includes(orderStatus);
    const totalUnits = itemRows.reduce((acc, it) => acc + Number(it.quantity ?? 0), 0);

    const custImg = typeof order.customer_image === 'string' && order.customer_image ? order.customer_image : null;
    const dpImg = typeof order.delivery_partner_image === 'string' && order.delivery_partner_image ? order.delivery_partner_image : null;

    const progressSteps = [
        { label: 'Order Placed', ts: formatTs(order.created_at), done: rank >= 1 || orderStatus === 'CANCELLED', icon: <Clock size={14} /> },
        { label: 'Packed', ts: formatTs(order.packed_at), done: rank >= 2 || Boolean(order.packed_at), icon: <Package size={14} /> },
        { label: 'Assigned', ts: hasPartner ? text(order.delivery_partner) : null, done: rank >= 3 || hasPartner, icon: <UserCheck size={14} /> },
        { label: 'Out for Delivery', ts: formatTs(order.picked_up_at), done: rank >= 4 || Boolean(order.picked_up_at), icon: <Truck size={14} /> },
        { label: 'Delivered', ts: formatTs(order.delivered_at), done: rank >= 5 || Boolean(order.delivered_at), icon: <Star size={14} /> },
    ];

    const timelineEntries: Array<{ title: string; ts: string; detail: string }> = [];
    if (order.delivered_at || orderStatus === 'DELIVERED') {
        timelineEntries.push({
            title: 'Delivered',
            ts: formatTs(order.delivered_at) ?? formatTs(order.updated_at) ?? '',
            detail: hasPartner ? `Delivered by ${text(order.delivery_partner)}.` : 'Order marked as delivered.',
        });
    }
    if (order.picked_up_at || ['PICKED_UP', 'OUT_FOR_DELIVERY'].includes(orderStatus)) {
        timelineEntries.push({
            title: orderStatus === 'PICKED_UP' ? 'Picked Up' : 'Out for Delivery',
            ts: formatTs(order.picked_up_at) ?? formatTs(order.updated_at) ?? '',
            detail: hasPartner ? `Dispatched with ${text(order.delivery_partner)}.` : 'Order is in transit.',
        });
    }
    if (hasPartner || rank >= 3) {
        timelineEntries.push({
            title: 'Assigned',
            ts: formatTs(order.updated_at) ?? '',
            detail: hasPartner
                ? `Assigned to Delivery Partner ${text(order.delivery_partner)} (${text(order.delivery_assignment_status)}).`
                : 'Assigned to delivery partner.',
        });
    }
    if (order.packed_at || rank >= 2) {
        timelineEntries.push({
            title: 'Packed',
            ts: formatTs(order.packed_at) ?? '',
            detail: 'Items packed & ready for dispatch.',
        });
    }
    if (order.confirmed_at || orderStatus === 'CONFIRMED') {
        timelineEntries.push({
            title: 'Confirmed',
            ts: formatTs(order.confirmed_at) ?? '',
            detail: 'Order confirmed.',
        });
    }
    if (orderStatus === 'CANCELLED') {
        timelineEntries.push({
            title: 'Cancelled',
            ts: formatTs(order.updated_at) ?? '',
            detail: text(order.cancellation_reason) !== '—' ? text(order.cancellation_reason) : 'Order was cancelled.',
        });
    }
    timelineEntries.push({
        title: 'Placed',
        ts: formatTs(order.created_at) ?? '',
        detail: `Order placed (${money(order.total_amount)}, ${text(order.payment_method)} · ${text(order.payment_status)}).`,
    });

    const addressFull = [
        order.delivery_address_text,
        order.delivery_city,
        order.delivery_state,
        order.delivery_pincode,
    ].filter(Boolean).map(String).join(', ');

    return (
        <div className="ord-detail-page">
            {/* Top Bar */}
            <div className="ord-detail-head">
                <div className="ord-detail-title-group">
                    <Link className="secondary" to={href('ecom/orders')}>
                        <ArrowLeft size={15} /> Back to Orders
                    </Link>
                    <span className="code-badge">{text(order.order_number)}</span>
                    <h2>Order Details</h2>
                    <Value v={order.order_status} kind="status" />
                </div>
                <div className="toolbar-actions">
                    {Boolean(order.customer_phone) && (
                        <a className="secondary" href={`tel:${String(order.customer_phone)}`}>
                            <Phone size={14} /> Call Customer
                        </a>
                    )}
                    <button type="button" className="secondary" onClick={() => printOrderInvoice(order, itemRows)}>
                        <Printer size={14} /> Print Invoice
                    </button>
                    {canPack && <Action path={`ecom/orders/${id}/pack`} label="Mark Packed" />}
                    {canCancel && !cancelling && (
                        <button type="button" className="btn-action btn-action-warn" onClick={() => setCancelling(true)}>
                            <XCircle size={14} /> Cancel Order
                        </button>
                    )}
                </div>
            </div>

            {canCancel && cancelling && (
                <section className="panel" style={{ padding: '14px 18px', borderColor: '#fca5a5', background: '#fef2f2' }}>
                    <form
                        style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center' }}
                        onSubmit={e => {
                            e.preventDefault();
                            cancelMutation.mutate();
                        }}
                    >
                        <strong>Cancel {text(order.order_number)}?</strong>
                        <input
                            type="text"
                            style={{ flex: '1 1 240px', maxWidth: 380 }}
                            placeholder="Cancellation reason (restores stock & refunds paid order)"
                            value={cancelReason}
                            onChange={e => setCancelReason(e.target.value)}
                        />
                        <button className="btn-delete btn-delete-confirm" disabled={cancelMutation.isPending}>
                            {cancelMutation.isPending ? 'Cancelling…' : 'Confirm Cancel'}
                        </button>
                        <button
                            type="button"
                            className="secondary"
                            disabled={cancelMutation.isPending}
                            onClick={() => setCancelling(false)}
                        >
                            Keep Order
                        </button>
                        {cancelMutation.isError && <span className="small-error">{errorText(cancelMutation.error)}</span>}
                    </form>
                </section>
            )}

            {/* Order Progress Card */}
            <section className="panel ord-progress-card">
                <div className="ord-stepper">
                    {progressSteps.map((step, idx) => (
                        <div key={step.label} className={`ord-step ${step.done ? 'done' : ''}`}>
                            <div className="ord-step-node">
                                <span className="ord-step-circle">{step.done ? <CheckCircle2 size={14} /> : step.icon}</span>
                                {idx < progressSteps.length - 1 && <span className={`ord-step-line ${progressSteps[idx + 1].done ? 'done' : ''}`} />}
                            </div>
                            <div className="ord-step-text">
                                <strong>{step.label}</strong>
                                {step.ts && <span className="muted fine">{step.ts}</span>}
                            </div>
                        </div>
                    ))}
                </div>
                <div className="ord-progress-meta">
                    <div className="ord-progress-status">
                        <span className="muted">Status:</span>
                        <Value v={order.order_status} kind="status" />
                        {hasPartner && (
                            <span className="muted fine">
                                {orderStatus === 'DELIVERED' ? `Verified with ${text(order.delivery_partner)}` : `Partner: ${text(order.delivery_partner)}`}
                            </span>
                        )}
                    </div>
                    <div className="ord-progress-actions">
                        {canPack && <Action path={`ecom/orders/${id}/pack`} label="Mark Packed" />}
                        {canAssign && (
                            <DispatchAction
                                path={`delivery/assignments/${id}/`}
                                field="partner_id"
                                candidates={riders}
                                idKey="user_id"
                                defaultValue={order.delivery_partner_id ? String(order.delivery_partner_id) : ''}
                                label={hasPartner ? 'Reassign Partner' : 'Assign Delivery Partner'}
                            />
                        )}
                        {canUnassign && <Action path={`ecom/orders/${id}/unassign`} label="Unassign Partner" />}
                    </div>
                </div>
            </section>

            {/* 2-Column Details Grid */}
            <div className="ord-detail-grid">
                {/* Left Column: Cards 1, 2, 3 */}
                <div className="ord-detail-col">
                    {/* 1. Customer & Delivery Information */}
                    <section className="panel ord-card">
                        <h3 className="svc-card-title">1. Customer &amp; Delivery Information</h3>
                        <div className="ord-cust-top">
                            <div className="order-item-cell">
                                <SafeImage
                                    src={custImg}
                                    alt={text(order.customer_name)}
                                    className="ord-avatar-lg"
                                    fallback={<span className="ord-avatar-lg-empty"><User size={20} /></span>}
                                />
                                <div>
                                    <strong className="ord-person-name">{text(order.customer_name)}</strong>
                                    {Number(order.customer_orders_count ?? 0) > 0 && (
                                        <div className="muted fine">
                                            {Number(order.customer_orders_count) > 3 ? 'Regular Buyer · ' : ''}
                                            {String(order.customer_orders_count)} {Number(order.customer_orders_count) === 1 ? 'order' : 'orders'}
                                        </div>
                                    )}
                                </div>
                            </div>
                            <div className="ord-phone-box">
                                <span className="muted fine">Phone</span>
                                <div className="ord-phone-row">
                                    <strong>{text(order.customer_phone)}</strong>
                                    {Boolean(order.customer_phone) && (
                                        <a className="secondary ord-call-btn" href={`tel:${String(order.customer_phone)}`}>
                                            <Phone size={12} /> Call
                                        </a>
                                    )}
                                </div>
                            </div>
                        </div>
                        <div className="ord-address-block">
                            <span className="muted fine">Delivery Address</span>
                            <div className="ord-address-val">
                                <MapPin size={14} />
                                <span>{addressFull || '—'}</span>
                            </div>
                        </div>
                    </section>

                    {/* 2. Delivery & Fulfillment */}
                    <section className="panel ord-card">
                        <h3 className="svc-card-title">2. Delivery &amp; Fulfillment</h3>
                        <div className="ord-fulfill-row">
                            <div>
                                <span className="muted fine">Delivery Partner</span>
                                {hasPartner ? (
                                    <div className="order-item-cell ord-partner-box">
                                        <SafeImage
                                            src={dpImg}
                                            alt={text(order.delivery_partner)}
                                            className="provider-avatar"
                                            fallback={<span className="provider-avatar-empty"><User size={15} /></span>}
                                        />
                                        <div>
                                            <strong>{text(order.delivery_partner)}</strong>
                                            <div className="muted fine">
                                                {order.delivery_partner_rating != null ? `★ ${Number(order.delivery_partner_rating).toFixed(1)}` : ''}
                                                {order.delivery_partner_rating != null && Boolean(order.delivery_partner_phone) ? ' · ' : ''}
                                                {Boolean(order.delivery_partner_phone) ? String(order.delivery_partner_phone) : ''}
                                            </div>
                                        </div>
                                        {Boolean(order.delivery_partner_phone) && (
                                            <a className="secondary ord-call-btn" href={`tel:${String(order.delivery_partner_phone)}`}>
                                                <Phone size={12} /> Call
                                            </a>
                                        )}
                                    </div>
                                ) : (
                                    <div className="ord-partner-box">
                                        <span className="ord-unassigned-pill">— Unassigned</span>
                                    </div>
                                )}
                            </div>
                            <div>
                                <span className="muted fine">Assignment Status</span>
                                <div className="ord-assign-val">
                                    <Value v={order.delivery_assignment_status} kind="status" />
                                    {Boolean(order.delivered_at) && <span className="muted fine">{formatTs(order.delivered_at)}</span>}
                                </div>
                            </div>
                        </div>
                        {canAssign && (
                            <div className="ord-dispatch-box" style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center' }}>
                                <DispatchAction
                                    path={`delivery/assignments/${id}/`}
                                    field="partner_id"
                                    candidates={riders}
                                    idKey="user_id"
                                    defaultValue={order.delivery_partner_id ? String(order.delivery_partner_id) : ''}
                                    label={hasPartner ? 'Reassign Partner' : 'Assign Delivery Partner'}
                                />
                                {canUnassign && <Action path={`ecom/orders/${id}/unassign`} label="Unassign Partner" />}
                            </div>
                        )}
                    </section>

                    {/* 3. Payment & Financials */}
                    <section className="panel ord-card">
                        <h3 className="svc-card-title">3. Payment &amp; Financials</h3>
                        <div className="ord-pay-top">
                            <div>
                                <span className="muted fine">Payment Method</span>
                                <div className="ord-pay-method-row">
                                    <strong>{text(order.payment_method)}</strong>
                                    {Boolean(order.transaction_id) && <code className="code-badge">{text(order.transaction_id)}</code>}
                                </div>
                            </div>
                            <div>
                                <span className="muted fine">Payment Status</span>
                                <div><Value v={order.payment_status} kind="status" /></div>
                            </div>
                        </div>
                        <div className="ord-fin-grid">
                            <div>
                                <span className="muted fine">Subtotal</span>
                                <strong>{money(order.items_subtotal)}</strong>
                            </div>
                            {Number(order.coupon_discount ?? 0) > 0 && (
                                <div>
                                    <span className="muted fine">Discount</span>
                                    <strong>-{money(order.coupon_discount)}</strong>
                                </div>
                            )}
                            <div>
                                <span className="muted fine">Delivery Fee</span>
                                <strong>{money(order.delivery_fee)}</strong>
                            </div>
                            <div>
                                <span className="muted fine">Total Amount</span>
                                <div className="ord-total-row">
                                    <strong className="amount-highlight">{money(order.total_amount)}</strong>
                                    <span className={`ord-pay-pill ${String(order.payment_status).toUpperCase() === 'PAID' ? 'paid' : 'pending'}`}>
                                        {String(order.payment_status).toUpperCase() === 'PAID' ? 'Invoice Paid' : 'Payment Pending'}
                                    </span>
                                </div>
                            </div>
                        </div>
                    </section>

                    {subOrders.length > 0 && (
                        <section className="panel ord-card">
                            <h3 className="svc-card-title">Seller Sub-Orders &amp; 3rd-Party Fulfillment ({subOrders.length})</h3>
                            <div className="ord-items-list">
                                {subOrders.map(sub => (
                                    <SubOrderCard key={String(sub.id)} sub={sub} riders={riders} />
                                ))}
                            </div>
                        </section>
                    )}
                </div>

                {/* Right Column: Cards 4 & 5 */}
                <div className="ord-detail-col">
                    {/* 4. Order Items */}
                    <section className="panel ord-card">
                        <h3 className="svc-card-title">
                            4. Order Items ({itemRows.length} {itemRows.length === 1 ? 'item' : 'items'}, {totalUnits} {totalUnits === 1 ? 'unit' : 'units'})
                        </h3>
                        <div className="ord-items-list">
                            {itemRows.map((it: Row) => {
                                const imgs = itemImages(it);
                                return (
                                    <div key={String(it.id)} className="ord-item-row">
                                        <div className="ord-item-head">
                                            <ThumbStrip
                                                images={imgs}
                                                alt={text(it.product_title)}
                                                onOpen={i => setLightbox({ images: imgs, index: i, title: text(it.product_title) })}
                                            />
                                            <div className="ord-item-info">
                                                <strong>{text(it.product_title)}</strong>
                                                <span className="muted fine">
                                                    {Boolean(it.unit) ? text(it.unit) : 'Unit'}
                                                    {Boolean(it.seller_name) ? ` · Seller: ${text(it.seller_name)}` : ''}
                                                </span>
                                            </div>
                                        </div>
                                        <div className="ord-item-nums">
                                            <div>
                                                <span className="muted fine">Unit Price</span>
                                                <strong>{money(it.unit_price)}</strong>
                                            </div>
                                            <div>
                                                <span className="muted fine">Quantity</span>
                                                <div className="ord-qty-wrap">
                                                    <strong>{text(it.quantity)} {Boolean(it.unit) ? text(it.unit) : ''}</strong>
                                                    <span className="ord-qty-pill">Qty: {text(it.quantity)}</span>
                                                </div>
                                            </div>
                                            <div className="ord-item-total">
                                                <span className="muted fine">Total Price</span>
                                                <strong>{money(it.total_price)}</strong>
                                            </div>
                                        </div>
                                    </div>
                                );
                            })}
                        </div>
                        <div className="ord-items-summary">
                            <div>
                                <span className="muted fine">Subtotal:</span>
                                <strong>{money(order.items_subtotal)}</strong>
                            </div>
                            <div>
                                <span className="muted fine">Delivery:</span>
                                <strong>{money(order.delivery_fee)}</strong>
                            </div>
                            {Number(order.coupon_discount ?? 0) > 0 && (
                                <div>
                                    <span className="muted fine">Discount:</span>
                                    <strong>-{money(order.coupon_discount)}</strong>
                                </div>
                            )}
                            <div>
                                <span className="muted fine">Grand Total:</span>
                                <strong className="amount-highlight">{money(order.total_amount)}</strong>
                            </div>
                        </div>
                    </section>

                    {/* 5. Order Activity & Timeline */}
                    <section className="panel ord-card">
                        <h3 className="svc-card-title">5. Order Activity &amp; Timeline</h3>
                        <ul className="ord-timeline">
                            {timelineEntries.map((ev, idx) => (
                                <li key={`${ev.title}-${idx}`} className={idx === 0 ? 'latest' : ''}>
                                    <span className="ord-tl-dot" />
                                    <div>
                                        <strong>{ev.title}</strong>
                                        <div className="muted fine">
                                            {ev.ts ? `${ev.ts} · ` : ''}{ev.detail}
                                        </div>
                                    </div>
                                </li>
                            ))}
                        </ul>
                    </section>
                </div>
            </div>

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
