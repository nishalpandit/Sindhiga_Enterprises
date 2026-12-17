import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import {
    ArrowLeft,
    CalendarCheck,
    CheckCircle2,
    Clock,
    MapPin,
    Phone,
    Printer,
    RefreshCw,
    Star,
    User,
    UserCheck,
    Wrench,
    XCircle,
    Zap,
} from 'lucide-react';
import { errorText, money, obj, rows, text, write, type Row } from '../api';
import { href, showToast, useData } from '../lib/portal';
import { printBookingReceipt } from '../lib/invoice';
import { ErrorState, Loading } from '../components/Feedback';
import { Action } from '../components/RowActions';
import { SafeImage } from '../components/SafeImage';
import { Value } from '../components/Table';

function formatTs(raw: unknown) {
    if (!raw) return null;
    const s = String(raw).replace('T', ' ').slice(0, 16);
    return s || null;
}

const BOOKING_RANK: Record<string, number> = {
    pending: 1,
    assigned: 2,
    accepted: 3,
    heading: 4,
    in_progress: 4,
    completed: 5,
    rejected: 1,
    cancelled: 0,
};

export function ServiceBookingDetail() {
    const { id } = useParams();
    const q = useData(`services/bookings/${id}`);
    const data = q.data ?? {};
    const booking = obj(data.booking);

    if (q.isPending) return <Loading />;
    if (q.isError) return <ErrorState error={q.error} retry={() => q.refetch()} />;

    return (
        <ServiceBookingDetailBody
            key={String(booking.id ?? id)}
            booking={booking}
            providers={rows(data.available_providers)}
            timeSlots={rows(data.available_time_slots)}
        />
    );
}

