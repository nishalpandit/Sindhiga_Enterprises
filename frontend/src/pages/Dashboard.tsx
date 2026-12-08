import { useEffect, useState } from 'react';
import {
    Activity,
    BatteryCharging,
    Cable,
    Calendar,
    CalendarDays,
    IndianRupee,
    Layers,
    Lightbulb,
    Plug,
    ShoppingBag,
    TrendingDown,
    TrendingUp,
    Users,
    Wind,
    Wrench,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import {
    Area,
    Bar,
    BarChart,
    CartesianGrid,
    Cell,
    ComposedChart,
    Line,
    Pie,
    PieChart,
    ResponsiveContainer,
    Tooltip,
    XAxis,
    YAxis,
} from 'recharts';
import { money, obj, rows, text } from '../api';
import { ErrorState, Loading } from '../components/Feedback';
import { href, useData } from '../lib/portal';

type TrendPoint = {
    label: string;
    date?: string;
    revenue: number;
    orders: number;
    bookings: number;
};

type CategoryStat = {
    name: string;
    count: number;
    percent: number;
};

function num(v: unknown): number {
    const n = Number(v);
    return Number.isFinite(n) ? n : 0;
}

function compactInr(value: number): string {
    const abs = Math.abs(value);
    if (abs >= 10000000) return `₹${(value / 10000000).toFixed(1)}Cr`;
    if (abs >= 100000) return `₹${(value / 100000).toFixed(1)}L`;
    if (abs >= 1000) return `₹${(value / 1000).toFixed(1)}K`;
    return `₹${Math.round(value).toLocaleString('en-IN')}`;
}

function categoryIcon(name: string) {
    const lower = name.toLowerCase();
    if (lower.includes('ac') || lower.includes('cool') || lower.includes('hvac') || lower.includes('fan')) return Wind;
    if (lower.includes('wire') || lower.includes('cable')) return Cable;
    if (lower.includes('switch') || lower.includes('socket') || lower.includes('plug') || lower.includes('mcb')) return Plug;
    if (lower.includes('light') || lower.includes('bulb') || lower.includes('lamp')) return Lightbulb;
    if (lower.includes('inverter') || lower.includes('battery') || lower.includes('power') || lower.includes('solar')) return BatteryCharging;
    if (lower.includes('repair') || lower.includes('plumb') || lower.includes('service') || lower.includes('install')) return Wrench;
    return Layers;
}

function TrendTooltip({
    active,
    payload,
    label,
}: {
    active?: boolean;
    payload?: Array<{ payload?: TrendPoint }>;
    label?: string;
}) {
    if (!active || !payload?.length) return null;
    const pt = payload[0]?.payload;
    if (!pt) return null;
    return (
        <div className="dash-tooltip">
            <div className="dash-tooltip-title">
                {label || pt.label}: <strong>{money(pt.revenue)}</strong>
            </div>
            <div className="dash-tooltip-sub">
                ({pt.orders} Orders, {pt.bookings} Bookings)
            </div>
        </div>
    );
}

function isoDate(d: Date): string {
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, '0');
    const day = String(d.getDate()).padStart(2, '0');
    return `${y}-${m}-${day}`;
}

