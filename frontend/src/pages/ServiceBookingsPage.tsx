import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
    CalendarCheck,
    CheckCircle2,
    Download,
    Eye,
    FileText,
    RefreshCw,
    Search,
    User,
    UserCheck,
    Wrench,
    Zap,
} from 'lucide-react';
import { money, obj, portalUrl, rows, text, type Row } from '../api';
import { href, useData } from '../lib/portal';
import { ErrorState, Loading } from '../components/Feedback';
import { Pagination } from '../components/Pagination';
import { Action, DispatchAction } from '../components/RowActions';
import { SafeImage } from '../components/SafeImage';
import { Value } from '../components/Table';

function formatDt(raw: unknown) {
    const s = String(raw ?? '').replace('T', ' ').slice(0, 16);
    if (!s) return '—';
    const [d, t] = s.split(' ');
    return t ? `${d} · ${t}` : d;
}

export function ServiceBookingsPage() {
    const [searchParams, setSearchParams] = useSearchParams();
    const params = Object.fromEntries(searchParams.entries());
    const [searchText, setSearchText] = useState(params.q ?? '');
    const [reassignId, setReassignId] = useState<string | null>(null);

    const q = useData('services/bookings', params);
    const data = q.data ?? {};
    const summary = obj(data.booking_summary);
    const list = rows(data.bookings);
    const providers = rows(data.available_providers);

    const activeStatus = params.status ?? '';
    const activeDate = params.date_range ?? '';
    const unassignedOnly = params.unassigned === '1';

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
        { key: '', label: 'All Bookings', count: Number(summary.all ?? 0), icon: <FileText size={17} />, tone: 'wine' },
        { key: 'accepted', label: 'Accepted', count: Number(summary.accepted ?? 0), icon: <CalendarCheck size={17} />, tone: 'green' },
        { key: 'in_progress', label: 'In Progress', count: Number(summary.in_progress ?? 0), icon: <Wrench size={17} />, tone: 'orange' },
        { key: 'assigned', label: 'Assigned', count: Number(summary.assigned ?? 0), icon: <UserCheck size={17} />, tone: 'amber' },
        { key: 'completed', label: 'Completed', count: Number(summary.completed ?? 0), icon: <CheckCircle2 size={17} />, tone: 'green' },
    ];

    const exportHref = portalUrl(`services/bookings/?export=csv${searchParams.toString() ? `&${searchParams.toString()}` : ''}`);

    return (
        <div className="ord-page">
            <div className="ord-header">
                <div>
                    <div className="ret-title-row">
                        <h2>Service Bookings</h2>
                        <span className="count-pill">{Number(summary.all ?? list.length)} Bookings</span>
                    </div>
                    <p className="muted fine">Manage, assign, and track on-demand technician bookings and customer services.</p>
                </div>
                <div className="toolbar-actions">
                    <a className="secondary" href={exportHref}>
                        <Download size={15} /> Export Bookings
                    </a>
                    <button type="button" className="secondary" onClick={() => q.refetch()} disabled={q.isFetching}>
                        <RefreshCw size={15} /> Refresh
                    </button>
                </div>
            </div>

            {/* 5 KPI Cards */}
            <div className="ret-kpi-strip">
                {statusCards.map(card => {
                    const isActive = activeStatus === card.key && !unassignedOnly;
                    return (
                        <button
                            key={card.label}
                            type="button"
                            className={`ord-kpi-card ${isActive ? 'active' : ''}`}
                            onClick={() => {
                                const next = { ...params };
                                if (card.key) next.status = card.key;
                                else delete next.status;
                                delete next.unassigned;
                                delete next.page;
                                updateParams(next);
                            }}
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

            {/* Filter Bar + Table */}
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
                            placeholder="Search by Booking ID, customer, service, technician..."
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
                            { value: '', label: 'All Dates' },
                            { value: 'today', label: 'Today' },
                            { value: 'yesterday', label: 'Yesterday' },
                            { value: 'last_7', label: 'This Week' },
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
                        <button
                            type="button"
                            className={`chip-btn ${!unassignedOnly ? 'active' : ''}`}
                            onClick={() => setFilter('unassigned', '')}
                        >
                            All Technicians
                        </button>
                        <button
                            type="button"
                            className={`chip-btn ${unassignedOnly ? 'active' : ''}`}
                            onClick={() => setFilter('unassigned', '1')}
                        >
                            Unassigned ({Number(summary.unassigned ?? 0)})
                        </button>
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
                                        <th>Booking ID &amp; Date</th>
                                        <th>Service</th>
                                        <th>Customer</th>
                                        <th>Assigned Technician</th>
                                        <th>Scheduled Slot</th>
                                        <th>Amount</th>
                                        <th>Status</th>
                                        <th>Actions</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {list.length === 0 ? (
                                        <tr>
                                            <td colSpan={8} className="empty">No service bookings found.</td>
                                        </tr>
                                    ) : list.map((r: Row) => {
                                        const bid = String(r.id);
                                        const st = String(r.status ?? '').toLowerCase();
                                        const canAssign = ['pending', 'rejected', 'assigned'].includes(st);
                                        const hasProvider = Boolean(r.vendor_id) && text(r.provider) !== '—';
                                        const canUnassign = hasProvider && ['pending', 'assigned', 'accepted', 'rejected'].includes(st);
                                        const svcImg = typeof r.service_image === 'string' && r.service_image ? r.service_image : null;
                                        const custImg = typeof r.customer_image === 'string' && r.customer_image ? r.customer_image : null;
                                        const provImg = typeof r.provider_image === 'string' && r.provider_image ? r.provider_image : null;

                                        return (
                                            <tr key={bid}>
                                                <td>
                                                    <Link className="ord-id-link" to={href(`services/bookings/${bid}`)}>
                                                        {text(r.booking_number)}
                                                    </Link>
                                                    <div className="muted fine">{formatDt(r.created_at)}</div>
                                                </td>
                                                <td>
                                                    <div className="order-item-cell">
                                                        <SafeImage
                                                            src={svcImg}
                                                            alt={text(r.service_title)}
                                                            className="order-thumb"
                                                            fallback={<span className="order-thumb-empty"><Zap size={16} /></span>}
                                                        />
                                                        <div>
                                                            <strong className="cell-primary">{text(r.service_title)}</strong>
                                                            {(Boolean(r.category_name) || text(r.package_name) !== '—') && (
                                                                <div className="muted fine">
                                                                    {text(r.category_name) !== '—' ? text(r.category_name) : text(r.package_name)}
                                                                </div>
                                                            )}
                                                        </div>
                                                    </div>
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
                                                            <div className="muted fine">
                                                                {[text(r.customer_city), text(r.customer_phone)].filter(v => v !== '—').join(' · ')}
                                                            </div>
                                                        </div>
                                                    </div>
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
                                                    <strong>{text(r.scheduled_date)}</strong>
                                                    <div className="muted fine">{text(r.time_slot)}</div>
                                                </td>
                                                <td>
                                                    <div className="ord-amt-cell">
                                                        <strong className="amount">{money(r.total_amount)}</strong>
                                                        <span className={`ord-pay-pill ${String(r.payment_status).toUpperCase() === 'PAID' ? 'paid' : 'pending'}`}>
                                                            {text(r.payment_status)} · {text(r.payment_method)}
                                                        </span>
                                                    </div>
                                                </td>
                                                <td>
                                                    <Value v={r.status} kind="status" colKey="status" />
                                                </td>
                                                <td className="actions">
                                                    <Link className="btn-view" to={href(`services/bookings/${bid}`)}>
                                                        <Eye size={13} /> View
                                                    </Link>
                                                    {canAssign && (
                                                        reassignId === bid ? (
                                                            <DispatchAction
                                                                path={`services/bookings/${bid}/assign/`}
                                                                field="provider_id"
                                                                candidates={providers}
                                                                idKey="id"
                                                                defaultValue={r.vendor_id ? String(r.vendor_id) : ''}
                                                                label={hasProvider ? 'Reassign' : 'Assign'}
                                                            />
                                                        ) : (
                                                            <button
                                                                type="button"
                                                                className="btn-assign ord-quick-btn"
                                                                onClick={() => setReassignId(bid)}
                                                            >
                                                                <RefreshCw size={12} /> {hasProvider ? 'Reassign' : 'Assign'}
                                                            </button>
                                                        )
                                                    )}
                                                    {canUnassign && <Action path={`services/bookings/${bid}/unassign`} label="Unassign" />}
                                                </td>
                                            </tr>
                                        );
                                    })}
                                </tbody>
                            </table>
                        </div>
                        <Pagination value={data.bookings} params={params} update={updateParams} />
                        <p className="panel-notice muted fine">
                            Pending, rejected, or unaccepted assigned bookings can be assigned or reassigned to active service providers.
                        </p>
                    </>
                )}
            </section>
        </div>
    );
}
