import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Eye, Plus, Star, User, X } from 'lucide-react';
import { itemImages, money, rows, text, type Row } from '../api';
import { customerForm, forms, type Column, type ListSpec } from '../scope';
import { href, useData } from '../lib/portal';
import { to12Hour } from '../lib/timeSlot';
import { Details } from '../components/Details';
import { FormModal } from '../components/EntityForm';
import { ErrorState, Loading } from '../components/Feedback';
import { Filters } from '../components/Filters';
import { ImageLightbox, ThumbStrip } from '../components/ImageLightbox';
import { Pagination } from '../components/Pagination';
import { ProductDetailModal } from '../components/ProductDetailModal';
import { ProviderKycModal } from '../components/ProviderKycModal';
import { Action, RowActions, workflowActions } from '../components/RowActions';
import { ServiceBookingModal } from '../components/ServiceBookingModal';
import { Table, Value } from '../components/Table';

function SubcategoryCell({ items, onEditSub }: { items: Row[]; onEditSub?: (id: string) => void }) {
    const [expanded, setExpanded] = useState(false);
    if (items.length === 0) return <span className="muted">No subcategories</span>;

    const visible = expanded ? items : items.slice(0, 4);
    const extra = items.length - 4;

    return (
        <div className="sub-chips">
            {visible.map(sub =>
                onEditSub ? (
                    <button
                        key={String(sub.id)}
                        type="button"
                        onClick={() => onEditSub(String(sub.id))}
                        className="sub-chip"
                        title="Edit subcategory"
                    >
                        {text(sub.name)}
                    </button>
                ) : (
                    <Link
                        key={String(sub.id)}
                        to={href(`ecom/subcategories/${sub.id}/edit`)}
                        className="sub-chip"
                        title="Edit subcategory"
                    >
                        {text(sub.name)}
                    </Link>
                )
            )}
            {extra > 0 && (
                <button type="button" className="sub-more-btn" onClick={() => setExpanded(e => !e)}>
                    {expanded ? 'Show less' : `+${extra} more`}
                </button>
            )}
        </div>
    );
}

function ProviderAvatar({
    src,
    name,
    onOpen,
}: {
    src: string | null;
    name: string;
    onOpen: () => void;
}) {
    const [broken, setBroken] = useState(false);
    if (!src || broken) {
        return (
            <span className="provider-avatar-empty" aria-hidden="true">
                <User size={16} />
            </span>
        );
    }
    return (
        <button type="button" className="thumb-btn" title={`View ${name} photo`} onClick={onOpen}>
            <img src={src} alt={name} className="provider-avatar-thumb" onError={() => setBroken(true)} />
        </button>
    );
}