export function Dashboard() {
    const today = new Date();
    const defaultStart = isoDate(new Date(today.getFullYear(), today.getMonth(), 1));
    const defaultEnd = isoDate(today);

    const [period, setPeriod] = useState<'monthly' | 'daily' | 'custom'>('monthly');
    const [startDate, setStartDate] = useState<string>(defaultStart);
    const [endDate, setEndDate] = useState<string>(defaultEnd);

    const params: Record<string, string> =
        period === 'custom' && startDate && endDate ? { start_date: startDate, end_date: endDate } : {};
    const q = useData('dashboard', params);
    const [snapshot, setSnapshot] = useState<unknown>(null);

    useEffect(() => {
        if (q.data) setSnapshot(q.data);
    }, [q.data]);

    const resolved = q.data ?? snapshot;
    const data = obj(resolved);
    const trends = obj(data.kpi_trends);

    const totalCustomers = num(data.total_customers);
    const totalOrders = num(data.total_orders);
    const totalBookings = num(data.total_service_bookings);
    const totalRevenue = num(data.total_revenue);
    const ecomRevenue = num(data.ecom_revenue);
    const servicesRevenue = num(data.services_revenue);

    const monthlyTrend: TrendPoint[] = rows(data.monthly_trend).map((r) => ({
        label: text(r.label),
        date: text(r.date),
        revenue: num(r.revenue),
        orders: num(r.orders),
        bookings: num(r.bookings),
    }));

    const weeklyVolume: TrendPoint[] = rows(data.weekly_volume).map((r) => ({
        label: text(r.label),
        date: text(r.date),
        revenue: num(r.revenue),
        orders: num(r.orders),
        bookings: num(r.bookings),
    }));

    const customTrend: TrendPoint[] = rows(data.custom_trend).map((r) => ({
        label: text(r.label),
        date: text(r.date),
        revenue: num(r.revenue),
        orders: num(r.orders),
        bookings: num(r.bookings),
    }));

    const activeTrend =
        period === 'monthly' ? monthlyTrend : period === 'daily' ? weeklyVolume : customTrend;

    const periodHeading =
        period === 'monthly'
            ? 'Last 6 Months'
            : period === 'daily'
              ? 'Last 7 Days'
              : startDate && endDate
                ? `${startDate} to ${endDate}`
                : 'Custom Range';

    const periodSubtitle =
        period === 'monthly'
            ? 'Monthly Revenue vs Service Bookings'
            : period === 'daily'
              ? 'Daily Revenue vs Service Bookings'
              : 'Selected Date Range Revenue vs Service Bookings';

    const categoryVolume: CategoryStat[] = rows(data.category_volume).map((r) => ({
        name: text(r.name) || 'General',
        count: num(r.count),
        percent: num(r.percent),
    }));

    const fulfillment = obj(data.service_fulfillment);
    const fulfillRate = Math.max(0, Math.min(100, Math.round(num(fulfillment.rate))));
    const fulfillCompleted = num(fulfillment.completed);
    const fulfillInProgress = num(fulfillment.in_progress);
    const fulfillAssigned = num(fulfillment.assigned);
    const activeProviders = num(fulfillment.active_providers);
    const onlineProviders = num(fulfillment.online_providers);

    const shareTotal = ecomRevenue + servicesRevenue;
    const ecomPct = shareTotal > 0 ? Math.round((ecomRevenue / shareTotal) * 100) : 0;
    const servicesPct = shareTotal > 0 ? 100 - ecomPct : 0;
    const shareData =
        shareTotal > 0
            ? [
                  { name: 'E-commerce Orders', value: ecomRevenue, pct: ecomPct, color: '#6e112c' },
                  { name: 'Services', value: servicesRevenue, pct: servicesPct, color: '#d96b52' },
              ]
            : [{ name: 'No Revenue', value: 1, pct: 0, color: '#efe8eb' }];

    const kpis = [
        {
            label: 'Total Customers',
            value: totalCustomers.toLocaleString('en-IN'),
            icon: Users,
            trend: {
                text: `+${num(trends.customers_month).toLocaleString('en-IN')} this month`,
                negative: num(trends.customers_month) < 0,
            },
            to: href('/customers'),
        },
        {
            label: 'Total Orders',
            value: totalOrders.toLocaleString('en-IN'),
            icon: ShoppingBag,
            trend: {
                text: `+${num(trends.orders_week).toLocaleString('en-IN')} this week`,
                negative: num(trends.orders_week) < 0,
            },
            to: href('/ecom/orders'),
        },
        {
            label: 'Total Service Bookings',
            value: totalBookings.toLocaleString('en-IN'),
            icon: CalendarDays,
            trend: {
                text: `+${num(trends.bookings_week).toLocaleString('en-IN')} this week`,
                negative: num(trends.bookings_week) < 0,
            },
            to: href('/services/bookings'),
        },
        {
            label: 'Total Revenue',
            value: money(totalRevenue),
            icon: IndianRupee,
            trend: {
                text: `${compactInr(num(trends.revenue_month))} this month`,
                negative: num(trends.revenue_month) < 0,
            },
            to: href('/payments'),
        },
    ];

    const ringRadius = 42;
    const ringCircumference = 2 * Math.PI * ringRadius;
    const ringOffset = ringCircumference - (fulfillRate / 100) * ringCircumference;

    return (
        <div className="dash-page">
            {q.error && !resolved && <ErrorState error={q.error} retry={() => void q.refetch()} />}
            {q.isLoading && !resolved && <Loading />}

            {resolved != null && (
                <>
                    {/* Top 4 KPI Cards */}
                    <section className="dash-kpi-grid" aria-label="Key Performance Indicators">
                        {kpis.map((item) => {
                            const Icon = item.icon;
                            const TrendIcon = item.trend.negative ? TrendingDown : TrendingUp;
                            return (
                                <Link key={item.label} to={item.to} className="dash-kpi-card">
                                    <div className="dash-kpi-top">
                                        <span className="dash-kpi-label">{item.label}</span>
                                        <span className="dash-kpi-icon">
                                            <Icon size={17} strokeWidth={1.9} />
                                        </span>
                                    </div>
                                    <div className="dash-kpi-bottom">
                                        <strong className="dash-kpi-value">{item.value}</strong>
                                        <span className={`dash-kpi-pill ${item.trend.negative ? 'neg' : 'pos'}`}>
                                            <TrendIcon size={12} />
                                            <span>{item.trend.text}</span>
                                        </span>
                                    </div>
                                </Link>
                            );
                        })}
                    </section>

                    {/* Middle Charts Grid */}
                    <section className="dash-main-grid">
                        {/* Left: Revenue & Bookings Trend */}
                        <article className="dash-card dash-trend-card">
                            <div className="dash-card-head">
                                <div>
                                    <h2 className="dash-card-title">
                                        Revenue &amp; Bookings Trend ({periodHeading})
                                    </h2>
                                    <p className="dash-card-sub">{periodSubtitle}</p>
                                </div>
                                <div className="dash-trend-controls">
                                    <div className="dash-period-wrap">
                                        <button
                                            type="button"
                                            className={`dash-period-btn ${period === 'monthly' ? 'active' : ''}`}
                                            onClick={() => setPeriod('monthly')}
                                        >
                                            Last 6 Months · Monthly
                                        </button>
                                        <button
                                            type="button"
                                            className={`dash-period-btn ${period === 'daily' ? 'active' : ''}`}
                                            onClick={() => setPeriod('daily')}
                                        >
                                            Last 7 Days · Daily
                                        </button>
                                        <button
                                            type="button"
                                            className={`dash-period-btn ${period === 'custom' ? 'active' : ''}`}
                                            onClick={() => setPeriod('custom')}
                                        >
                                            <Calendar size={13} />
                                            Date to Date
                                        </button>
                                    </div>
                                    {period === 'custom' && (
                                        <div className="dash-date-range">
                                            <span className="dash-date-tag">From</span>
                                            <input
                                                type="date"
                                                aria-label="Start date"
                                                className="dash-date-input"
                                                value={startDate}
                                                max={endDate || undefined}
                                                onChange={(e) => setStartDate(e.target.value)}
                                            />
                                            <span className="dash-date-tag">To</span>
                                            <input
                                                type="date"
                                                aria-label="End date"
                                                className="dash-date-input"
                                                value={endDate}
                                                min={startDate || undefined}
                                                onChange={(e) => setEndDate(e.target.value)}
                                            />
                                        </div>
                                    )}
                                </div>
                            </div>

                            <div className="dash-chart-box">
                                <ResponsiveContainer width="100%" height={300}>
                                    <ComposedChart data={activeTrend} margin={{ top: 14, right: 10, left: 0, bottom: 4 }}>
                                        <defs>
                                            <linearGradient id="dashRevGrad" x1="0" y1="0" x2="0" y2="1">
                                                <stop offset="0%" stopColor="#6e112c" stopOpacity={0.28} />
                                                <stop offset="95%" stopColor="#6e112c" stopOpacity={0.02} />
                                            </linearGradient>
                                        </defs>
                                        <CartesianGrid strokeDasharray="3 3" stroke="#efe6e9" />
                                        <XAxis
                                            dataKey="label"
                                            tick={{ fill: '#7d6e74', fontSize: 12 }}
                                            axisLine={{ stroke: '#e6dce0' }}
                                            tickLine={false}
                                        />
                                        <YAxis
                                            yAxisId="rev"
                                            tickFormatter={(v: number) => compactInr(Number(v))}
                                            tick={{ fill: '#7d6e74', fontSize: 12 }}
                                            axisLine={false}
                                            tickLine={false}
                                            width={58}
                                        />
                                        <YAxis
                                            yAxisId="count"
                                            orientation="right"
                                            allowDecimals={false}
                                            tick={{ fill: '#7d6e74', fontSize: 12 }}
                                            axisLine={false}
                                            tickLine={false}
                                            width={30}
                                        />
                                        <Tooltip content={<TrendTooltip />} />
                                        <Area
                                            yAxisId="rev"
                                            type="monotone"
                                            dataKey="revenue"
                                            name="Revenue (₹)"
                                            stroke="#6e112c"
                                            strokeWidth={2.5}
                                            fill="url(#dashRevGrad)"
                                            dot={{ r: 4, fill: '#6e112c', stroke: '#ffffff', strokeWidth: 2 }}
                                            activeDot={{ r: 6, fill: '#6e112c', stroke: '#ffffff', strokeWidth: 2 }}
                                        />
                                        <Line
                                            yAxisId="count"
                                            type="monotone"
                                            dataKey="bookings"
                                            name="Bookings"
                                            stroke="#d96b52"
                                            strokeWidth={2}
                                            strokeDasharray="4 4"
                                            dot={{ r: 3.5, fill: '#d96b52', stroke: '#ffffff', strokeWidth: 1.5 }}
                                            activeDot={{ r: 5, fill: '#d96b52', stroke: '#ffffff', strokeWidth: 1.5 }}
                                        />
                                    </ComposedChart>
                                </ResponsiveContainer>
                            </div>

                            <div className="dash-legend">
                                <span className="dash-legend-item">
                                    <span className="dash-swatch wine" />
                                    Revenue (₹)
                                </span>
                                <span className="dash-legend-item">
                                    <span className="dash-dot coral" />
                                    Bookings
                                </span>
                            </div>
                        </article>

                        {/* Right Top + Middle Cards */}
                        <div className="dash-side-stack">
                            <article className="dash-card dash-share-card">
                                <div className="dash-card-head compact">
                                    <div>
                                        <h2 className="dash-card-title">Revenue &amp; Service Share</h2>
                                        <p className="dash-card-sub">Sales Breakdown</p>
                                    </div>
                                </div>

                                <div className="dash-share-body">
                                    <div className="dash-donut-wrap">
                                        <ResponsiveContainer width={144} height={144}>
                                            <PieChart>
                                                <Pie
                                                    data={shareData}
                                                    dataKey="value"
                                                    nameKey="name"
                                                    cx="50%"
                                                    cy="50%"
                                                    innerRadius={43}
                                                    outerRadius={64}
                                                    paddingAngle={shareTotal > 0 ? 3 : 0}
                                                    stroke="none"
                                                >
                                                    {shareData.map((entry) => (
                                                        <Cell key={entry.name} fill={entry.color} />
                                                    ))}
                                                </Pie>
                                                <Tooltip
                                                    formatter={(value: unknown) => money(num(value))}
                                                    contentStyle={{
                                                        borderRadius: '10px',
                                                        border: '1px solid #eadfe3',
                                                        fontSize: '12px',
                                                    }}
                                                />
                                            </PieChart>
                                        </ResponsiveContainer>
                                        <div className="dash-donut-center">
                                            <strong>{compactInr(totalRevenue)}</strong>
                                            <span>Total</span>
                                        </div>
                                    </div>

                                    <div className="dash-share-legend">
                                        <div className="dash-share-row">
                                            <span className="dash-share-ico wine">
                                                <ShoppingBag size={13} />
                                            </span>
                                            <div className="dash-share-meta">
                                                <span>E-commerce Orders ({ecomPct}%):</span>
                                                <strong>
                                                    {money(ecomRevenue)} <small>({totalOrders})</small>
                                                </strong>
                                            </div>
                                        </div>
                                        <div className="dash-share-row">
                                            <span className="dash-share-ico coral">
                                                <Wrench size={13} />
                                            </span>
                                            <div className="dash-share-meta">
                                                <span>Services ({servicesPct}%):</span>
                                                <strong>
                                                    {money(servicesRevenue)} <small>({totalBookings})</small>
                                                </strong>
                                            </div>
                                        </div>
                                    </div>
                                </div>
                            </article>

                            <article className="dash-card dash-weekly-card">
                                <div className="dash-card-head compact">
                                    <div>
                                        <h2 className="dash-card-title">Weekly Booking &amp; Order Volume</h2>
                                    </div>
                                </div>

                                <div className="dash-weekly-chart">
                                    <ResponsiveContainer width="100%" height={164}>
                                        <BarChart data={weeklyVolume} margin={{ top: 8, right: 6, left: -24, bottom: 0 }}>
                                            <CartesianGrid vertical={false} strokeDasharray="3 3" stroke="#f0e8eb" />
                                            <XAxis
                                                dataKey="label"
                                                tick={{ fill: '#7d6e74', fontSize: 11.5 }}
                                                axisLine={{ stroke: '#e6dce0' }}
                                                tickLine={false}
                                            />
                                            <YAxis
                                                allowDecimals={false}
                                                tick={{ fill: '#7d6e74', fontSize: 11.5 }}
                                                axisLine={false}
                                                tickLine={false}
                                            />
                                            <Tooltip
                                                contentStyle={{
                                                    borderRadius: '10px',
                                                    border: '1px solid #eadfe3',
                                                    fontSize: '12px',
                                                }}
                                            />
                                            <Bar
                                                dataKey="orders"
                                                name="E-commerce Orders"
                                                stackId="vol"
                                                fill="#6e112c"
                                                barSize={24}
                                                radius={[0, 0, 0, 0]}
                                            />
                                            <Bar
                                                dataKey="bookings"
                                                name="Service Bookings"
                                                stackId="vol"
                                                fill="#d96b52"
                                                barSize={24}
                                                radius={[5, 5, 0, 0]}
                                            />
                                        </BarChart>
                                    </ResponsiveContainer>
                                </div>

                                <div className="dash-legend compact">
                                    <span className="dash-legend-item">
                                        <span className="dash-swatch wine" />
                                        E-commerce Orders
                                    </span>
                                    <span className="dash-legend-item">
                                        <span className="dash-swatch coral" />
                                        Service Bookings
                                    </span>
                                </div>
                            </article>
                        </div>
                    </section>

                    {/* Bottom Grid: Category Volume & Fulfillment Rate */}
                    <section className="dash-bottom-grid">
                        <article className="dash-card dash-cat-card">
                            <div className="dash-card-head compact">
                                <div>
                                    <h2 className="dash-card-title">Category-wise Sales &amp; Booking Volume</h2>
                                </div>
                            </div>

                            {categoryVolume.length === 0 ? (
                                <p className="dash-empty">No category orders or bookings recorded yet.</p>
                            ) : (
                                <div className="dash-cat-list">
                                    {categoryVolume.map((cat) => {
                                        const Icon = categoryIcon(cat.name);
                                        const pct = Math.max(0, Math.min(100, Math.round(cat.percent)));
                                        return (
                                            <div key={cat.name} className="dash-cat-row">
                                                <div className="dash-cat-name">
                                                    <Icon size={15} />
                                                    <span>{cat.name}</span>
                                                </div>
                                                <div className="dash-cat-track-wrap">
                                                    <div className="dash-cat-track">
                                                        <div className="dash-cat-fill" style={{ width: `${Math.max(pct, cat.count > 0 ? 6 : 0)}%` }} />
                                                    </div>
                                                    <span className="dash-cat-pct">{pct}%</span>
                                                </div>
                                                <strong className="dash-cat-count">{cat.count}</strong>
                                            </div>
                                        );
                                    })}
                                </div>
                            )}
                        </article>

                        <article className="dash-card dash-fulfill-card">
                            <div className="dash-card-head compact">
                                <div>
                                    <h2 className="dash-card-title">Service Fulfillment &amp; Dispatch Rate</h2>
                                </div>
                            </div>

                            <div className="dash-fulfill-body">
                                <div className="dash-ring-wrap">
                                    <svg width="108" height="108" viewBox="0 0 108 108" className="dash-ring-svg">
                                        <circle
                                            cx="54"
                                            cy="54"
                                            r={ringRadius}
                                            fill="none"
                                            stroke="#f1eaed"
                                            strokeWidth="9"
                                        />
                                        <circle
                                            cx="54"
                                            cy="54"
                                            r={ringRadius}
                                            fill="none"
                                            stroke="#6e112c"
                                            strokeWidth="9"
                                            strokeLinecap="round"
                                            strokeDasharray={ringCircumference}
                                            strokeDashoffset={ringOffset}
                                            transform="rotate(-90 54 54)"
                                        />
                                    </svg>
                                    <div className="dash-ring-center">
                                        <strong>{fulfillRate}%</strong>
                                        <span>Fulfillment Rate</span>
                                    </div>
                                </div>

                                <div className="dash-fulfill-stats">
                                    <div className="dash-fulfill-tiles">
                                        <div className="dash-fulfill-tile">
                                            <span>Completed</span>
                                            <strong className="green">{fulfillCompleted}</strong>
                                        </div>
                                        <div className="dash-fulfill-tile">
                                            <span>In Progress</span>
                                            <strong className="amber">{fulfillInProgress}</strong>
                                        </div>
                                        <div className="dash-fulfill-tile">
                                            <span>Assigned</span>
                                            <strong className="wine">{fulfillAssigned}</strong>
                                        </div>
                                    </div>
                                    <div className="dash-fulfill-foot">
                                        <Activity size={13} />
                                        <span>
                                            Active Providers: <strong>{activeProviders}</strong> • Online:{' '}
                                            <strong>{onlineProviders}</strong>
                                        </span>
                                    </div>
                                </div>
                            </div>
                        </article>
                    </section>
                </>
            )}
        </div>
    );
}
