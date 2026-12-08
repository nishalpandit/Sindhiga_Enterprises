import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, Eye, Pencil } from 'lucide-react';
import { obj, rows, text } from '../api';
import { customerForm } from '../scope';
import { href, useData } from '../lib/portal';
import { Details } from '../components/Details';
import { FormModal } from '../components/EntityForm';
import { ErrorState, Loading } from '../components/Feedback';
import { Action } from '../components/RowActions';
import { Table } from '../components/Table';

export function CustomerDetail() {
    const { id } = useParams();
    const nav = useNavigate();
    const [editing, setEditing] = useState(false);
    const q = useData(`customers/${id}`);
    const data = q.data ?? {};
    const customer = obj(data.customer);
    const addrRows = rows(data.addresses);
    const ordRows = rows(data.orders);
    const bkgRows = rows(data.bookings);

    if (q.isPending) return <Loading />;
    if (q.isError) return <ErrorState error={q.error} />;

    return (
        <div className="detail-stack">
            <section className="panel">
                <div className="detail-card-head">
                    <div className="detail-title-group">
                        <span className="form-badge">Customer</span>
                        <h2>{text(customer.name)}</h2>
                    </div>
                    <div className="toolbar-actions">
                        <button type="button" className="btn-edit" onClick={() => setEditing(true)}>
                            <Pencil size={13} /> Edit
                        </button>
                        <Action
                            path={`customers/${id}/toggle`}
                            label={customer.is_active ? 'Block customer' : 'Unblock customer'}
                        />
                        <Action
                            path={`customers/${id}/delete`}
                            label="Delete"
                            onDone={() => nav(href('customers'))}
                        />
                        <Link className="secondary" to={href('customers')}>
                            <ArrowLeft size={15} /> Customers
                        </Link>
                    </div>
                </div>
                <div className="detail-body">
                    <Details
                        data={customer}
                        fields={[
                            { key: 'email', label: 'Email' },
                            { key: 'phone', label: 'Phone' },
                            { key: 'city', label: 'City' },
                            { key: 'state', label: 'State' },
                            { key: 'username', label: 'Username' },
                            { key: 'is_active', label: 'Account status', kind: 'status' },
                        ]}
                    />
                </div>
            </section>
            {editing && id && (
                <FormModal spec={customerForm} mode="edit" id={id} onClose={() => setEditing(false)} />
            )}

            <section className="panel">
                <div className="panel-toolbar compact">
                    <div className="toolbar-meta">
                        <strong>Addresses</strong>
                        <span className="count-pill">{addrRows.length}</span>
                    </div>
                </div>
                <Table
                    data={addrRows}
                    columns={[
                        { key: 'title', label: 'Title' },
                        { key: 'address_line_1', label: 'Address' },
                        { key: 'city', label: 'City' },
                        { key: 'state', label: 'State' },
                        { key: 'pincode', label: 'PIN' },
                    ]}
                />
            </section>

            <section className="panel">
                <div className="panel-toolbar compact">
                    <div className="toolbar-meta">
                        <strong>Recent orders</strong>
                        <span className="count-pill">{ordRows.length}</span>
                    </div>
                </div>
                <Table
                    data={ordRows}
                    columns={[
                        { key: 'order_number', label: 'Order' },
                        { key: 'total_amount', label: 'Amount', kind: 'money' },
                        { key: 'order_status', label: 'Status', kind: 'status' },
                    ]}
                    actions={r => (
                        <Link className="btn-view" to={href(`ecom/orders/${r.id}`)}>
                            <Eye size={13} /> View
                        </Link>
                    )}
                />
            </section>

            <section className="panel">
                <div className="panel-toolbar compact">
                    <div className="toolbar-meta">
                        <strong>Recent bookings</strong>
                        <span className="count-pill">{bkgRows.length}</span>
                    </div>
                </div>
                <Table
                    data={bkgRows}
                    columns={[
                        { key: 'booking_number', label: 'Booking' },
                        { key: 'service_title', label: 'Service' },
                        { key: 'total_amount', label: 'Amount', kind: 'money' },
                        { key: 'status', label: 'Status', kind: 'status' },
                    ]}
                />
            </section>
        </div>
    );
}
