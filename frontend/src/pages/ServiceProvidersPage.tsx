import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
    Clock,
    Download,
    Eye,
    FileCheck2,
    RefreshCw,
    Search,
    ShieldCheck,
    ShieldX,
    Star,
    User,
    Users,
    Wifi,
} from 'lucide-react';
import { obj, portalUrl, rows, text, type Row } from '../api';
import { useData } from '../lib/portal';
import { ErrorState, Loading } from '../components/Feedback';
import { ImageLightbox } from '../components/ImageLightbox';
import { Pagination } from '../components/Pagination';
import { ProviderKycModal } from '../components/ProviderKycModal';
import { Action } from '../components/RowActions';
import { SafeThumbButton } from '../components/SafeImage';
import { Value } from '../components/Table';

export function ServiceProvidersPage() {
    const [searchParams, setSearchParams] = useSearchParams();
    const params = Object.fromEntries(searchParams.entries());
    const [searchText, setSearchText] = useState(params.q ?? '');
    const [viewing, setViewing] = useState<Row | null>(null);
    const [lightbox, setLightbox] = useState<{ images: string[]; index: number; title: string } | null>(null);

    const q = useData('services/providers', params);
    const data = q.data ?? {};
    const summary = obj(data.provider_summary);
    const list = rows(data.providers);

    const activeStatus = params.status ?? '';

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
        { key: '', label: 'All Providers', count: Number(summary.all ?? 0), icon: <Users size={17} />, tone: 'wine' },
        { key: 'approved', label: 'Verified KYC', count: Number(summary.verified ?? 0), icon: <ShieldCheck size={17} />, tone: 'green' },
        { key: 'pending', label: 'Pending KYC', count: Number(summary.pending ?? 0), icon: <Clock size={17} />, tone: 'amber' },
        { key: 'rejected', label: 'Rejected KYC', count: Number(summary.rejected ?? 0), icon: <ShieldX size={17} />, tone: 'red' },
        { key: 'online', label: 'Online Now', count: Number(summary.online ?? 0), icon: <Wifi size={17} />, tone: 'blue' },
    ];

    const exportHref = portalUrl(`services/providers/?export=csv${searchParams.toString() ? `&${searchParams.toString()}` : ''}`);

    return (
        <div className="ord-page">
            <div className="ord-header">
                <div>
                    <div className="ret-title-row">
                        <h2>Service Providers &amp; E-Commerce Vendors</h2>
                        <span className="count-pill">{Number(summary.all ?? list.length)} Partners</span>
                    </div>
                    <p className="muted fine">Review unified partner accounts, assign Service Provider / E-Commerce Vendor modes, verify KYC documents, and manage availability.</p>
                </div>
                <div className="toolbar-actions">
                    <a className="secondary" href={exportHref}>
                        <Download size={15} /> Export CSV
                    </a>
                    <button type="button" className="secondary" onClick={() => q.refetch()} disabled={q.isFetching}>
                        <RefreshCw size={15} /> Refresh
                    </button>
                </div>
            </div>

            {/* 5 KPI Cards */}
            <div className="ret-kpi-strip">
                {statusCards.map(card => {
                    const isActive = activeStatus === card.key || (card.key === 'approved' && activeStatus === 'verified');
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

            {/* Search & Quick Filters */}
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
                            placeholder="Search by name, phone, email, company, vendor code, or ID..."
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
                            { value: '', label: 'All' },
                            { value: 'service_provider', label: `Service Providers (${Number(summary.service_providers ?? 0)})` },
                            { value: 'ecom_vendor', label: `E-Commerce Vendors (${Number(summary.ecom_vendors ?? 0)})` },
                            { value: 'both', label: `Both (${Number(summary.both_modes ?? 0)})` },
                            { value: 'active', label: 'Active' },
                            { value: 'suspended', label: 'Suspended' },
                            { value: 'not_submitted', label: `Not Submitted (${Number(summary.not_submitted ?? 0)})` },
                        ].map(f => (
                            <button
                                key={f.label}
                                type="button"
                                className={`chip-btn ${activeStatus === f.value ? 'active' : ''}`}
                                onClick={() => setFilter('status', f.value)}
                            >
                                {f.label}
                            </button>
                        ))}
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
                                        <th>Provider</th>
                                        <th>Contact</th>
                                        <th>City &amp; Stats</th>
                                        <th>KYC Status</th>
                                        <th>Account &amp; Availability</th>
                                        <th>Actions</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {list.length === 0 ? (
                                        <tr>
                                            <td colSpan={6} className="empty">No service providers match your filters.</td>
                                        </tr>
                                    ) : list.map((r: Row) => {
                                        const pid = String(r.id);
                                        const displayName = text(r.name);
                                        const imgUrl =
                                            typeof r.image === 'string' && r.image
                                                ? r.image
                                                : typeof r.profile_image === 'string' && r.profile_image
                                                    ? r.profile_image
                                                    : null;
                                        const docsCount = rows(r.kyc_documents).length;
                                        const cityText = text(r.city) !== '—' ? text(r.city) : text(r.location);

                                        return (
                                            <tr key={pid}>
                                                <td>
                                                    <div className="order-item-cell">
                                                        <SafeThumbButton
                                                            src={imgUrl}
                                                            alt={displayName}
                                                            imgClassName="provider-avatar"
                                                            title="View photo"
                                                            onOpen={() => imgUrl && setLightbox({ images: [imgUrl], index: 0, title: `${displayName} — Profile photo` })}
                                                            fallback={<span className="provider-avatar-empty"><User size={15} /></span>}
                                                        />
                                                        <div>
                                                            <div className="product-title-row">
                                                                <strong className="cell-primary">{displayName}</strong>
                                                                {Boolean(r.vendor_code) && <code className="code-badge">{text(r.vendor_code)}</code>}
                                                            </div>
                                                            {Boolean(r.company_name) && (
                                                                <div className="muted fine">{text(r.company_name)}</div>
                                                            )}
                                                            <div className="product-title-row" style={{ marginTop: 4 }}>
                                                                {r.is_service_provider !== false && (
                                                                    <span className="badge info">Service Provider</span>
                                                                )}
                                                                {Boolean(r.is_ecom_vendor) && (
                                                                    <span className="badge ok">E-Com Vendor</span>
                                                                )}
                                                            </div>
                                                        </div>
                                                    </div>
                                                </td>
                                                <td>
                                                    <strong>{text(r.phone)}</strong>
                                                    <div className="muted fine">{text(r.email)}</div>
                                                </td>
                                                <td>
                                                    <div className="product-title-row">
                                                        <span>{cityText}</span>
                                                        {r.rating != null && (
                                                            <span className="muted fine">
                                                                <Star size={11} style={{ verticalAlign: 'middle' }} /> {Number(r.rating).toFixed(1)}
                                                            </span>
                                                        )}
                                                    </div>
                                                    <div className="muted fine">
                                                        {Number(r.services_count ?? 0)} services · {Number(r.bookings_count ?? 0)} bookings
                                                    </div>
                                                    {(Boolean(r.is_ecom_vendor) || Number(r.products_count ?? 0) > 0 || Number(r.ecom_orders_count ?? 0) > 0) && (
                                                        <div className="muted fine">
                                                            {Number(r.products_count ?? 0)} products · {Number(r.ecom_orders_count ?? 0)} sub-orders
                                                        </div>
                                                    )}
                                                </td>
                                                <td>
                                                    <div className="ord-amt-cell">
                                                        <Value v={r.kyc_status} kind="status" colKey="kyc_status" />
                                                        {docsCount > 0 && (
                                                            <span className="muted fine">
                                                                <FileCheck2 size={11} style={{ verticalAlign: 'middle' }} /> {docsCount} {docsCount === 1 ? 'doc' : 'docs'}
                                                            </span>
                                                        )}
                                                    </div>
                                                </td>
                                                <td>
                                                    <div className="ord-amt-cell">
                                                        <Value v={r.is_active} kind="status" colKey="is_active" />
                                                        <span className={`ord-pay-pill ${r.is_online ? 'paid' : 'pending'}`}>
                                                            {r.is_online ? 'Online' : 'Offline'}
                                                        </span>
                                                    </div>
                                                </td>
                                                <td className="actions">
                                                    <button type="button" className="btn-view" onClick={() => setViewing(r)}>
                                                        <Eye size={13} /> {r.kyc_status === 'pending' ? 'Review KYC' : 'View'}
                                                    </button>
                                                    <Action
                                                        path={`services/providers/${pid}/verify`}
                                                        label={r.is_verified ? 'Revoke verification' : 'Verify'}
                                                    />
                                                    <Action
                                                        path={`services/providers/${pid}/toggle`}
                                                        label={r.is_active ? 'Disable' : 'Enable'}
                                                    />
                                                </td>
                                            </tr>
                                        );
                                    })}
                                </tbody>
                            </table>
                        </div>
                        <Pagination value={data.providers} params={params} update={updateParams} />
                    </>
                )}
            </section>

            {viewing && (
                <ProviderKycModal
                    provider={viewing}
                    onClose={() => setViewing(null)}
                    onOpenLightbox={(images, index, title) => setLightbox({ images, index, title })}
                />
            )}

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
