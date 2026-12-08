import { useState } from 'react';
import { Link } from 'react-router-dom';
import { CheckCircle2, Clock, CreditCard, Eye, RotateCcw, ShoppingBag, Wrench } from 'lucide-react';
import { money, obj, rows, text } from '../api';
import { href, useData } from '../lib/portal';
import { ErrorState, Loading } from '../components/Feedback';
import { Filters } from '../components/Filters';
import { Pagination } from '../components/Pagination';
import { Table, Value } from '../components/Table';

export function Payments() {
    const [params, setParams] = useState<Record<string, string>>({});
    const q = useData('payments', params);
    const data = q.data ?? {};
    const summary = obj(data.summary);
    const list = rows(data.transactions);
    const activeSource = params.source ?? '';

    const setSource = (src: string) => {
        setParams(prev => {
            const next = { ...prev };
            if (src) next.source = src;
            else delete next.source;
            delete next.page;
            return next;
        });
    };

    const totalAll = Number(summary.orders_count ?? 0) + Number(summary.bookings_count ?? 0);

    return (
        <div className="detail-stack">
            <div className="kpis">
                <div className="kpi">
                    <div className="kpi-head">
                        <span>Total Collected</span>
                        <span className="kpi-icon"><CheckCircle2 size={18} /></span>
                    </div>
                    <strong>{money(summary.total_collected)}</strong>
                    <span className="muted fine">{text(summary.paid_count)} paid transactions</span>
                </div>
                <div className="kpi">
                    <div className="kpi-head">
                        <span>Channel Split</span>
                        <span className="kpi-icon"><ShoppingBag size={18} /></span>
                    </div>
                    <strong>{money(summary.collected_orders)}</strong>
                    <span className="muted fine">Services: {money(summary.collected_services)}</span>
                </div>
                <div className="kpi">
                    <div className="kpi-head">
                        <span>Online &amp; Wallet</span>
                        <span className="kpi-icon"><CreditCard size={18} /></span>
                    </div>
                    <strong>{money(summary.digital_total)}</strong>
                    <span className="muted fine">COD collected: {money(summary.cod_total)}</span>
                </div>
                <div className="kpi">
                    <div className="kpi-head">
                        <span>Pending / Refunded</span>
                        <span className="kpi-icon"><Clock size={18} /></span>
                    </div>
                    <strong>{money(summary.pending_total)}</strong>
                    <span className="muted fine">
                        {text(summary.pending_count)} pending · {money(summary.refunded_total)} refunded
                    </span>
                </div>
            </div>

            <section className="panel">
                <div className="source-tabs" role="tablist" aria-label="Payment source">
                    <button
                        type="button"
                        role="tab"
                        aria-selected={activeSource === ''}
                        className={`source-tab${activeSource === '' ? ' active' : ''}`}
                        onClick={() => setSource('')}
                    >
                        All Transactions <span className="count-pill">{totalAll}</span>
                    </button>
                    <button
                        type="button"
                        role="tab"
                        aria-selected={activeSource === 'order'}
                        className={`source-tab${activeSource === 'order' ? ' active' : ''}`}
                        onClick={() => setSource('order')}
                    >
                        <ShoppingBag size={14} /> E-Commerce Orders <span className="count-pill">{text(summary.orders_count)}</span>
                    </button>
                    <button
                        type="button"
                        role="tab"
                        aria-selected={activeSource === 'booking'}
                        className={`source-tab${activeSource === 'booking' ? ' active' : ''}`}
                        onClick={() => setSource('booking')}
                    >
                        <Wrench size={14} /> Service Bookings <span className="count-pill">{text(summary.bookings_count)}</span>
                    </button>
                </div>

                <div className="panel-toolbar">
                    <Filters
                        spec={[
                            { key: 'q', label: 'Search' },
                            {
                                key: 'method',
                                label: 'Method',
                                options: [
                                    { value: 'ONLINE', label: 'Online' },
                                    { value: 'COD', label: 'COD' },
                                    { value: 'WALLET', label: 'Wallet' },
                                ],
                            },
                            {
                                key: 'payment_status',
                                label: 'Payment status',
                                options: [
                                    { value: 'PAID', label: 'Paid' },
                                    { value: 'PENDING', label: 'Pending' },
                                    { value: 'REFUNDED', label: 'Refunded' },
                                    { value: 'FAILED', label: 'Failed' },
                                ],
                            },
                            { key: 'start_date', label: 'From', type: 'date' },
                            { key: 'end_date', label: 'To', type: 'date' },
                        ]}
                        params={params}
                        update={next => setParams(activeSource && !next.source ? { ...next, source: activeSource } : next)}
                    />
                </div>

                {q.isPending ? (
                    <Loading />
                ) : q.isError ? (
                    <ErrorState error={q.error} retry={() => q.refetch()} />
                ) : (
                    <>
                        <Table
                            data={list}
                            empty="No payment transactions match these filters."
                            columns={[
                                { key: 'reference', label: 'Reference' },
                                { key: 'source_label', label: 'Type' },
                                { key: 'customer_name', label: 'Customer' },
                                { key: 'amount', label: 'Amount', kind: 'money' },
                                { key: 'payment_method', label: 'Method' },
                                { key: 'payment_status', label: 'Status', kind: 'status' },
                                { key: 'created_at', label: 'Date', kind: 'date' },
                            ]}
                            actions={r => (
                                r.source === 'order' ? (
                                    <Link className="btn-view" to={href(`ecom/orders/${r.detail_id}`)}>
                                        <Eye size={13} /> Order
                                    </Link>
                                ) : (
                                    <Link className="btn-view" to={href('services/bookings')}>
                                        <Eye size={13} /> Bookings
                                    </Link>
                                )
                            )}
                            renderCell={(r, c) => {
                                if (c.key === 'reference') {
                                    return (
                                        <div className="product-title-meta">
                                            <div className="product-title-row">
                                                <code className="code-badge">{text(r.reference)}</code>
                                                {typeof r.transaction_ref === 'string' && r.transaction_ref && (
                                                    <span className="muted fine">{r.transaction_ref}</span>
                                                )}
                                            </div>
                                            <span className="muted fine">{text(r.summary_text)}</span>
                                        </div>
                                    );
                                }
                                if (c.key === 'source_label') {
                                    const isOrder = r.source === 'order';
                                    return (
                                        <span className={`source-badge ${isOrder ? 'source-order' : 'source-service'}`}>
                                            {isOrder ? <ShoppingBag size={11} /> : <Wrench size={11} />}
                                            {text(r.source_label)}
                                        </span>
                                    );
                                }
                                if (c.key === 'customer_name') {
                                    return (
                                        <div className="product-title-meta">
                                            <strong className="cell-primary">{text(r.customer_name)}</strong>
                                            {typeof r.customer_phone === 'string' && r.customer_phone && (
                                                <span className="muted fine">{r.customer_phone}</span>
                                            )}
                                        </div>
                                    );
                                }
                                if (c.key === 'payment_method') {
                                    return <span className="method-pill">{text(r.payment_method)}</span>;
                                }
                                if (c.key === 'payment_status') {
                                    const st = String(r.payment_status ?? '');
                                    if (st === 'REFUNDED') {
                                        return (
                                            <span className="status warn">
                                                <RotateCcw size={10} /> Refunded
                                            </span>
                                        );
                                    }
                                    return <Value v={st} kind="status" colKey="payment_status" />;
                                }
                                if (c.kind) return <Value v={r[c.key]} kind={c.kind} colKey={c.key} />;
                                return <>{text(r[c.key])}</>;
                            }}
                        />
                        <Pagination value={data.transactions} params={params} update={setParams} />
                    </>
                )}
            </section>
        </div>
    );
}
