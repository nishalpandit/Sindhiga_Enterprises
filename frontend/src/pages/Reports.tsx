import { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { Download, IndianRupee, ShoppingBag, Users, Wrench } from 'lucide-react';
import {
    Area,
    AreaChart,
    Bar,
    BarChart,
    CartesianGrid,
    Cell,
    Legend,
    Pie,
    PieChart,
    ResponsiveContainer,
    Tooltip,
    XAxis,
    YAxis,
} from 'recharts';
import { csv, money, rows, text } from '../api';
import { useData } from '../lib/portal';
import { ErrorState, Loading } from '../components/Feedback';
import { Filters } from '../components/Filters';
import { Table } from '../components/Table';

const CHART_COLORS = ['#822438', '#0f766e', '#d97706', '#2563eb', '#64748b'];

function fmtDate(d: Date): string {
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, '0');
    const day = String(d.getDate()).padStart(2, '0');
    return `${y}-${m}-${day}`;
}

export function Reports() {
    const [params, setParams] = useState<Record<string, string>>({});
    const q = useData('reports', params);
    const exportCsv = useMutation({ mutationFn: () => csv(params) });
    const data = q.data ?? {};

    const applyPreset = (days: number | 'month' | 'all') => {
        if (days === 'all') {
            setParams({});
            return;
        }
        const end = new Date();
        let start = new Date();
        if (days === 'month') {
            start = new Date(end.getFullYear(), end.getMonth(), 1);
        } else {
            start.setDate(end.getDate() - (days - 1));
        }
        setParams({ start_date: fmtDate(start), end_date: fmtDate(end) });
    };

    const revenueSeries = rows(data.revenue_series);
    const paymentBreakdown = rows(data.payment_breakdown);
    const orderStatuses = rows(data.order_status_breakdown);
    const bookingStatuses = rows(data.booking_status_breakdown);
    const categoryRevenue = rows(data.category_revenue);
    const topProducts = rows(data.top_products);
    const topServices = rows(data.top_services);
    const topProviders = rows(data.top_providers);

    const ecomTotal = Number(data.ecom_total ?? 0);
    const servicesTotal = Number(data.services_total ?? 0);
    const splitPie = [
        { name: 'E-Commerce', value: ecomTotal },
        { name: 'Home Services', value: servicesTotal },
    ].filter(x => x.value > 0);

    const ordersCount = Number(data.orders_count ?? 0);
    const deliveredCount = Number(data.delivered_count ?? 0);
    const bookingsCount = Number(data.bookings_count ?? 0);
    const completedBookings = Number(data.completed_bookings ?? 0);
    const deliveryRate = ordersCount ? Math.round((deliveredCount / ordersCount) * 100) : 0;
    const completionRate = bookingsCount ? Math.round((completedBookings / bookingsCount) * 100) : 0;

    return (
        <div className="detail-stack">
            <section className="panel">
                <div className="panel-toolbar">
                    <div className="report-filter-wrap">
                        <div className="preset-pills" role="group" aria-label="Date presets">
                            <button type="button" className={`inv-pill${!params.start_date && !params.end_date ? ' active' : ''}`} onClick={() => applyPreset('all')}>All time</button>
                            <button type="button" className="inv-pill" onClick={() => applyPreset(7)}>Last 7 days</button>
                            <button type="button" className="inv-pill" onClick={() => applyPreset(30)}>Last 30 days</button>
                            <button type="button" className="inv-pill" onClick={() => applyPreset('month')}>This month</button>
                        </div>
                        <Filters
                            spec={[
                                { key: 'start_date', label: 'Start date', type: 'date' },
                                { key: 'end_date', label: 'End date', type: 'date' },
                            ]}
                            params={params}
                            update={setParams}
                        />
                    </div>
                    <div className="toolbar-actions">
                        <button className="primary" disabled={!q.isSuccess || exportCsv.isPending} onClick={() => exportCsv.mutate()}>
                            <Download size={15} /> {exportCsv.isPending ? 'Exporting…' : 'Export CSV'}
                        </button>
                    </div>
                </div>
                {exportCsv.isError && <ErrorState error={exportCsv.error} />}
            </section>

            {q.isPending ? (
                <Loading />
            ) : q.isError ? (
                <ErrorState error={q.error} retry={() => q.refetch()} />
            ) : (
                <>
                    <div className="kpis">
                        <div className="kpi">
                            <div className="kpi-head">
                                <span>Total Platform Revenue</span>
                                <span className="kpi-icon"><IndianRupee size={18} /></span>
                            </div>
                            <strong>{money(data.grand_total)}</strong>
                            <span className="muted fine">Refunded: {money(data.refunded_total)}</span>
                        </div>
                        <div className="kpi">
                            <div className="kpi-head">
                                <span>E-Commerce Sales</span>
                                <span className="kpi-icon"><ShoppingBag size={18} /></span>
                            </div>
                            <strong>{money(ecomTotal)}</strong>
                            <span className="muted fine">
                                {ordersCount} orders · {deliveryRate}% delivered · AOV {money(data.avg_order_value)}
                            </span>
                        </div>
                        <div className="kpi">
                            <div className="kpi-head">
                                <span>Home Service Revenue</span>
                                <span className="kpi-icon"><Wrench size={18} /></span>
                            </div>
                            <strong>{money(servicesTotal)}</strong>
                            <span className="muted fine">
                                {bookingsCount} bookings · {completionRate}% completed · Avg {money(data.avg_booking_value)}
                            </span>
                        </div>
                        <div className="kpi">
                            <div className="kpi-head">
                                <span>New Customers</span>
                                <span className="kpi-icon"><Users size={18} /></span>
                            </div>
                            <strong>{text(data.new_customers_count)}</strong>
                            <span className="muted fine">
                                Cancelled: {text(data.cancelled_orders_count)} orders · {text(data.cancelled_bookings_count)} bookings
                            </span>
                        </div>
                    </div>

                    <div className="charts-grid">
                        <section className="panel chart-card chart-card-wide">
                            <div className="chart-head">
                                <div>
                                    <h3>Revenue &amp; Activity Trend</h3>
                                    <span className="muted fine">Daily e-commerce vs home service revenue</span>
                                </div>
                            </div>
                            {revenueSeries.length > 0 ? (
                                <div className="chart-box">
                                    <ResponsiveContainer width="100%" height={270}>
                                        <AreaChart data={revenueSeries} margin={{ top: 10, right: 16, left: 4, bottom: 0 }}>
                                            <defs>
                                                <linearGradient id="ecomGrad" x1="0" y1="0" x2="0" y2="1">
                                                    <stop offset="5%" stopColor="#822438" stopOpacity={0.28} />
                                                    <stop offset="95%" stopColor="#822438" stopOpacity={0.02} />
                                                </linearGradient>
                                                <linearGradient id="svcGrad" x1="0" y1="0" x2="0" y2="1">
                                                    <stop offset="5%" stopColor="#0f766e" stopOpacity={0.25} />
                                                    <stop offset="95%" stopColor="#0f766e" stopOpacity={0.02} />
                                                </linearGradient>
                                            </defs>
                                            <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                                            <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#64748b' }} />
                                            <YAxis tick={{ fontSize: 11, fill: '#64748b' }} tickFormatter={v => `₹${v}`} />
                                            <Tooltip formatter={(val: unknown) => money(val)} />
                                            <Legend wrapperStyle={{ fontSize: 12 }} />
                                            <Area type="monotone" dataKey="ecom_revenue" name="E-Commerce" stroke="#822438" strokeWidth={2} fill="url(#ecomGrad)" />
                                            <Area type="monotone" dataKey="service_revenue" name="Home Services" stroke="#0f766e" strokeWidth={2} fill="url(#svcGrad)" />
                                        </AreaChart>
                                    </ResponsiveContainer>
                                </div>
                            ) : (
                                <div className="empty">No paid revenue data in selected date range.</div>
                            )}
                        </section>

                        <section className="panel chart-card">
                            <div className="chart-head">
                                <div>
                                    <h3>Revenue Channel Split</h3>
                                    <span className="muted fine">E-Commerce vs Home Services share</span>
                                </div>
                            </div>
                            {splitPie.length > 0 ? (
                                <div className="chart-box">
                                    <ResponsiveContainer width="100%" height={240}>
                                        <PieChart>
                                            <Pie data={splitPie} dataKey="value" nameKey="name" cx="50%" cy="50%" innerRadius={56} outerRadius={86} paddingAngle={3}>
                                                {splitPie.map((entry, idx) => (
                                                    <Cell key={entry.name} fill={CHART_COLORS[idx % CHART_COLORS.length]} />
                                                ))}
                                            </Pie>
                                            <Tooltip formatter={(val: unknown) => money(val)} />
                                            <Legend wrapperStyle={{ fontSize: 12 }} />
                                        </PieChart>
                                    </ResponsiveContainer>
                                </div>
                            ) : (
                                <div className="empty">No revenue recorded yet.</div>
                            )}
                        </section>

                        <section className="panel chart-card">
                            <div className="chart-head">
                                <div>
                                    <h3>Payment Channels</h3>
                                    <span className="muted fine">Collected revenue by payment method</span>
                                </div>
                            </div>
                            {paymentBreakdown.length > 0 ? (
                                <div className="chart-box">
                                    <ResponsiveContainer width="100%" height={240}>
                                        <BarChart data={paymentBreakdown} margin={{ top: 10, right: 16, left: 4, bottom: 0 }}>
                                            <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                                            <XAxis dataKey="method" tick={{ fontSize: 11, fill: '#64748b' }} />
                                            <YAxis tick={{ fontSize: 11, fill: '#64748b' }} tickFormatter={v => `₹${v}`} />
                                            <Tooltip formatter={(val: unknown) => money(val)} />
                                            <Bar dataKey="amount" name="Amount" radius={[6, 6, 0, 0]}>
                                                {paymentBreakdown.map((row, idx) => (
                                                    <Cell key={String(row.method)} fill={CHART_COLORS[idx % CHART_COLORS.length]} />
                                                ))}
                                            </Bar>
                                        </BarChart>
                                    </ResponsiveContainer>
                                </div>
                            ) : (
                                <div className="empty">No payment channel data.</div>
                            )}
                        </section>

                        <section className="panel chart-card">
                            <div className="chart-head">
                                <div>
                                    <h3>Category Performance</h3>
                                    <span className="muted fine">Top product &amp; service categories by revenue</span>
                                </div>
                            </div>
                            {categoryRevenue.length > 0 ? (
                                <div className="chart-box">
                                    <ResponsiveContainer width="100%" height={250}>
                                        <BarChart data={categoryRevenue} layout="vertical" margin={{ top: 6, right: 20, left: 10, bottom: 0 }}>
                                            <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                                            <XAxis type="number" tick={{ fontSize: 11, fill: '#64748b' }} tickFormatter={v => `₹${v}`} />
                                            <YAxis type="category" dataKey="name" width={120} tick={{ fontSize: 11, fill: '#334155' }} />
                                            <Tooltip formatter={(val: unknown) => money(val)} />
                                            <Bar dataKey="revenue" name="Revenue" fill="#822438" radius={[0, 6, 6, 0]} />
                                        </BarChart>
                                    </ResponsiveContainer>
                                </div>
                            ) : (
                                <div className="empty">No category revenue data.</div>
                            )}
                        </section>

                        <section className="panel chart-card">
                            <div className="chart-head">
                                <div>
                                    <h3>Order &amp; Booking Statuses</h3>
                                    <span className="muted fine">Lifecycle distribution across platform</span>
                                </div>
                            </div>
                            {orderStatuses.length > 0 || bookingStatuses.length > 0 ? (
                                <div className="chart-box">
                                    <ResponsiveContainer width="100%" height={250}>
                                        <BarChart
                                            data={[
                                                ...orderStatuses.map(x => ({ name: `Order: ${x.label}`, count: Number(x.count ?? 0), fill: '#822438' })),
                                                ...bookingStatuses.map(x => ({ name: `Booking: ${x.label}`, count: Number(x.count ?? 0), fill: '#0f766e' })),
                                            ]}
                                            margin={{ top: 6, right: 16, left: 0, bottom: 32 }}
                                        >
                                            <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                                            <XAxis dataKey="name" tick={{ fontSize: 10, fill: '#64748b' }} interval={0} angle={-18} textAnchor="end" />
                                            <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#64748b' }} />
                                            <Tooltip />
                                            <Bar dataKey="count" name="Count" radius={[6, 6, 0, 0]}>
                                                {[
                                                    ...orderStatuses.map((_, i) => <Cell key={`o-${i}`} fill="#822438" />),
                                                    ...bookingStatuses.map((_, i) => <Cell key={`b-${i}`} fill="#0f766e" />),
                                                ]}
                                            </Bar>
                                        </BarChart>
                                    </ResponsiveContainer>
                                </div>
                            ) : (
                                <div className="empty">No orders or bookings yet.</div>
                            )}
                        </section>
                    </div>

                    <div className="reports-tables-grid">
                        <section className="panel">
                            <div className="panel-toolbar compact">
                                <div className="toolbar-meta">
                                    <strong>Top Selling Products</strong>
                                    <span className="count-pill">{topProducts.length}</span>
                                </div>
                            </div>
                            <Table
                                data={topProducts}
                                empty="No paid product sales yet."
                                columns={[
                                    { key: 'title', label: 'Product' },
                                    { key: 'units', label: 'Units' },
                                    { key: 'revenue', label: 'Revenue', kind: 'money' },
                                ]}
                            />
                        </section>

                        <section className="panel">
                            <div className="panel-toolbar compact">
                                <div className="toolbar-meta">
                                    <strong>Top Home Services</strong>
                                    <span className="count-pill">{topServices.length}</span>
                                </div>
                            </div>
                            <Table
                                data={topServices}
                                empty="No service bookings yet."
                                columns={[
                                    { key: 'title', label: 'Service' },
                                    { key: 'bookings', label: 'Bookings' },
                                    { key: 'completed', label: 'Completed' },
                                    { key: 'revenue', label: 'Revenue', kind: 'money' },
                                ]}
                            />
                        </section>

                        <section className="panel">
                            <div className="panel-toolbar compact">
                                <div className="toolbar-meta">
                                    <strong>Top Service Providers</strong>
                                    <span className="count-pill">{topProviders.length}</span>
                                </div>
                            </div>
                            <Table
                                data={topProviders}
                                empty="No provider bookings yet."
                                columns={[
                                    { key: 'name', label: 'Provider' },
                                    { key: 'bookings', label: 'Bookings' },
                                    { key: 'completed', label: 'Completed' },
                                    { key: 'revenue', label: 'Revenue', kind: 'money' },
                                ]}
                            />
                        </section>
                    </div>
                </>
            )}
        </div>
    );
}
