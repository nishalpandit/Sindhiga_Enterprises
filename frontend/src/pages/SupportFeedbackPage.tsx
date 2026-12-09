import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
    CheckCircle2,
    Clock,
    Eye,
    LifeBuoy,
    MessageSquareText,
    RefreshCw,
    Search,
    Send,
    Star,
    X,
} from 'lucide-react';
import { errorText, obj, read, rows, text, write, type Row } from '../api';
import { href, showToast, useData } from '../lib/portal';
import { ErrorState, Loading } from '../components/Feedback';
import { Pagination } from '../components/Pagination';
import { Value } from '../components/Table';

function formatDate(raw: unknown) {
    if (!raw) return '—';
    const s = String(raw).replace('T', ' ').slice(0, 16);
    const [d, t] = s.split(' ');
    return t ? `${d} · ${t}` : d;
}

function renderStars(val: unknown) {
    const n = Number(val);
    if (!Number.isFinite(n) || n <= 0) return null;
    return (
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 3, color: '#d97706', fontWeight: 600, fontSize: 12 }}>
            <Star size={13} fill="#f59e0b" color="#f59e0b" />
            {n}/5
        </span>
    );
}

export function SupportFeedbackPage() {
    const qc = useQueryClient();
    const [searchParams, setSearchParams] = useSearchParams();
    const params = Object.fromEntries(searchParams.entries());
    const [searchText, setSearchText] = useState(params.q ?? '');
    const [selectedTicketNo, setSelectedTicketNo] = useState<string | null>(null);
    const [replyStatus, setReplyStatus] = useState('resolved');
    const [replyText, setReplyText] = useState('');

    const q = useData('support/tickets', params);
    const data = q.data ?? {};
    const summary = obj(data.summary);
    const list = rows(data.tickets);
    const activeStatus = params.status ?? '';
    const activeType = params.ticket_type ?? '';

    const detailQuery = useQuery({
        queryKey: ['admin', 'support-ticket-detail', selectedTicketNo],
        queryFn: () => read(`support/tickets/${encodeURIComponent(selectedTicketNo!)}/`),
        enabled: Boolean(selectedTicketNo),
    });

    const ticketDetail = obj(detailQuery.data?.ticket);
    const thread = rows(ticketDetail.thread);

    const respondMutation = useMutation({
        mutationFn: ({ ticketNo, status, message }: { ticketNo: string; status: string; message: string }) => {
            const fd = new FormData();
            fd.append('status', status);
            fd.append('admin_response', message);
            return write(`support/tickets/${encodeURIComponent(ticketNo)}/respond/`, fd);
        },
        onSuccess: async (res) => {
            if (res?.message) showToast(res.message);
            setReplyText('');
            await qc.invalidateQueries({ queryKey: ['admin'] });
            await detailQuery.refetch();
        },
    });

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

    const openModal = (row: Row) => {
        const tNo = String(row.ticket_number ?? '');
        setSelectedTicketNo(tNo);
        const cur = String(row.status ?? 'open');
        setReplyStatus(cur === 'open' ? 'in_progress' : cur);
        setReplyText('');
    };

    const kpiCards = [
        { key: '', label: 'All Tickets', count: Number(summary.all ?? 0), icon: <LifeBuoy size={17} />, tone: 'wine' },
        { key: 'open', label: 'Open', count: Number(summary.open ?? 0), icon: <Clock size={17} />, tone: 'amber' },
        { key: 'in_progress', label: 'In Progress', count: Number(summary.in_progress ?? 0), icon: <MessageSquareText size={17} />, tone: 'blue' },
        { key: 'resolved', label: 'Resolved', count: Number(summary.resolved ?? 0), icon: <CheckCircle2 size={17} />, tone: 'green' },
    ];

    return (
        <div className="ord-page">
            <div className="ord-header">
                <div>
                    <div className="ret-title-row">
                        <h2>Support, Feedback &amp; Complaints</h2>
                        <span className="count-pill">{Number(summary.all ?? list.length)} Tickets</span>
                    </div>
                    <p className="muted fine">
                        Review customer support tickets, service/order complaints, and app feedback; responses automatically notify the customer.
                    </p>
                </div>
                <div className="toolbar-actions">
                    <button type="button" className="secondary" onClick={() => q.refetch()} disabled={q.isFetching}>
                        <RefreshCw size={15} /> Refresh
                    </button>
                </div>
            </div>

            <div className="cust-kpi-strip" style={{ gridTemplateColumns: 'repeat(4, minmax(0, 1fr))' }}>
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
                                placeholder="Search ticket #, subject, customer..."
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
                                ['', `All (${Number(summary.all ?? 0)})`],
                                ['support', `Support (${Number(summary.support ?? 0)})`],
                                ['complaint', `Complaints (${Number(summary.complaint ?? 0)})`],
                                ['feedback', `Feedback (${Number(summary.feedback ?? 0)})`],
                            ].map(([val, lbl]) => (
                                <button
                                    key={lbl}
                                    type="button"
                                    className={`chip-btn ${activeType === val ? 'active' : ''}`}
                                    onClick={() => setFilter('ticket_type', val)}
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
                                        <th>Ticket</th>
                                        <th>Type</th>
                                        <th>Customer</th>
                                        <th>Subject &amp; Reference</th>
                                        <th>Status</th>
                                        <th>Updated</th>
                                        <th className="col-actions">Actions</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {list.length === 0 ? (
                                        <tr>
                                            <td colSpan={7} className="empty">
                                                No support tickets, feedback, or complaints match your filters.
                                            </td>
                                        </tr>
                                    ) : (
                                        list.map(row => (
                                            <tr key={String(row.ticket_number)}>
                                                <td>
                                                    <strong>{text(row.ticket_number)}</strong>
                                                </td>
                                                <td>
                                                    <span className="cust-title-chip">{text(row.ticket_type_display || row.ticket_type)}</span>
                                                </td>
                                                <td>
                                                    <div>
                                                        <strong>{text(row.customer_name)}</strong>
                                                    </div>
                                                    <small className="muted">{text(row.customer_phone || row.customer_email)}</small>
                                                </td>
                                                <td>
                                                    <div>
                                                        <strong>{text(row.subject)}</strong> {renderStars(row.rating)}
                                                    </div>
                                                    <small className="muted">
                                                        {text(row.category_display)}
                                                        {row.order_number ? ` · Order ${text(row.order_number)}` : ''}
                                                        {row.booking_number ? ` · Booking ${text(row.booking_number)}` : ''}
                                                    </small>
                                                </td>
                                                <td>
                                                    <Value v={row.status} kind="status" />
                                                </td>
                                                <td>{formatDate(row.updated_at || row.created_at)}</td>
                                                <td className="col-actions">
                                                    <button type="button" className="btn-view" onClick={() => openModal(row)}>
                                                        <Eye size={13} /> View &amp; Reply
                                                    </button>
                                                </td>
                                            </tr>
                                        ))
                                    )}
                                </tbody>
                            </table>
                        </div>
                        <Pagination value={data.tickets} params={params} update={updateParams} />
                    </>
                )}
            </section>

            {selectedTicketNo && (
                <div className="modal-backdrop" onClick={() => setSelectedTicketNo(null)}>
                    <div className="modal-card modal-card-wide" onClick={e => e.stopPropagation()}>
                        <div className="panel-toolbar" style={{ padding: '16px 20px', borderBottom: '1px solid var(--border)' }}>
                            <div>
                                <strong>{selectedTicketNo}</strong>
                                {ticketDetail.subject ? (
                                    <span className="muted" style={{ marginLeft: 10 }}>
                                        {text(ticketDetail.subject)}
                                    </span>
                                ) : null}
                            </div>
                            <button type="button" className="secondary" onClick={() => setSelectedTicketNo(null)}>
                                <X size={15} /> Close
                            </button>
                        </div>

                        <div className="modal-scroll-body" style={{ padding: 20 }}>
                            {detailQuery.isPending && <Loading />}
                            {detailQuery.isError && <ErrorState error={detailQuery.error} retry={() => void detailQuery.refetch()} />}
                            {!detailQuery.isPending && !detailQuery.isError && (
                                <>
                                    <div className="details">
                                        <div>
                                            <span>Customer</span>
                                            <strong>
                                                {ticketDetail.customer_id ? (
                                                    <Link to={href(`customers/${ticketDetail.customer_id}`)}>
                                                        {text(ticketDetail.customer_name)}
                                                    </Link>
                                                ) : (
                                                    text(ticketDetail.customer_name)
                                                )}
                                            </strong>
                                        </div>
                                        <div>
                                            <span>Type / Category</span>
                                            <strong>
                                                {text(ticketDetail.ticket_type_display)} · {text(ticketDetail.category_display)}
                                            </strong>
                                        </div>
                                        <div>
                                            <span>Status</span>
                                            <strong>
                                                <Value v={ticketDetail.status} kind="status" />
                                            </strong>
                                        </div>
                                        <div>
                                            <span>Linked Order / Booking</span>
                                            <strong>
                                                {ticketDetail.order_id ? (
                                                    <Link to={href(`ecom/orders/${ticketDetail.order_id}`)}>
                                                        {text(ticketDetail.order_number)}
                                                    </Link>
                                                ) : ticketDetail.booking_id ? (
                                                    <Link to={href(`services/bookings/${ticketDetail.booking_id}`)}>
                                                        {text(ticketDetail.booking_number)}
                                                    </Link>
                                                ) : (
                                                    '—'
                                                )}
                                            </strong>
                                        </div>
                                    </div>

                                    <div style={{ padding: 12, borderRadius: 8, background: '#f8fafc', border: '1px solid var(--border)' }}>
                                        <small className="muted">Customer Message</small>
                                        <p style={{ margin: '6px 0 0', whiteSpace: 'pre-wrap' }}>{text(ticketDetail.message)}</p>
                                        {ticketDetail.attachment ? (
                                            <div style={{ marginTop: 8 }}>
                                                <a href={String(ticketDetail.attachment)} target="_blank" rel="noreferrer">
                                                    View Attachment
                                                </a>
                                            </div>
                                        ) : null}
                                    </div>

                                    <div>
                                        <strong style={{ fontSize: 13 }}>Conversation Thread ({thread.length})</strong>
                                        <div style={{ display: 'flex', flexDirection: 'column', gap: 8, marginTop: 8 }}>
                                            {thread.length === 0 ? (
                                                <span className="muted fine">No replies yet.</span>
                                            ) : (
                                                thread.map(m => (
                                                    <div
                                                        key={String(m.id)}
                                                        style={{
                                                            padding: '10px 12px',
                                                            borderRadius: 8,
                                                            border: '1px solid var(--border)',
                                                            background: String(m.sender_role) === 'ADMIN' ? '#fdf6f7' : '#fff',
                                                        }}
                                                    >
                                                        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12, marginBottom: 4 }}>
                                                            <strong>
                                                                {text(m.sender_name)} ({text(m.sender_role)})
                                                            </strong>
                                                            <span className="muted">{formatDate(m.created_at)}</span>
                                                        </div>
                                                        <div style={{ whiteSpace: 'pre-wrap' }}>{text(m.message)}</div>
                                                    </div>
                                                ))
                                            )}
                                        </div>
                                    </div>

                                    <form
                                        onSubmit={e => {
                                            e.preventDefault();
                                            respondMutation.mutate({
                                                ticketNo: selectedTicketNo,
                                                status: replyStatus,
                                                message: replyText.trim(),
                                            });
                                        }}
                                        style={{ display: 'flex', flexDirection: 'column', gap: 10, paddingTop: 8, borderTop: '1px solid var(--border)' }}
                                    >
                                        <div style={{ display: 'grid', gridTemplateColumns: '200px 1fr', gap: 12 }}>
                                            <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 12.5 }}>
                                                <span>Update Status</span>
                                                <select value={replyStatus} onChange={e => setReplyStatus(e.target.value)}>
                                                    <option value="open">Open</option>
                                                    <option value="in_progress">In Progress</option>
                                                    <option value="resolved">Resolved</option>
                                                    <option value="closed">Closed</option>
                                                </select>
                                            </label>
                                            <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 12.5 }}>
                                                <span>Admin Response (notifies customer)</span>
                                                <textarea
                                                    rows={3}
                                                    placeholder="Write response to customer..."
                                                    value={replyText}
                                                    onChange={e => setReplyText(e.target.value)}
                                                />
                                            </label>
                                        </div>
                                        {respondMutation.isError && (
                                            <span className="small-error">{errorText(respondMutation.error)}</span>
                                        )}
                                        <div className="modal-footer" style={{ padding: '12px 0 0', background: 'transparent', borderTop: 0 }}>
                                            <button type="submit" className="btn-action" disabled={respondMutation.isPending}>
                                                <Send size={14} /> {respondMutation.isPending ? 'Sending...' : 'Save & Notify Customer'}
                                            </button>
                                        </div>
                                    </form>
                                </>
                            )}
                        </div>
                    </div>
                </div>
            )}
        </div>
    );
}
