import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Package, Pencil, Star, X } from 'lucide-react';
import { errorText, money, text, write, type Row } from '../api';
import { href, showToast } from '../lib/portal';
import { Details } from './Details';
import { Value } from './Table';

export function ProductDetailModal({
    product,
    onClose,
    onOpenLightbox,
}: {
    product: Row;
    onClose: () => void;
    onOpenLightbox: (images: string[], index: number, title: string) => void;
}) {
    const qc = useQueryClient();
    const imgs = Array.isArray(product.images)
        ? product.images.filter((u): u is string => typeof u === 'string' && u.length > 0)
        : typeof product.image === 'string' && product.image
            ? [product.image]
            : [];
    const [stock, setStock] = useState(String(product.stock_quantity ?? '0'));
    const [brokenImgs, setBrokenImgs] = useState<Record<string, boolean>>({});

    const stockMutation = useMutation({
        mutationFn: () => {
            const body = new FormData();
            body.set('stock_quantity', String(Math.max(0, Number.parseInt(stock || '0', 10) || 0)));
            return write(`ecom/products/${product.id}/stock/`, body);
        },
        onSuccess: async res => {
            if (res?.message) showToast(res.message);
            await qc.invalidateQueries({ queryKey: ['admin'] });
            onClose();
        },
    });

    const sale = Number(product.sale_price ?? 0);
    const mrp = Number(product.mrp_price ?? 0);
    const hasDiscount = Number.isFinite(sale) && Number.isFinite(mrp) && mrp > sale && mrp > 0;
    const discountPct = Number(product.discount_percent ?? (hasDiscount ? Math.round(((mrp - sale) / mrp) * 100) : 0));

    const detailsData: Row = {
        ...product,
        mrp_display: mrp > 0 ? money(mrp) : '—',
        sale_display: money(sale),
        discount_display: hasDiscount ? `${discountPct}% off (save ${money(mrp - sale)})` : '—',
        featured_label: product.is_featured ? 'Yes (Featured)' : 'No',
    };

    const metaParts = [
        typeof product.brand === 'string' ? product.brand : '',
        typeof product.category_name === 'string' ? product.category_name : '',
        typeof product.subcategory_name === 'string' ? product.subcategory_name : '',
        typeof product.unit === 'string' ? product.unit : '',
    ].filter(Boolean);

    const visibleImgs = imgs.filter(src => !brokenImgs[src]);

    return (
        <div className="modal-backdrop" role="dialog" aria-modal="true" onClick={onClose}>
            <div className="modal-card modal-card-wide" onClick={e => e.stopPropagation()}>
                <div className="detail-card-head">
                    <div className="detail-title-group">
                        {typeof product.sku === 'string' && product.sku && (
                            <span className="code-badge">{product.sku}</span>
                        )}
                        <h2>{text(product.title)}</h2>
                        <Value v={product.status} kind="status" colKey="status" />
                        {Boolean(product.is_featured) && (
                            <span className="featured-pill"><Star size={11} /> Featured</span>
                        )}
                    </div>
                    <button type="button" className="secondary" onClick={onClose}>
                        <X size={15} /> Close
                    </button>
                </div>

                <div className="detail-body modal-scroll-body">
                    <div className="product-modal-hero">
                        {visibleImgs.length > 0 ? (
                            <div className="product-modal-gallery">
                                <button
                                    type="button"
                                    className="thumb-btn"
                                    title="Preview product image full screen"
                                    onClick={() => onOpenLightbox(visibleImgs, 0, text(product.title))}
                                >
                                    <img
                                        src={visibleImgs[0]}
                                        alt={text(product.title)}
                                        className="product-hero-thumb"
                                        onError={() => setBrokenImgs(prev => ({ ...prev, [visibleImgs[0]]: true }))}
                                    />
                                </button>
                                {visibleImgs.length > 1 && (
                                    <div className="product-gallery-strip">
                                        {visibleImgs.slice(1).map((src, i) => (
                                            <button
                                                key={`${src}-${i}`}
                                                type="button"
                                                className="thumb-btn"
                                                title="Open image in lightbox"
                                                onClick={() => onOpenLightbox(visibleImgs, i + 1, text(product.title))}
                                            >
                                                <img
                                                    src={src}
                                                    alt={`${text(product.title)} view ${i + 2}`}
                                                    className="order-thumb"
                                                    onError={() => setBrokenImgs(prev => ({ ...prev, [src]: true }))}
                                                />
                                            </button>
                                        ))}
                                    </div>
                                )}
                            </div>
                        ) : (
                            <div className="provider-photo-empty" aria-hidden="true">
                                <Package size={26} />
                            </div>
                        )}

                        <div className="provider-banner-meta">
                            <div className="price-cell price-cell-lg">
                                <span className="amount amount-highlight">{money(sale)}</span>
                                {hasDiscount && <span className="price-mrp">{money(mrp)}</span>}
                                {hasDiscount && <span className="discount-badge">{discountPct}% OFF</span>}
                            </div>
                            {metaParts.length > 0 && (
                                <span className="muted fine">{metaParts.join(' · ')}</span>
                            )}
                            <span className="muted fine">
                                {visibleImgs.length > 0
                                    ? `${visibleImgs.length} image${visibleImgs.length === 1 ? '' : 's'} · click thumbnail to zoom`
                                    : 'No product images uploaded yet'}
                            </span>
                        </div>
                    </div>

                    <Details
                        data={detailsData}
                        fields={[
                            { key: 'sku', label: 'SKU' },
                            { key: 'brand', label: 'Brand' },
                            { key: 'unit', label: 'Unit / Pack' },
                            { key: 'category_name', label: 'Category' },
                            { key: 'subcategory_name', label: 'Subcategory' },
                            { key: 'discount_display', label: 'Pricing & Savings' },
                            { key: 'stock_quantity', label: 'Current stock' },
                            { key: 'featured_label', label: 'Featured' },
                            { key: 'updated_at', label: 'Last updated', kind: 'date' },
                            { key: 'description', label: 'Description', wide: true },
                        ]}
                    />

                    <form
                        className="product-quick-stock"
                        onSubmit={e => {
                            e.preventDefault();
                            stockMutation.mutate();
                        }}
                    >
                        <label className="product-quick-stock-label">
                            <span>Quick stock update</span>
                            <input
                                type="number"
                                min="0"
                                step="1"
                                required
                                value={stock}
                                onChange={e => setStock(e.target.value)}
                            />
                        </label>
                        <button className="primary" disabled={stockMutation.isPending}>
                            {stockMutation.isPending ? 'Updating…' : 'Update stock'}
                        </button>
                        {stockMutation.isError && (
                            <span role="alert" className="small-error">{errorText(stockMutation.error)}</span>
                        )}
                    </form>
                </div>

                <div className="modal-footer">
                    <button type="button" className="secondary" onClick={onClose}>Close</button>
                    <Link className="primary" to={href(`ecom/products/${product.id}/edit`)} onClick={onClose}>
                        <Pencil size={14} /> Edit product
                    </Link>
                </div>
            </div>
        </div>
    );
}
