import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
    Ban,
    CheckCircle2,
    Download,
    Eye,
    Pencil,
    RefreshCw,
    Search,
    Star,
    UserPlus,
    Users,
} from 'lucide-react';
import { obj, rows, text, type Row } from '../api';
import { href, useData } from '../lib/portal';
import { customerForm } from '../scope';
import { FormModal } from '../components/EntityForm';
import { ErrorState, Loading } from '../components/Feedback';
import { Pagination } from '../components/Pagination';
import { Action } from '../components/RowActions';

function initials(nameStr: string): string {
    const parts = nameStr.trim().split(/\s+/).filter(Boolean);
    if (parts.length === 0) return 'CU';
    if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
    return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

function formatJoined(val: unknown): string {
    if (!val) return '—';
    const d = new Date(String(val));
    if (Number.isNaN(d.getTime())) return text(val);
    const mon = d.toLocaleString('en-US', { month: 'short' });
    const day = String(d.getDate()).padStart(2, '0');
    const yr = d.getFullYear();
    const hh = String(d.getHours()).padStart(2, '0');
    const mm = String(d.getMinutes()).padStart(2, '0');
    return `${mon} ${day}, ${yr} • ${hh}:${mm}`;
}

export function CustomersPage() {
    const [searchParams, setSearchParams] = useSearchParams();
    const params = Object.fromEntries(searchParams.entries());
    const [searchText, setSearchText] = useState(params.q ?? '');
    const [editingId, setEditingId] = useState<string | null>(null);

    const q = useData('customers', params);
    const data = q.data ?? {};
    const summary = obj(data.customer_summary);
    const list = rows(data.customers);
    const cityList = Array.isArray(data.cities) ? data.cities.map(String) : [];

    const activeStatus = params.status ?? '';
    const activeCity = params.city ?? '';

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

    const kpiCards = [
        {
            key: '',
            label: 'All Customers',
            sub: 'All customers',
            count: Number(summary.all ?? 0),
            icon: <Users size={17} />,
            tone: 'wine',
        },
        {
            key: 'active',
            label: 'Active',
            sub: 'Active',
            count: Number(summary.active ?? 0),
            icon: <CheckCircle2 size={17} />,
            tone: 'green',
        },
        {
            key: 'blocked',
            label: 'Blocked / Suspended',
            sub: 'Blocked / suspended',
            count: Number(summary.blocked ?? 0),
            icon: <Ban size={17} />,
            tone: 'slate',
        },
        {
            key: 'vip',
            label: 'VIP Buyers',
            sub: 'High-value customers',
            count: Number(summary.vip ?? 0),
            icon: <Star size={17} />,
            tone: 'amber',
        },
        {
            key: 'new_month',
            label: 'New This Month',
            sub: 'Newly joined',
            count: Number(summary.new_month ?? 0),
            icon: <UserPlus size={17} />,
            tone: 'blue',
        },
    ];

    const exportHref = `/api/admin/portal/customers/?export=csv${searchParams.toString() ? `&${searchParams.toString()}` : ''}`;

    return (
        <div className="ord-page">
            <div className="ord-header">
                <div>
                    <h2>Customer Management</h2>
                    <p className="muted fine">
                        View, manage, and engage with registered customers across e-commerce and services.
                    </p>
                </div>
                <div className="toolbar-actions">
                    <a className="secondary" href={exportHref}>
                        <Download size={15} /> Export Customers
                    </a>
                    <button type="button" className="secondary" onClick={() => q.refetch()} disabled={q.isFetching}>
                        <RefreshCw size={15} /> Refresh
                    </button>
                </div>
            </div>

            {/* 5 Status KPI Cards */}
            <div className="ret-kpi-strip">
                {kpiCards.map(card => {
                    const isActive = activeStatus === card.key;
                    return (
                        <button
                            key={card.label}
                            type="button"
                            className={`ord-kpi-card cust-kpi-card ${isActive ? 'active' : ''}`}
                            onClick={() => setFilter('status', card.key)}
                        >
                            <div className="ord-kpi-top">
                                <span className={`ord-kpi-icon ${card.tone}`}>{card.icon}</span>
                                <span className={`ord-kpi-badge ${card.tone}`}>{card.count}</span>
                            </div>
                            <div className="cust-kpi-copy">
                                <strong className="ord-kpi-label">{card.label}</strong>
                                <span className="cust-kpi-sub">{card.sub}</span>
                            </div>
                        </button>
                    );
                })}
            </div>

            {/* Search, Quick Pills, Location Filter, Table */}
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
                                placeholder="Search by name, email, phone, city..."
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

                        <div className="ord-pill-group">
                            <button
                                type="button"
                                className={`ord-pill ${activeStatus === '' ? 'active' : ''}`}
                                onClick={() => setFilter('status', '')}
                            >
                                All
                            </button>
                            <button
                                type="button"
                                className={`ord-pill ${activeStatus === 'active' ? 'active' : ''}`}
                                onClick={() => setFilter('status', 'active')}
                            >
                                Active ({Number(summary.active ?? 0)})
                            </button>
                            <button
                                type="button"
                                className={`ord-pill ${activeStatus === 'blocked' ? 'active' : ''}`}
                                onClick={() => setFilter('status', 'blocked')}
                            >
                                Blocked ({Number(summary.blocked ?? 0)})
                            </button>
                            <button
                                type="button"
                                className={`ord-pill ${activeStatus === 'vip' ? 'active' : ''}`}
                                onClick={() => setFilter('status', 'vip')}
                            >
                                VIP ({Number(summary.vip ?? 0)})
                            </button>
                        </div>
                    </div>

                    <div className="cust-filter-right">
                        <select
                            aria-label="Filter by Location"
                            className="cust-loc-select"
                            value={activeCity}
                            onChange={e => setFilter('city', e.target.value)}
                        >
                            <option value="">All Locations</option>
                            {cityList.map(city => (
                                <option key={city} value={city}>
                                    {city}
                                </option>
                            ))}
                        </select>
                    </div>
                </div>

                {q.isPending && <Loading />}
                {q.isError && <ErrorState error={q.error} retry={() => void q.refetch()} />}

                {!q.isPending && !q.isError && (
                    <>
                        <div className="table-wrap">
                            <table className="cust-table">
                                <thead>
                                    <tr>
                                        <th>CUSTOMER</th>
                                        <th>EMAIL &amp; PHONE</th>
                                        <th>CITY &amp; STATE</th>
                                        <th>STATUS</th>
                                        <th>ORDERS / BOOKINGS</th>
                                        <th>JOINED</th>
                                        <th className="col-actions">ACTIONS</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {list.length === 0 ? (
                                        <tr>
                                            <td colSpan={7} className="empty">
                                                No customers match the selected filters.
                                            </td>
                                        </tr>
                                    ) : (
                                        list.map((row: Row) => {
                                            const idNum = Number(row.id ?? 0);
                                            const fullName = text(row.name) || text(row.username) || 'Customer';
                                            const imgUrl = text(row.profile_image);
                                            const city = text(row.city);
                                            const state = text(row.state);
                                            const location = [city, state].filter(Boolean).join(', ') || '—';
                                            const isActive = Boolean(row.is_active);
                                            const ordersCount = Number(row.orders_count ?? 0);
                                            const bookingsCount = Number(row.bookings_count ?? 0);

                                            return (
                                                <tr key={String(row.id)}>
                                                    <td>
                                                        <Link to={href(`customers/${row.id}`)} className="cust-person-cell">
                                                            {imgUrl ? (
                                                                <img src={imgUrl} alt={fullName} className="cust-avatar-img" />
                                                            ) : (
                                                                <span className="cust-avatar-init">{initials(fullName)}</span>
                                                            )}
                                                            <div className="cust-person-meta">
                                                                <strong>{fullName}</strong>
                                                                <span>ID: CUST-{String(idNum).padStart(3, '0')}</span>
                                                            </div>
                                                        </Link>
                                                    </td>
                                                    <td>
                                                        <div className="cust-contact-cell">
                                                            <span className="cust-email">{text(row.email) || '—'}</span>
                                                            <span className="cust-phone">{text(row.phone) || '—'}</span>
                                                        </div>
                                                    </td>
                                                    <td>
                                                        <span className="cust-location">{location}</span>
                                                    </td>
                                                    <td>
                                                        <span className={`cust-status-pill ${isActive ? 'active' : 'blocked'}`}>
                                                            <span className="cust-status-dot" />
                                                            {isActive ? 'Active' : 'Blocked'}
                                                        </span>
                                                    </td>
                                                    <td>
                                                        <span className="cust-activity-pill">
                                                            {ordersCount} {ordersCount === 1 ? 'Order' : 'Orders'} • {bookingsCount}{' '}
                                                            {bookingsCount === 1 ? 'Booking' : 'Bookings'}
                                                        </span>
                                                    </td>
                                                    <td>
                                                        <span className="cust-joined">{formatJoined(row.date_joined)}</span>
                                                    </td>
                                                    <td className="col-actions">
                                                        <div className="row-actions">
                                                            <Link className="btn-view" to={href(`customers/${row.id}`)}>
                                                                <Eye size={13} /> View
                                                            </Link>
                                                            <button
                                                                type="button"
                                                                className="btn-edit"
                                                                onClick={() => setEditingId(String(row.id))}
                                                            >
                                                                <Pencil size={13} /> Edit
                                                            </button>
                                                            <Action
                                                                path={`customers/${row.id}/toggle`}
                                                                label={isActive ? 'Disable' : 'Enable'}
                                                            />
                                                            <Action
                                                                path={`customers/${row.id}/delete`}
                                                                label="Delete"
                                                                confirmText={`Delete customer "${fullName}"? Customers with orders or bookings cannot be deleted.`}
                                                            />
                                                        </div>
                                                    </td>
                                                </tr>
                                            );
                                        })
                                    )}
                                </tbody>
                            </table>
                        </div>
                        <Pagination value={data.customers} params={params} update={updateParams} />
                    </>
                )}
            </section>

            {editingId && (
                <FormModal
                    spec={customerForm}
                    mode="edit"
                    id={editingId}
                    onClose={() => setEditingId(null)}
                />
            )}
        </div>
    );
}