export function ListPage({ spec }: { spec: ListSpec }) {
    const [params, setParams] = useState<Record<string, string>>({});
    const [viewingReturn, setViewingReturn] = useState<Row | null>(null);
    const [viewingProvider, setViewingProvider] = useState<Row | null>(null);
    const [viewingProduct, setViewingProduct] = useState<Row | null>(null);
    const [viewingBooking, setViewingBooking] = useState<Row | null>(null);
    const [lightbox, setLightbox] = useState<{ images: string[]; index: number; title: string } | null>(null);
    const [catModal, setCatModal] = useState<{ specPath: string; mode: 'create' | 'edit'; id?: string } | null>(null);
    const q = useData(spec.path, params);
    const list = rows(q.data?.[spec.key]);
    const isEcomCats = spec.path === 'ecom/categories';
    const isServiceCats = spec.path === 'services/categories';
    const isCustomers = spec.path === 'customers';
    const isProviders = spec.path === 'services/providers';
    const isPartners = spec.path === 'delivery/partners';
    const isProducts = spec.path === 'ecom/products';
    const isServices = spec.path === 'services/catalog';

    const tableColumns: Column[] = isEcomCats
        ? [
            { key: 'name', label: 'Category' },
            { key: 'subcategories', label: 'Subcategories' },
            { key: 'product_count', label: 'Products' },
            { key: 'status', label: 'Status', kind: 'status' },
        ]
        : spec.columns;

    const tableActions =
        spec.edit || spec.detail || spec.actions?.length || ['services/bookings', 'services/providers', 'delivery/assignments', 'ecom/returns', 'ecom/products'].includes(spec.path)
            ? (r: Row) => (
                <>
                    {spec.path === 'ecom/products' && (
                        <>
                            <button type="button" className="btn-view" onClick={() => setViewingProduct(r)}>
                                <Eye size={13} /> View
                            </button>
                            {['pending', 'rejected'].includes(String(r.approval_status ?? '')) && (
                                <Action path={`ecom/products/${r.id}/approve`} label="Approve" />
                            )}
                            {String(r.approval_status ?? '') === 'pending' && (
                                <Action path={`ecom/products/${r.id}/reject`} label="Reject" />
                            )}
                        </>
                    )}
                    {spec.path === 'ecom/returns' && (
                        <button type="button" className="btn-view" onClick={() => setViewingReturn(r)}>
                            <Eye size={13} /> View
                        </button>
                    )}
                    {spec.path === 'services/providers' && (
                        <button type="button" className="btn-view" onClick={() => setViewingProvider(r)}>
                            <Eye size={13} /> {r.kyc_status === 'pending' ? 'Review KYC' : 'View'}
                        </button>
                    )}
                    {spec.path === 'services/bookings' && (
                        <button type="button" className="btn-view" onClick={() => setViewingBooking(r)}>
                            <Eye size={13} /> View
                        </button>
                    )}
                    <RowActions
                        spec={spec}
                        row={r}
                        onEdit={
                            isEcomCats
                                ? (row => setCatModal({ specPath: 'ecom/categories', mode: 'edit', id: String(row.id) }))
                                : isServiceCats
                                    ? (row => setCatModal({ specPath: 'services/categories', mode: 'edit', id: String(row.id) }))
                                    : isCustomers
                                        ? (row => setCatModal({ specPath: 'customers', mode: 'edit', id: String(row.id) }))
                                        : undefined
                        }
                    />
                    {workflowActions(spec, r, q.data ?? {})}
                </>
            )
            : undefined;

    const addLabel =
        spec.path === 'ecom/products'
            ? 'product'
            : spec.path === 'services/catalog'
                ? 'service'
                : spec.path.includes('categories')
                    ? 'category'
                    : spec.path === 'ecom/coupons'
                        ? 'coupon'
                        : 'time slot';

    const toolbarActions = (spec.create || isEcomCats) ? (
        <div className="toolbar-actions">
            {isEcomCats ? (
                <>
                    <button
                        type="button"
                        className="primary"
                        onClick={() => setCatModal({ specPath: 'ecom/categories', mode: 'create' })}
                    >
                        <Plus size={16} /> Add category
                    </button>
                    <button
                        type="button"
                        className="secondary"
                        onClick={() => setCatModal({ specPath: 'ecom/subcategories', mode: 'create' })}
                    >
                        <Plus size={16} /> Add subcategory
                    </button>
                </>
            ) : isServiceCats ? (
                <button
                    type="button"
                    className="primary"
                    onClick={() => setCatModal({ specPath: 'services/categories', mode: 'create' })}
                >
                    <Plus size={16} /> Add category
                </button>
            ) : (
                spec.create && (
                    <Link className="primary" to={href(spec.create)}>
                        <Plus size={16} /> Add {addLabel}
                    </Link>
                )
            )}
        </div>
    ) : null;

    const modalSpec = catModal
        ? (catModal.specPath === 'customers' ? customerForm : forms.find(f => f.path === catModal.specPath))
        : undefined;

    return (
        <>
            <section className="panel">
                <div className={`panel-toolbar ${spec.filters ? '' : 'compact'}`}>
                    {spec.filters ? (
                        <Filters key={spec.path} spec={spec.filters} data={q.data} params={params} update={setParams} />
                    ) : (
                        <div className="toolbar-meta">
                            <strong>{spec.title}</strong>
                            <span className="count-pill">{list.length}</span>
                        </div>
                    )}
                    {toolbarActions}
                </div>
                {q.isPending ? (
                    <Loading />
                ) : q.isError ? (
                    <ErrorState error={q.error} retry={() => q.refetch()} />
                ) : (
                    <>
                        <Table
                            data={list}
                            columns={tableColumns}
                            actions={tableActions}
                            renderCell={isEcomCats ? ((r, c) => {
                                if (c.key === 'name') return <strong className="cat-name">{text(r.name)}</strong>;
                                if (c.key === 'subcategories') {
                                    return (
                                        <SubcategoryCell
                                            items={rows(r.subcategories)}
                                            onEditSub={id => setCatModal({ specPath: 'ecom/subcategories', mode: 'edit', id })}
                                        />
                                    );
                                }
                                if (c.key === 'product_count') return <span className="count-pill">{text(r[c.key])}</span>;
                                return <Value v={r[c.key]} kind={c.kind} colKey={c.key} />;
                            }) : (isProviders || isPartners) ? ((r, c) => {
                                if (c.key === 'name') {
                                    const img =
                                        typeof r.image === 'string' && r.image
                                            ? r.image
                                            : typeof r.profile_image === 'string' && r.profile_image
                                                ? r.profile_image
                                                : null;
                                    const displayName = text(r.name);
                                    return (
                                        <div className="order-item-cell">
                                            <ProviderAvatar
                                                src={img}
                                                name={displayName}
                                                onOpen={() => {
                                                    if (img) setLightbox({ images: [img], index: 0, title: `${displayName} — Profile photo` });
                                                }}
                                            />
                                            <strong className="cell-primary">{displayName}</strong>
                                        </div>
                                    );
                                }
                                if (c.key === 'partner_code') return <code className="code-badge">{text(r[c.key])}</code>;
                                if (c.kind) return <Value v={r[c.key]} kind={c.kind} colKey={c.key} />;
                                const t = text(r[c.key]);
                                return t === '—' ? <span className="muted">—</span> : <>{t}</>;
                            }) : isProducts ? ((r, c) => {
                                if (c.key === 'title') {
                                    const imgs = Array.isArray(r.images)
                                        ? r.images.filter((u): u is string => typeof u === 'string' && u.length > 0)
                                        : typeof r.image === 'string' && r.image
                                            ? [r.image]
                                            : [];
                                    const titleStr = text(r.title);
                                    const meta = [
                                        typeof r.brand === 'string' ? r.brand : '',
                                        typeof r.subcategory_name === 'string' ? r.subcategory_name : '',
                                        typeof r.unit === 'string' ? r.unit : '',
                                    ].filter(Boolean).join(' · ');
                                    return (
                                        <div className="order-item-cell">
                                            <ThumbStrip
                                                images={imgs.slice(0, 1)}
                                                alt={titleStr}
                                                onOpen={() => setLightbox({ images: imgs, index: 0, title: titleStr })}
                                            />
                                            <div className="product-title-meta">
                                                <div className="product-title-row">
                                                    <strong className="cell-primary">{titleStr}</strong>
                                                    {Boolean(r.is_featured) && (
                                                        <span className="featured-pill" title="Featured product"><Star size={10} /> Featured</span>
                                                    )}
                                                </div>
                                                {(meta || imgs.length > 1) && (
                                                    <span className="muted fine">
                                                        {meta}
                                                        {meta && imgs.length > 1 ? ' · ' : ''}
                                                        {imgs.length > 1 ? `${imgs.length} photos` : ''}
                                                    </span>
                                                )}
                                            </div>
                                        </div>
                                    );
                                }
                                if (c.key === 'sku') return <code className="code-badge">{text(r.sku)}</code>;
                                if (c.key === 'seller_name') {
                                    return (
                                        <div>
                                            <span className="svc-cat-badge">{text(r.seller_name)}</span>
                                            {String(r.approval_status ?? '') === 'rejected' && Boolean(r.rejection_reason) && (
                                                <div className="muted fine" title={text(r.rejection_reason)}>Rejected: {text(r.rejection_reason)}</div>
                                            )}
                                        </div>
                                    );
                                }
                                if (c.key === 'sale_price') {
                                    const sale = Number(r.sale_price ?? 0);
                                    const mrp = Number(r.mrp_price ?? 0);
                                    const hasDiscount = Number.isFinite(sale) && Number.isFinite(mrp) && mrp > sale && mrp > 0;
                                    const pct = Number(r.discount_percent ?? (hasDiscount ? Math.round(((mrp - sale) / mrp) * 100) : 0));
                                    return (
                                        <div className="price-cell">
                                            <span className="amount">{money(sale)}</span>
                                            {hasDiscount && (
                                                <span className="price-sub">
                                                    <span className="price-mrp">{money(mrp)}</span>
                                                    <span className="discount-badge">{pct}% off</span>
                                                </span>
                                            )}
                                        </div>
                                    );
                                }
                                if (c.key === 'stock_quantity') {
                                    const qty = Number(r.stock_quantity ?? 0);
                                    const cls = qty <= 0 ? 'stock-out' : qty <= 10 ? 'stock-low' : 'stock-ok';
                                    const hint = qty <= 0 ? 'Out of stock' : qty <= 10 ? 'Low' : 'In stock';
                                    return (
                                        <div className="stock-cell">
                                            <span className={`count-pill ${cls}`}>{text(qty)}</span>
                                            <span className="muted fine">{hint}</span>
                                        </div>
                                    );
                                }
                                if (c.kind) return <Value v={r[c.key]} kind={c.kind} colKey={c.key} />;
                                const t = text(r[c.key]);
                                return t === '—' ? <span className="muted">—</span> : <>{t}</>;
                            }) : isServices ? ((r, c) => {
                                if (c.key === 'title') {
                                    const imgs = Array.isArray(r.images)
                                        ? r.images.filter((u): u is string => typeof u === 'string' && u.length > 0)
                                        : typeof r.image === 'string' && r.image
                                            ? [r.image]
                                            : [];
                                    const titleStr = text(r.title);
                                    const meta = [
                                        typeof r.brand_name === 'string' ? r.brand_name : '',
                                        typeof r.locality === 'string' ? r.locality : '',
                                    ].filter(Boolean).join(' · ');
                                    return (
                                        <div className="order-item-cell">
                                            <ThumbStrip
                                                images={imgs.slice(0, 1)}
                                                alt={titleStr}
                                                onOpen={() => setLightbox({ images: imgs, index: 0, title: titleStr })}
                                            />
                                            <div className="product-title-meta">
                                                <strong className="cell-primary">{titleStr}</strong>
                                                {(meta || imgs.length > 1) && (
                                                    <span className="muted fine">
                                                        {meta}
                                                        {meta && imgs.length > 1 ? ' · ' : ''}
                                                        {imgs.length > 1 ? `${imgs.length} photos` : ''}
                                                    </span>
                                                )}
                                            </div>
                                        </div>
                                    );
                                }
                                if (c.kind) return <Value v={r[c.key]} kind={c.kind} colKey={c.key} />;
                                const t = text(r[c.key]);
                                return t === '—' ? <span className="muted">—</span> : <>{t}</>;
                            }) : isServiceCats ? ((r, c) => {
                                if (c.key === 'name') {
                                    const imgs = typeof r.image === 'string' && r.image ? [r.image] : [];
                                    const nameStr = text(r.name);
                                    return (
                                        <div className="order-item-cell">
                                            <ThumbStrip
                                                images={imgs}
                                                alt={nameStr}
                                                onOpen={() => {
                                                    if (imgs.length) setLightbox({ images: imgs, index: 0, title: nameStr });
                                                }}
                                            />
                                            <strong className="cell-primary">{nameStr}</strong>
                                        </div>
                                    );
                                }
                                if (c.key === 'service_count') return <span className="count-pill">{text(r[c.key])}</span>;
                                if (c.kind) return <Value v={r[c.key]} kind={c.kind} colKey={c.key} />;
                                const t = text(r[c.key]);
                                return t === '—' ? <span className="muted">—</span> : <>{t}</>;
                            }) : spec.path === 'services/time-slots' ? ((r, c) => {
                                if (c.key === 'start_time' || c.key === 'end_time') {
                                    const formatted = to12Hour(text(r[c.key]));
                                    return formatted || <span className="muted">—</span>;
                                }
                                if (c.kind) return <Value v={r[c.key]} kind={c.kind} colKey={c.key} />;
                                if (c.key === 'order') return <span className="count-pill">{text(r[c.key])}</span>;
                                if (c.key === 'label') return <strong className="cell-primary">{text(r[c.key])}</strong>;
                                const t = text(r[c.key]);
                                return t === '—' ? <span className="muted">—</span> : <>{t}</>;
                            }) : undefined}
                        />
                        <Pagination value={q.data[spec.key]} params={params} update={setParams} />
                        {spec.notice && <p className="panel-notice muted fine">{spec.notice}</p>}
                    </>
                )}
            </section>

            {catModal && modalSpec && (
                <FormModal spec={modalSpec} mode={catModal.mode} id={catModal.id} onClose={() => setCatModal(null)} />
            )}

            {viewingReturn && (
                <div className="modal-backdrop" role="dialog" aria-modal="true" onClick={() => setViewingReturn(null)}>
                    <div className="modal-card" onClick={e => e.stopPropagation()}>
                        <div className="detail-card-head">
                            <div className="detail-title-group">
                                <span className="code-badge">{text(viewingReturn.order_number)}</span>
                                <h2>Return request details</h2>
                            </div>
                            <button type="button" className="secondary" onClick={() => setViewingReturn(null)}>
                                <X size={15} /> Close
                            </button>
                        </div>
                        <div className="detail-body">
                            <Details
                                data={viewingReturn}
                                fields={[
                                    { key: 'customer', label: 'Customer' },
                                    { key: 'status', label: 'Status', kind: 'status' },
                                    { key: 'refund_amount', label: 'Refund amount', kind: 'money' },
                                    { key: 'created_at', label: 'Requested', kind: 'date' },
                                    { key: 'reason', label: 'Return reason', wide: true },
                                    { key: 'admin_notes', label: 'Admin notes', wide: true },
                                ]}
                            />
                            {rows(viewingReturn.items).length > 0 && (
                                <div className="return-items">
                                    <span className="return-items-label">Order items</span>
                                    <div className="return-items-list">
                                        {rows(viewingReturn.items).map((item, idx) => {
                                            const imgs = itemImages(item);
                                            return (
                                                <div key={String(item.id ?? idx)} className="return-item-row">
                                                    <ThumbStrip
                                                        images={imgs}
                                                        alt={text(item.product_title)}
                                                        onOpen={imgIdx => setLightbox({ images: imgs, index: imgIdx, title: text(item.product_title) })}
                                                    />
                                                    <div className="return-item-info">
                                                        <strong>{text(item.product_title)}</strong>
                                                        <span className="muted fine">Qty {text(item.quantity)} · {money(item.total_price)}</span>
                                                    </div>
                                                </div>
                                            );
                                        })}
                                    </div>
                                </div>
                            )}
                            {typeof viewingReturn.image === 'string' && viewingReturn.image ? (
                                <div className="return-attachment">
                                    <span className="muted fine">Attachment</span>
                                    <button
                                        type="button"
                                        className="thumb-btn"
                                        title="View full image"
                                        onClick={() => setLightbox({ images: [String(viewingReturn.image)], index: 0, title: `Return ${text(viewingReturn.order_number)}` })}
                                    >
                                        <img src={viewingReturn.image} alt="Return attachment" className="preview-image" />
                                    </button>
                                </div>
                            ) : null}
                        </div>
                        <div className="modal-footer">
                            <Link className="secondary" to={href(`ecom/orders/${viewingReturn.order_id}`)}>
                                View order
                            </Link>
                            {viewingReturn.status === 'REQUESTED' && (
                                <Action
                                    path={`ecom/returns/${viewingReturn.id}/approve`}
                                    label="Approve return"
                                    onDone={() => setViewingReturn(null)}
                                />
                            )}
                        </div>
                    </div>
                </div>
            )}

            {viewingProduct && (
                <ProductDetailModal
                    product={viewingProduct}
                    onClose={() => setViewingProduct(null)}
                    onOpenLightbox={(images, index, title) => setLightbox({ images, index, title })}
                />
            )}

            {viewingBooking && (
                <ServiceBookingModal
                    booking={viewingBooking}
                    data={q.data ?? {}}
                    onClose={() => setViewingBooking(null)}
                />
            )}

            {viewingProvider && (
                <ProviderKycModal
                    provider={viewingProvider}
                    onClose={() => setViewingProvider(null)}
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
        </>
    );
}
