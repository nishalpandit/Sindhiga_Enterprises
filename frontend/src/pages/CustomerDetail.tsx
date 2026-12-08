import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, Eye, Pencil } from 'lucide-react';
import { money, obj, rows, text } from '../api';
import { customerForm } from '../scope';
import { href, useData } from '../lib/portal';
import { FormModal } from '../components/EntityForm';
import { ErrorState, Loading } from '../components/Feedback';
import { Action } from '../components/RowActions';
import { Value } from '../components/Table';

function initials(nameStr: string): string {
    const parts = nameStr.trim().split(/\s+/).filter(Boolean);
    if (parts.length === 0) return 'CU';
    if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
    return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

function rawStr(val: unknown): string {
    return typeof val === 'string' ? val.trim() : '';
}

function formatJoined(val: unknown): string {
    if (!val) return '—';
    const d = new Date(String(val));
    if (Number.isNaN(d.getTime())) return text(val);
    return d.toLocaleString('en-US', {
        month: 'short',
        day: 'numeric',
        year: 'numeric',
        hour: 'numeric',
        minute: '2-digit',
    });
}

export function CustomerDetail() {
    const { id } = useParams();
    const nav = useNavigate();
    const [editing, setEditing] = useState(false);
    const [imgFailed, setImgFailed] = useState(false);
    const q = useData(`customers/${id}`);
    const data = q.data ?? {};
    const customer = obj(data.customer);
    const addrRows = rows(data.addresses);
    const ordRows = rows(data.orders);
    const bkgRows = rows(data.bookings);

    if (q.isPending) return <Loading />;
    if (q.isError) return <ErrorState error={q.error} retry={() => void q.refetch()} />;

    const fullName = rawStr(customer.name) || rawStr(customer.username) || 'Customer';
    const imgUrl = rawStr(customer.profile_image);
    const isActive = Boolean(customer.is_active);
    const custCode = `#CUST-${String(Number(customer.id ?? id ?? 0)).padStart(3, '0')}`;

    return (
        <div className="cust-detail-page">
            {/* Header Bar */}
            <header className="cust-detail-header">
                <div className="cust-detail-head-left">
                    <Link className="secondary" to={href('customers')}>
                        <ArrowLeft size={15} /> Back to Customers
                    </Link>
                    {imgUrl && !imgFailed ? (
                        <img
                            src={imgUrl}
                            alt={fullName}
                            className="cust-detail-avatar"
                            onError={() => setImgFailed(true)}
                        />
                    ) : (
                        <span className="cust-detail-avatar-init">{initials(fullName)}</span>
                    )}
                    <div>
                        <h2 className="cust-detail-name">{fullName}</h2>
                        <div className="cust-detail-sub">
                            <span className="cust-detail-code">{custCode}</span>
                            <span className={`cust-status-pill ${isActive ? 'active' : 'blocked'}`}>
                                <span className="cust-status-dot" />
                                {isActive ? 'Active' : 'Blocked'}
                            </span>
                        </div>
                    </div>
                </div>

                <div className="toolbar-actions">
                    <button type="button" className="btn-edit" onClick={() => setEditing(true)}>
                        <Pencil size={13} /> Edit customer
                    </button>
                    <Action
                        path={`customers/${id}/toggle`}
                        label={isActive ? 'Block customer' : 'Unblock customer'}
                    />
                    <Action
                        path={`customers/${id}/delete`}
                        label="Delete"
                        confirmText={`Delete customer "${fullName}"? Customers with orders or bookings cannot be deleted.`}
                        onDone={() => nav(href('customers'))}
                    />
                </div>
            </header>

            {editing && id && (
                <FormModal spec={customerForm} mode="edit" id={id} onClose={() => setEditing(false)} />
            )}

            {/* 2-Column Content */}
            <div className="cust-detail-grid">
                {/* Left Column */}
                <div className="cust-detail-col">
                    <section className="panel cust-section-card">
                        <div className="cust-section-head">
                            <h3>Customer Information</h3>
                        </div>
                        <div className="cust-info-grid">
                            <div className="cust-info-item">
                                <span>Email</span>
                                <strong>{text(customer.email) || '—'}</strong>
                            </div>
                            <div className="cust-info-item">
                                <span>Phone</span>
                                <strong>{text(customer.phone) || '—'}</strong>
                            </div>
                            <div className="cust-info-item">
                                <span>City</span>
                                <strong>{text(customer.city) || '—'}</strong>
                            </div>
                            <div className="cust-info-item">
                                <span>State</span>
                                <strong>{text(customer.state) || '—'}</strong>
                            </div>
                            <div className="cust-info-item">
                                <span>Username</span>
                                <strong>{text(customer.username) || '—'}</strong>
                            </div>
                            <div className="cust-info-item">
                                <span>Account status</span>
                                <div>
                                    <span className={`cust-status-pill ${isActive ? 'active' : 'blocked'}`}>
                                        <span className="cust-status-dot" />
                                        {isActive ? 'Active' : 'Blocked'}
                                    </span>
                                </div>
                            </div>
                            <div className="cust-info-item cust-info-full">
                                <span>Joined on</span>
                                <strong>{formatJoined(customer.date_joined)}</strong>
                            </div>
                        </div>
                    </section>

                    <section className="panel cust-section-card">
                        <div className="cust-section-head">
                            <h3>
                                Addresses <span className="cust-head-count">({addrRows.length})</span>
                            </h3>
                        </div>
                        <div className="table-wrap">
                            <table className="cust-sub-table">
                                <thead>
                                    <tr>
                                        <th>Title</th>
                                        <th>Address</th>
                                        <th>Type</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {addrRows.length === 0 ? (
                                        <tr>
                                            <td colSpan={3} className="empty">
                                                No saved addresses yet.
                                            </td>
                                        </tr>
                                    ) : (
                                        addrRows.map((a, idx) => {
                                            const fullAddr = [
                                                rawStr(a.address_line_1),
                                                rawStr(a.address_line_2),
                                                rawStr(a.city),
                                                rawStr(a.state),
                                                rawStr(a.pincode),
                                            ]
                                                .filter(Boolean)
                                                .join(', ');
                                            return (
                                                <tr key={String(a.id ?? idx)}>
                                                    <td>
                                                        <span className="cust-title-chip">{text(a.title) || 'Address'}</span>
                                                    </td>
                                                    <td>{fullAddr || '—'}</td>
                                                    <td>
                                                        {a.is_default ? 'Default shipping & billing' : 'Saved address'}
                                                    </td>
                                                </tr>
                                            );
                                        })
                                    )}
                                </tbody>
                            </table>
                        </div>
                    </section>
                </div>

                {/* Right Column */}
                <div className="cust-detail-col">
                    <section className="panel cust-section-card">
                        <div className="cust-section-head">
                            <h3>
                                Recent Orders <span className="cust-head-count">({ordRows.length})</span>
                            </h3>
                        </div>
                        <div className="table-wrap">
                            <table className="cust-sub-table">
                                <thead>
                                    <tr>
                                        <th>Order ID</th>
                                        <th>Amount</th>
                                        <th>Status</th>
                                        <th className="col-actions">Actions</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {ordRows.length === 0 ? (
                                        <tr>
                                            <td colSpan={4} className="empty">
                                                No orders placed yet.
                                            </td>
                                        </tr>
                                    ) : (
                                        ordRows.map(o => (
                                            <tr key={String(o.id)}>
                                                <td>
                                                    <span className="cust-id-chip wine">{text(o.order_number)}</span>
                                                </td>
                                                <td>
                                                    <strong>{money(o.total_amount)}</strong>
                                                </td>
                                                <td>
                                                    <Value v={o.order_status} kind="status" />
                                                </td>
                                                <td className="col-actions">
                                                    <Link className="btn-view" to={href(`ecom/orders/${o.id}`)}>
                                                        <Eye size={13} /> View
                                                    </Link>
                                                </td>
                                            </tr>
                                        ))
                                    )}
                                </tbody>
                            </table>
                        </div>
                    </section>

                    <section className="panel cust-section-card">
                        <div className="cust-section-head">
                            <h3>
                                Recent Bookings <span className="cust-head-count">({bkgRows.length})</span>
                            </h3>
                        </div>
                        <div className="table-wrap">
                            <table className="cust-sub-table">
                                <thead>
                                    <tr>
                                        <th>Booking ID</th>
                                        <th>Service</th>
                                        <th>Amount</th>
                                        <th>Status</th>
                                        <th className="col-actions">Actions</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {bkgRows.length === 0 ? (
                                        <tr>
                                            <td colSpan={5} className="empty">
                                                No service bookings yet.
                                            </td>
                                        </tr>
                                    ) : (
                                        bkgRows.map(b => (
                                            <tr key={String(b.id)}>
                                                <td>
                                                    <span className="cust-id-chip wine">{text(b.booking_number)}</span>
                                                </td>
                                                <td>
                                                    <div className="cust-booking-cell">
                                                        <strong>{text(b.service_title) || 'Service'}</strong>
                                                        <span>
                                                            Scheduled: {text(b.scheduled_date) || '—'} • Provider:{' '}
                                                            {text(b.provider) || 'Unassigned'}
                                                        </span>
                                                    </div>
                                                </td>
                                                <td>
                                                    <strong>{money(b.total_amount)}</strong>
                                                </td>
                                                <td>
                                                    <Value v={b.status} kind="status" />
                                                </td>
                                                <td className="col-actions">
                                                    <Link className="btn-view" to={href(`services/bookings/${b.id}`)}>
                                                        <Eye size={13} /> View
                                                    </Link>
                                                </td>
                                            </tr>
                                        ))
                                    )}
                                </tbody>
                            </table>
                        </div>
                    </section>
                </div>
            </div>
        </div>
    );
}