function ServiceBookingDetailBody({
    booking,
    providers,
    timeSlots,
}: {
    booking: Row;
    providers: Row[];
    timeSlots: Row[];
}) {
    const qc = useQueryClient();
    const bid = String(booking.id ?? '');
    const [providerId, setProviderId] = useState(booking.vendor_id ? String(booking.vendor_id) : '');
    const [noteText, setNoteText] = useState(typeof booking.additional_notes === 'string' ? booking.additional_notes : '');
    const [cancelling, setCancelling] = useState(false);
    const [cancelReason, setCancelReason] = useState('');
    const [rescheduling, setRescheduling] = useState(false);
    const [newDate, setNewDate] = useState(String(booking.scheduled_date ?? '').slice(0, 10));
    const matchedSlot = timeSlots.find(s => String(s.label ?? '') === String(booking.time_slot ?? ''));
    const [newSlotId, setNewSlotId] = useState(matchedSlot ? String(matchedSlot.id) : '');
    const [customSlot, setCustomSlot] = useState(matchedSlot ? '' : String(booking.time_slot ?? ''));

    const assignMutation = useMutation({
        mutationFn: () => {
            const fd = new FormData();
            fd.set('provider_id', providerId);
            return write(`services/bookings/${bid}/assign/`, fd);
        },
        onSuccess: async res => {
            if (res?.message) showToast(res.message);
            await qc.invalidateQueries({ queryKey: ['admin'] });
        },
    });

    const noteMutation = useMutation({
        mutationFn: () => {
            const fd = new FormData();
            fd.set('additional_notes', noteText);
            return write(`services/bookings/${bid}/note/`, fd);
        },
        onSuccess: async res => {
            if (res?.message) showToast(res.message);
            await qc.invalidateQueries({ queryKey: ['admin'] });
        },
    });

    const cancelMutation = useMutation({
        mutationFn: () => {
            const fd = new FormData();
            if (cancelReason.trim()) fd.set('reason', cancelReason.trim());
            return write(`services/bookings/${bid}/cancel/`, fd);
        },
        onSuccess: async res => {
            if (res?.message) showToast(res.message);
            setCancelling(false);
            setCancelReason('');
            await qc.invalidateQueries({ queryKey: ['admin'] });
        },
    });

    const rescheduleMutation = useMutation({
        mutationFn: () => {
            const fd = new FormData();
            fd.set('scheduled_date', newDate);
            if (newSlotId) fd.set('time_slot_id', newSlotId);
            else if (customSlot.trim()) fd.set('time_slot', customSlot.trim());
            return write(`services/bookings/${bid}/reschedule/`, fd);
        },
        onSuccess: async res => {
            if (res?.message) showToast(res.message);
            setRescheduling(false);
            await qc.invalidateQueries({ queryKey: ['admin'] });
        },
    });

    const status = String(booking.status ?? 'pending').toLowerCase();
    const rank = BOOKING_RANK[status] ?? 1;
    const hasProvider = Boolean(booking.vendor_id) && text(booking.provider) !== '—';
    const canAssign = ['pending', 'rejected', 'assigned'].includes(status);
    const canUnassign = hasProvider && ['pending', 'assigned', 'accepted', 'rejected'].includes(status);
    const canReschedule = !['in_progress', 'completed', 'cancelled'].includes(status);
    const canCancel = !['completed', 'cancelled'].includes(status);
    const todayIso = new Date().toISOString().slice(0, 10);

    const custImg = typeof booking.customer_image === 'string' && booking.customer_image ? booking.customer_image : null;
    const provImg = typeof booking.provider_image === 'string' && booking.provider_image ? booking.provider_image : null;
    const svcImg = typeof booking.service_image === 'string' && booking.service_image ? booking.service_image : null;

    const steps = [
        { label: 'Booked', sub: formatTs(booking.created_at), done: rank >= 1 || status === 'cancelled', icon: <Clock size={14} /> },
        { label: 'Assigned', sub: hasProvider ? text(booking.provider) : null, done: rank >= 2 || hasProvider, icon: <UserCheck size={14} /> },
        { label: 'Accepted', sub: rank >= 3 ? 'Confirmed' : null, done: rank >= 3, icon: <CalendarCheck size={14} /> },
        { label: 'In Progress', sub: status === 'heading' ? 'On the way' : rank >= 4 ? 'Service started' : null, done: rank >= 4, icon: <Wrench size={14} /> },
        { label: 'Completed', sub: formatTs(booking.completed_at), done: rank >= 5 || Boolean(booking.completed_at), icon: <CheckCircle2 size={14} /> },
    ];

    const timelineEntries: Array<{ title: string; ts: string; detail: string }> = [];
    if (booking.completed_at || status === 'completed') {
        timelineEntries.push({
            title: 'Service Completed',
            ts: formatTs(booking.completed_at) ?? formatTs(booking.updated_at) ?? '',
            detail: hasProvider ? `Completed by ${text(booking.provider)}.` : 'Service marked as completed.',
        });
    }
    if (status === 'in_progress' || status === 'heading') {
        timelineEntries.push({
            title: status === 'heading' ? 'Technician On The Way' : 'Service In Progress',
            ts: formatTs(booking.updated_at) ?? '',
            detail: hasProvider ? `${text(booking.provider)} is handling this booking.` : 'Service in progress.',
        });
    }
    if (status === 'accepted') {
        timelineEntries.push({
            title: 'Booking Accepted',
            ts: formatTs(booking.updated_at) ?? '',
            detail: hasProvider ? `Accepted by ${text(booking.provider)}.` : 'Accepted by service provider.',
        });
    }
    if (status === 'rejected') {
        timelineEntries.push({
            title: 'Rejected by Provider (Needs Reassignment)',
            ts: formatTs(booking.updated_at) ?? '',
            detail: text(booking.rejection_reason) !== '—' ? text(booking.rejection_reason) : 'Provider declined booking.',
        });
    }
    if (status === 'cancelled') {
        timelineEntries.push({
            title: 'Booking Cancelled',
            ts: formatTs(booking.updated_at) ?? '',
            detail: 'This booking was cancelled.',
        });
    }
    if (hasProvider && rank >= 2) {
        timelineEntries.push({
            title: `Assigned to ${text(booking.provider)}`,
            ts: formatTs(booking.updated_at) ?? '',
            detail: `Scheduled for ${text(booking.scheduled_date)} (${text(booking.time_slot)}).`,
        });
    }
    timelineEntries.push({
        title: 'Booking Placed',
        ts: formatTs(booking.created_at) ?? '',
        detail: `${money(booking.total_amount)} · ${text(booking.payment_method)} (${text(booking.payment_status)}).`,
    });

    return (
        <div className="ord-detail-page">
            {/* Top Bar */}
            <div className="ord-detail-head">
                <div className="ord-detail-title-group">
                    <Link className="secondary" to={href('services/bookings')}>
                        <ArrowLeft size={15} /> Back to Bookings
                    </Link>
                    <span className="code-badge">{text(booking.booking_number)}</span>
                    <h2>{text(booking.service_title)}</h2>
                    <Value v={booking.status} kind="status" colKey="status" />
                </div>
                <div className="toolbar-actions">
                    {Boolean(booking.customer_phone) && (
                        <a className="secondary" href={`tel:${String(booking.customer_phone)}`}>
                            <Phone size={14} /> Call Customer
                        </a>
                    )}
                    <button type="button" className="secondary" onClick={() => printBookingReceipt(booking)}>
                        <Printer size={14} /> Print Receipt
                    </button>
                    {canReschedule && (
                        <button type="button" className="secondary" onClick={() => setRescheduling(v => !v)}>
                            <Clock size={14} /> {rescheduling ? 'Hide Reschedule' : 'Reschedule'}
                        </button>
                    )}
                    {canCancel && !cancelling && (
                        <button type="button" className="btn-action btn-action-warn" onClick={() => setCancelling(true)}>
                            <XCircle size={14} /> Cancel Booking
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
                        <strong>Cancel {text(booking.booking_number)}?</strong>
                        <input
                            type="text"
                            style={{ flex: '1 1 240px', maxWidth: 380 }}
                            placeholder="Cancellation reason (refunds paid booking to wallet)"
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
                            Keep Booking
                        </button>
                        {cancelMutation.isError && <span className="small-error">{errorText(cancelMutation.error)}</span>}
                    </form>
                </section>
            )}

            {/* 5-Step Progress Card */}
            <section className="panel ord-progress-card">
                <div className="ord-stepper">
                    {steps.map((s, idx) => (
                        <div key={s.label} className={`ord-step ${s.done ? 'done' : ''}`}>
                            <div className="ord-step-node">
                                <span className="ord-step-circle">{s.done ? <CheckCircle2 size={14} /> : s.icon}</span>
                                {idx < steps.length - 1 && <span className={`ord-step-line ${steps[idx + 1].done ? 'done' : ''}`} />}
                            </div>
                            <div className="ord-step-text">
                                <strong>{s.label}</strong>
                                {s.sub && <span className="muted fine">{s.sub}</span>}
                            </div>
                        </div>
                    ))}
                </div>
            </section>

            {/* 2-Column Grid */}
            <div className="ord-detail-grid">
                {/* Left Column: Cards 1, 2, 3 */}
                <div className="ord-detail-col">
                    {/* 1. Service & Schedule Details */}
                    <section className="panel ord-card">
                        <h3 className="svc-card-title">1. Service &amp; Schedule Details</h3>
                        <div className="order-item-cell">
                            <SafeImage
                                src={svcImg}
                                alt={text(booking.service_title)}
                                className="order-thumb"
                                fallback={<span className="order-thumb-empty"><Zap size={18} /></span>}
                            />
                            <div>
                                <strong className="ord-person-name">{text(booking.service_title)}</strong>
                                {Boolean(booking.category_name) && (
                                    <div className="muted fine">{text(booking.category_name)}</div>
                                )}
                            </div>
                        </div>
                        <div className="bk-info-grid">
                            <div>
                                <span className="muted fine">Package</span>
                                <strong>{text(booking.package_name)}</strong>
                            </div>
                            <div>
                                <span className="muted fine">Booked At</span>
                                <strong>{formatTs(booking.created_at) ?? '—'}</strong>
                            </div>
                            <div>
                                <span className="muted fine">Scheduled Date</span>
                                <strong>{text(booking.scheduled_date)}</strong>
                            </div>
                            <div>
                                <span className="muted fine">Time Slot</span>
                                <strong>{text(booking.time_slot)}</strong>
                            </div>
                            <div className="bk-span-full">
                                <span className="muted fine">Service Location</span>
                                <div className="ord-address-val">
                                    <MapPin size={14} />
                                    <span>{text(booking.service_address)}</span>
                                </div>
                            </div>
                        </div>

                        {canReschedule && rescheduling && (
                            <form
                                style={{ marginTop: 14, paddingTop: 14, borderTop: '1px solid var(--border)', display: 'grid', gap: 10 }}
                                onSubmit={e => {
                                    e.preventDefault();
                                    rescheduleMutation.mutate();
                                }}
                            >
                                <strong style={{ fontSize: 13 }}>Reschedule Date &amp; Time Slot</strong>
                                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'flex-end' }}>
                                    <label style={{ flex: '1 1 150px' }}>
                                        <span className="field-label">New Date</span>
                                        <input
                                            type="date"
                                            min={todayIso}
                                            required
                                            value={newDate}
                                            onChange={e => setNewDate(e.target.value)}
                                        />
                                    </label>
                                    {timeSlots.length > 0 ? (
                                        <label style={{ flex: '2 1 220px' }}>
                                            <span className="field-label">Time Slot</span>
                                            <select
                                                required
                                                value={newSlotId}
                                                onChange={e => setNewSlotId(e.target.value)}
                                            >
                                                <option value="">Select time slot</option>
                                                {timeSlots.map(s => (
                                                    <option key={String(s.id)} value={String(s.id)}>
                                                        {text(s.label)}
                                                    </option>
                                                ))}
                                            </select>
                                        </label>
                                    ) : (
                                        <label style={{ flex: '2 1 220px' }}>
                                            <span className="field-label">Time Slot</span>
                                            <input
                                                type="text"
                                                required
                                                placeholder="e.g. 10:00 AM - 12:00 PM"
                                                value={customSlot}
                                                onChange={e => setCustomSlot(e.target.value)}
                                            />
                                        </label>
                                    )}
                                    <button className="primary" disabled={rescheduleMutation.isPending}>
                                        {rescheduleMutation.isPending ? 'Saving…' : 'Save Schedule'}
                                    </button>
                                </div>
                                {rescheduleMutation.isError && <span className="small-error">{errorText(rescheduleMutation.error)}</span>}
                            </form>
                        )}
                    </section>

                    {/* 2. Customer Details */}
                    <section className="panel ord-card">
                        <h3 className="svc-card-title">2. Customer Details</h3>
                        <div className="ord-cust-top">
                            <div className="order-item-cell">
                                <SafeImage
                                    src={custImg}
                                    alt={text(booking.customer)}
                                    className="ord-avatar-lg"
                                    fallback={<span className="ord-avatar-lg-empty"><User size={20} /></span>}
                                />
                                <div>
                                    <strong className="ord-person-name">{text(booking.customer)}</strong>
                                    {Boolean(booking.customer_city) && (
                                        <div className="muted fine">{text(booking.customer_city)}</div>
                                    )}
                                </div>
                            </div>
                            <div className="ord-phone-box">
                                <span className="muted fine">Phone</span>
                                <div className="ord-phone-row">
                                    <strong>{text(booking.customer_phone)}</strong>
                                    {Boolean(booking.customer_phone) && (
                                        <a className="secondary ord-call-btn" href={`tel:${String(booking.customer_phone)}`}>
                                            <Phone size={12} /> Call
                                        </a>
                                    )}
                                </div>
                            </div>
                        </div>
                        <div>
                            <span className="muted fine">Customer Notes</span>
                            <div className="bk-note-read">
                                {text(booking.customer_notes) !== '—' ? text(booking.customer_notes) : '— No special notes provided'}
                            </div>
                        </div>
                    </section>

                    {/* 3. Payment & Financial Summary */}
                    <section className="panel ord-card">
                        <h3 className="svc-card-title">3. Payment &amp; Financial Summary</h3>
                        <div className="ord-fin-grid">
                            <div>
                                <span className="muted fine">Total Amount</span>
                                <strong className="amount-highlight" style={{ fontSize: '18px' }}>{money(booking.total_amount)}</strong>
                            </div>
                            <div>
                                <span className="muted fine">Payment Method</span>
                                <strong>{text(booking.payment_method)}</strong>
                            </div>
                            <div>
                                <span className="muted fine">Payment Status</span>
                                <div><Value v={booking.payment_status} kind="status" /></div>
                            </div>
                        </div>
                        {(Boolean(booking.transaction_reference) || Number(booking.additional_charges ?? 0) > 0) && (
                            <div className="bk-billing-foot muted fine">
                                {Boolean(booking.transaction_reference) && <span>Txn Ref: <code>{text(booking.transaction_reference)}</code></span>}
                                {Number(booking.additional_charges ?? 0) > 0 && <span>Additional Charges: {money(booking.additional_charges)}</span>}
                            </div>
                        )}
                    </section>
                </div>

                {/* Right Column: Card 4 & Card 5 (Activity Log) */}
                <div className="ord-detail-col">
                    {/* 4. Assigned Technician & Reassignment */}
                    <section className="panel ord-card">
                        <h3 className="svc-card-title">4. Assigned Technician &amp; Reassignment</h3>
                        <div className="ord-fulfill-row">
                            <div>
                                <span className="muted fine">Current Provider</span>
                                {hasProvider ? (
                                    <div className="order-item-cell ord-partner-box">
                                        <SafeImage
                                            src={provImg}
                                            alt={text(booking.provider)}
                                            className="provider-avatar"
                                            fallback={<span className="provider-avatar-empty"><User size={15} /></span>}
                                        />
                                        <div>
                                            <strong>{text(booking.provider)}</strong>
                                            {booking.provider_rating != null && (
                                                <div className="muted fine"><Star size={11} style={{ verticalAlign: 'middle' }} /> {Number(booking.provider_rating).toFixed(1)}</div>
                                            )}
                                        </div>
                                    </div>
                                ) : (
                                    <div className="ord-partner-box">
                                        <span className="ord-unassigned-pill">— Unassigned</span>
                                    </div>
                                )}
                            </div>
                            {hasProvider && Boolean(booking.provider_phone) && (
                                <div className="ord-phone-box">
                                    <span className="muted fine">Phone</span>
                                    <div className="ord-phone-row">
                                        <strong>{text(booking.provider_phone)}</strong>
                                        <a className="secondary ord-call-btn" href={`tel:${String(booking.provider_phone)}`}>
                                            <Phone size={12} /> Call Provider
                                        </a>
                                    </div>
                                </div>
                            )}
                        </div>

                        {canUnassign && (
                            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                                <Action path={`services/bookings/${bid}/unassign`} label="Unassign Provider" />
                                <span className="muted fine">Releases provider and returns booking to pending.</span>
                            </div>
                        )}

                        {canAssign && (
                            <form
                                className="bk-reassign-form"
                                onSubmit={e => {
                                    e.preventDefault();
                                    if (providerId) assignMutation.mutate();
                                }}
                            >
                                <label className="field-label">
                                    {hasProvider ? 'Need to reassign technician?' : 'Assign a technician'}
                                </label>
                                <div className="bk-reassign-row">
                                    <select
                                        value={providerId}
                                        required
                                        disabled={assignMutation.isPending}
                                        onChange={e => setProviderId(e.target.value)}
                                    >
                                        <option value="">Select active provider</option>
                                        {providers.map(p => (
                                            <option key={String(p.id)} value={String(p.id)}>
                                                {text(p.name ?? p.username)}
                                            </option>
                                        ))}
                                    </select>
                                    <button className="primary" disabled={assignMutation.isPending || !providerId}>
                                        <RefreshCw size={14} />
                                        {assignMutation.isPending ? 'Saving…' : hasProvider ? 'Reassign Provider' : 'Assign Provider'}
                                    </button>
                                </div>
                                {assignMutation.isError && <span className="small-error">{errorText(assignMutation.error)}</span>}
                            </form>
                        )}

                        <div>
                            <span className="muted fine">Rejection Reason</span>
                            <div className="bk-note-read">
                                {text(booking.rejection_reason) !== '—' ? text(booking.rejection_reason) : '— None'}
                            </div>
                        </div>

                        <div className="ret-notes-block">
                            <span className="ret-section-label">Admin Notes</span>
                            <textarea
                                rows={2}
                                placeholder="Add internal notes about this service booking..."
                                value={noteText}
                                onChange={e => setNoteText(e.target.value)}
                            />
                            <div>
                                <button
                                    type="button"
                                    className="secondary ret-save-note-btn"
                                    disabled={noteMutation.isPending}
                                    onClick={() => noteMutation.mutate()}
                                >
                                    {noteMutation.isPending ? 'Saving…' : '+ Save Note'}
                                </button>
                                {noteMutation.isError && <span className="small-error" style={{ marginLeft: '8px' }}>{errorText(noteMutation.error)}</span>}
                            </div>
                        </div>
                    </section>

                    {/* 5. Activity Log & Timeline */}
                    <section className="panel ord-card">
                        <h3 className="svc-card-title">5. Activity Log &amp; Timeline</h3>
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
        </div>
    );
}
