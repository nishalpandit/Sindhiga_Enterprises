import { useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import {
    ArrowLeft,
    BatteryCharging,
    Cable,
    Check,
    Fan,
    Lightbulb,
    Minus,
    Package,
    Plus,
    Sparkles,
    Star,
    ToggleRight,
    Trash2,
    Upload,
    Wrench,
    Zap,
} from 'lucide-react';
import { obj, rows, text, write, type Data, type Row } from '../api';
import { href, showToast, titleCase, useData } from '../lib/portal';
import { ErrorState, Loading } from '../components/Feedback';

const UNIT_OPTIONS = ['1 Unit', 'Piece', 'Box', 'Pack', 'Set', 'Meter', 'Coil', 'Roll', 'Pair'];
const STOCK_PRESETS = ['10', '25', '50', '100', '250'];
const STATUS_OPTIONS = [
    { value: 'active', label: 'Active' },
    { value: 'draft', label: 'Draft' },
    { value: 'out_of_stock', label: 'Out of Stock' },
];

function productCategoryIcon(name: string) {
    const n = name.toLowerCase();
    if (n.includes('wire') || n.includes('cable')) return <Cable size={18} />;
    if (n.includes('light') || n.includes('bulb') || n.includes('led')) return <Lightbulb size={18} />;
    if (n.includes('switch') || n.includes('socket')) return <ToggleRight size={18} />;
    if (n.includes('fan') || n.includes('appliance') || n.includes('heater')) return <Fan size={18} />;
    if (n.includes('inverter') || n.includes('battery')) return <BatteryCharging size={18} />;
    if (n.includes('tool') || n.includes('hardware')) return <Wrench size={18} />;
    if (n.includes('electr')) return <Zap size={18} />;
    return <Package size={18} />;
}

function suggestProductDescription(title: string, categoryName: string) {
    const t = title.trim();
    const cat = categoryName.trim();
    if (t) {
        return `${t}${cat ? ` (${cat})` : ''} — high-grade, ISI-marked electrical product built for reliable performance, safety, and long-lasting residential or commercial use.`;
    }
    return `High-grade ${cat || 'electrical'} product built for safe, reliable performance and everyday durability.`;
}

export function ProductFormPage({ mode }: { mode: 'create' | 'edit' }) {
    const { id } = useParams();
    const path = `ecom/products/${mode === 'edit' ? `${id}/edit` : 'create'}`;
    const q = useData(path);

    if (q.isPending) return <Loading />;
    if (q.isError) return <ErrorState error={q.error} retry={() => q.refetch()} />;

    return <ProductFormBody key={path} mode={mode} path={path} data={q.data} />;
}

function ProductFormBody({ mode, path, data }: { mode: 'create' | 'edit'; path: string; data: Data }) {
    const nav = useNavigate();
    const qc = useQueryClient();
    const fileInputRef = useRef<HTMLInputElement>(null);
    const record = obj(data.product);
    const categories = rows(data.categories);
    const subcategories = rows(data.subcategories);

    const [title, setTitle] = useState(text(record.title) === '—' ? '' : text(record.title));
    const [brand, setBrand] = useState(text(record.brand) === '—' ? '' : text(record.brand));
    const [sku, setSku] = useState(text(record.sku) === '—' ? '' : text(record.sku));
    const [categoryId, setCategoryId] = useState(String(record.category_id ?? ''));
    const [subcategoryId, setSubcategoryId] = useState(String(record.subcategory_id ?? ''));
    const [description, setDescription] = useState(String(record.description ?? ''));
    const [salePrice, setSalePrice] = useState(record.sale_price != null ? String(record.sale_price) : '');
    const [mrpPrice, setMrpPrice] = useState(record.mrp_price != null ? String(record.mrp_price) : '');
    const [stockQty, setStockQty] = useState(record.stock_quantity != null ? String(record.stock_quantity) : '10');
    const [unit, setUnit] = useState(String(record.unit ?? '1 Unit') || '1 Unit');
    const [status, setStatus] = useState(String(record.status ?? 'active') || 'active');
    const [isFeatured, setIsFeatured] = useState(Boolean(record.is_featured));

    // Existing & new photos (max 8)
    const initialGallery = rows(record.gallery_images);
    const initialCover =
        typeof record.image === 'string' && record.image && !initialGallery.some(g => String(g.url) === record.image)
            ? record.image
            : null;
    const [keepCover, setKeepCover] = useState<string | null>(initialCover);
    const [removedCover, setRemovedCover] = useState(false);
    const [existingGallery, setExistingGallery] = useState<Row[]>(initialGallery);
    const [removedGalleryIds, setRemovedGalleryIds] = useState<string[]>([]);
    const [newFiles, setNewFiles] = useState<Array<{ file: File; preview: string }>>([]);
    const [dragging, setDragging] = useState(false);

    const mutation = useMutation({
        mutationFn: (body: FormData) => write(`${path}/`, body),
        onSuccess: async res => {
            if (res?.message) showToast(res.message);
            await qc.invalidateQueries({ queryKey: ['admin'] });
            nav(href('ecom/products'));
        },
    });

    const totalPhotos = (keepCover ? 1 : 0) + existingGallery.length + newFiles.length;

    const addFiles = (files: FileList | null) => {
        if (!files || files.length === 0) return;
        const remaining = Math.max(0, 8 - totalPhotos);
        if (remaining === 0) {
            showToast('Maximum 8 images allowed per product.');
            return;
        }
        const picked = Array.from(files).slice(0, remaining).map(file => ({
            file,
            preview: URL.createObjectURL(file),
        }));
        setNewFiles(prev => [...prev, ...picked]);
    };

    const removeNewFile = (idx: number) => {
        setNewFiles(prev => {
            const target = prev[idx];
            if (target) URL.revokeObjectURL(target.preview);
            return prev.filter((_, i) => i !== idx);
        });
    };

    const visibleSubs = subcategories.filter(s => !categoryId || String(s.category_id) === categoryId);
    const selectedCategory = categories.find(c => String(c.id) === categoryId);

    const saleNum = Number.parseFloat(salePrice);
    const mrpNum = Number.parseFloat(mrpPrice);
    const invalidMrp = Number.isFinite(saleNum) && Number.isFinite(mrpNum) && mrpNum > 0 && mrpNum < saleNum;
    const discountPct =
        Number.isFinite(saleNum) && Number.isFinite(mrpNum) && mrpNum > saleNum && mrpNum > 0
            ? Math.round(((mrpNum - saleNum) / mrpNum) * 100)
            : 0;

    const unitChips = UNIT_OPTIONS.includes(unit) ? UNIT_OPTIONS : [unit, ...UNIT_OPTIONS];
    const isReady = title.trim().length > 0 && categoryId.length > 0 && salePrice.trim().length > 0 && stockQty.trim().length > 0 && !invalidMrp;

    const stepStock = (delta: number) => {
        const cur = Number.parseInt(stockQty || '0', 10) || 0;
        setStockQty(String(Math.max(0, cur + delta)));
    };

    const submitProduct = (overrideStatus?: string) => {
        if (!title.trim()) {
            showToast('Product title is required.');
            return;
        }
        if (!categoryId) {
            showToast('Please select a category.');
            return;
        }
        if (!salePrice.trim() || Number.isNaN(saleNum) || saleNum < 0) {
            showToast('Enter a valid selling price.');
            return;
        }
        if (invalidMrp) {
            showToast('MRP must be greater than or equal to selling price.');
            return;
        }
        if (stockQty.trim() === '' || Number.isNaN(Number(stockQty)) || Number(stockQty) < 0) {
            showToast('Enter a valid stock quantity.');
            return;
        }

        const fd = new FormData();
        fd.append('title', title.trim());
        fd.append('brand', brand.trim());
        if (sku.trim()) fd.append('sku', sku.trim().toUpperCase());
        fd.append('category', categoryId);
        if (subcategoryId) fd.append('subcategory', subcategoryId);
        fd.append('price', salePrice.trim());
        if (mrpPrice.trim()) fd.append('mrp', mrpPrice.trim());
        fd.append('stock_quantity', stockQty.trim());
        fd.append('unit', unit);
        fd.append('status', overrideStatus ?? status);
        fd.append('description', description.trim());
        if (isFeatured) fd.append('is_featured', 'on');
        if (removedCover) fd.append('remove_main_image', '1');
        removedGalleryIds.forEach(gid => fd.append('remove_gallery_ids', gid));

        if (!keepCover && newFiles.length > 0) {
            fd.append('main_image', newFiles[0].file);
            newFiles.slice(1).forEach(item => fd.append('gallery_images', item.file));
        } else {
            newFiles.forEach(item => fd.append('gallery_images', item.file));
        }
        mutation.mutate(fd);
    };

    return (
        <div className="svc-form-page">
            <div className="svc-page-head">
                <div className="svc-page-title-row">
                    <Link className="secondary svc-back-btn" to={href('ecom/products')}>
                        <ArrowLeft size={15} /> Back to Products
                    </Link>
                    {/* <div>
                        <div className="svc-title-badge-row">
                            <h2>{mode === 'edit' ? 'Edit Product' : 'Add New Product'}</h2>
                            <span className="svc-fast-pill"><Zap size={12} /> Fast &amp; Easy · &lt; 1 min</span>
                        </div>
                        <p className="muted fine">List your electrical goods quickly by selecting a category and uploading images.</p>
                    </div> */}
                </div>
            </div>

            <div className="svc-two-col">
                {/* Left Column: 1. Product Information + 2. Pricing & Stock */}
                <div className="svc-right-col">
                    <section className="panel svc-card">
                        <h3 className="svc-card-title">1. Product Information</h3>

                        <div className="svc-field">
                            <label className="field-label">Product Title <span className="required">*</span></label>
                            <input
                                type="text"
                                placeholder="e.g. Havells 1.5 Sq.mm Flame Retardant Wire (90m, Red)"
                                value={title}
                                onChange={e => setTitle(e.target.value)}
                            />
                            <span className="muted fine">Include model, capacity, and key specifications</span>
                        </div>

                        <div className="prod-meta-row">
                            <div className="svc-field">
                                <label className="field-label">Brand</label>
                                <input
                                    type="text"
                                    placeholder="e.g. Havells, Finolex (default: Elec Mart)"
                                    value={brand}
                                    onChange={e => setBrand(e.target.value)}
                                />
                            </div>
                            <div className="svc-field">
                                <label className="field-label">SKU</label>
                                <input
                                    type="text"
                                    placeholder="Auto-generated if blank (e.g. HAV-WIR-4A9)"
                                    value={sku}
                                    onChange={e => setSku(e.target.value.toUpperCase())}
                                />
                            </div>
                        </div>

                        <div className="svc-field">
                            <label className="field-label">
                                Choose Category <span className="required">*</span>
                                <span className="muted fine">(Click to select - no dropdown)</span>
                            </label>
                            <div className="svc-cat-grid">
                                {categories.map(c => {
                                    const cid = String(c.id);
                                    const cname = String(c.name ?? '');
                                    const active = categoryId === cid;
                                    return (
                                        <button
                                            key={cid}
                                            type="button"
                                            className={`svc-cat-card ${active ? 'active' : ''}`}
                                            onClick={() => {
                                                setCategoryId(cid);
                                                const stillValid = subcategories.some(
                                                    s => String(s.id) === subcategoryId && String(s.category_id) === cid,
                                                );
                                                if (!stillValid) setSubcategoryId('');
                                            }}
                                        >
                                            <span className="svc-cat-icon">{productCategoryIcon(cname)}</span>
                                            <span className="svc-cat-name">{titleCase(cname)}</span>
                                            {active && <span className="svc-cat-check"><Check size={12} /></span>}
                                        </button>
                                    );
                                })}
                            </div>
                        </div>

                        {visibleSubs.length > 0 && (
                            <div className="svc-field">
                                <label className="field-label">Subcategory <span className="muted fine">(Quick tags)</span></label>
                                <div className="svc-preset-pills">
                                    {visibleSubs.map(sub => {
                                        const sid = String(sub.id);
                                        return (
                                            <button
                                                key={sid}
                                                type="button"
                                                className={`chip-btn ${subcategoryId === sid ? 'active' : ''}`}
                                                onClick={() => setSubcategoryId(prev => (prev === sid ? '' : sid))}
                                            >
                                                {titleCase(String(sub.name ?? ''))}
                                            </button>
                                        );
                                    })}
                                </div>
                            </div>
                        )}

                        <div className="svc-field">
                            <div className="svc-desc-head">
                                <label className="field-label">Description</label>
                            
                            </div>
                            <textarea
                                rows={3}
                                placeholder="Describe key specifications, wattage, warranty, or pack contents..."
                                value={description}
                                onChange={e => setDescription(e.target.value)}
                            />
                        </div>
                    </section>

                    <section className="panel svc-card">
                        <h3 className="svc-card-title">2. Pricing &amp; Stock</h3>

                        <div className="prod-pricing-row">
                            <div className="svc-field">
                                <div className="prod-label-row">
                                    <label className="field-label">Selling Price (₹) <span className="required">*</span></label>
                                </div>
                                <div className="svc-price-input-wrap">
                                    <span className="svc-rupee-prefix">₹</span>
                                    <input
                                        type="number"
                                        min="0"
                                        step="0.01"
                                        placeholder="e.g. 1499"
                                        value={salePrice}
                                        onChange={e => setSalePrice(e.target.value)}
                                    />
                                </div>
                            </div>

                            <div className="svc-field">
                                <div className="prod-label-row">
                                    <label className="field-label">MRP (₹)</label>
                                    {discountPct > 0 && <span className="prod-discount-pill">{discountPct}% Off</span>}
                                </div>
                                <div className="svc-price-input-wrap">
                                    <span className="svc-rupee-prefix">₹</span>
                                    <input
                                        type="number"
                                        min="0"
                                        step="0.01"
                                        placeholder="e.g. 1999"
                                        value={mrpPrice}
                                        onChange={e => setMrpPrice(e.target.value)}
                                    />
                                </div>
                                {invalidMrp && <span className="small-error">MRP must be &gt;= Selling Price</span>}
                            </div>

                            <div className="svc-field">
                                <div className="prod-label-row">
                                    <label className="field-label">Stock Quantity <span className="required">*</span></label>
                                </div>
                                <div className="prod-stepper">
                                    <input
                                        type="number"
                                        min="0"
                                        step="1"
                                        value={stockQty}
                                        onChange={e => setStockQty(e.target.value)}
                                    />
                                    <button type="button" onClick={() => stepStock(-1)} title="Decrease"><Minus size={13} /></button>
                                    <button type="button" onClick={() => stepStock(1)} title="Increase"><Plus size={13} /></button>
                                </div>
                                <div className="svc-preset-pills">
                                    {STOCK_PRESETS.map(qty => (
                                        <button
                                            key={qty}
                                            type="button"
                                            className={`chip-btn ${stockQty === qty ? 'active' : ''}`}
                                            onClick={() => setStockQty(qty)}
                                        >
                                            {qty}
                                        </button>
                                    ))}
                                </div>
                            </div>
                        </div>

                        <div className="svc-field">
                            <label className="field-label">Product Unit</label>
                            <div className="svc-preset-pills">
                                {unitChips.map(u => (
                                    <button
                                        key={u}
                                        type="button"
                                        className={`chip-btn ${unit === u ? 'active' : ''}`}
                                        onClick={() => setUnit(u)}
                                    >
                                        {u}
                                    </button>
                                ))}
                            </div>
                        </div>
                    </section>
                </div>

                {/* Right Column: 3. Product Images + 4. Status & Visibility */}
                <div className="svc-right-col">
                    <section className="panel svc-card">
                        <h3 className="svc-card-title">3. Product Images (Click &amp; Upload)</h3>

                        <div
                            className={`svc-dropzone ${dragging ? 'dragging' : ''}`}
                            onClick={() => fileInputRef.current?.click()}
                            onDragOver={e => {
                                e.preventDefault();
                                setDragging(true);
                            }}
                            onDragLeave={() => setDragging(false)}
                            onDrop={e => {
                                e.preventDefault();
                                setDragging(false);
                                addFiles(e.dataTransfer.files);
                            }}
                        >
                            <input
                                ref={fileInputRef}
                                type="file"
                                accept="image/*"
                                multiple
                                hidden
                                onChange={e => {
                                    addFiles(e.target.files);
                                    e.target.value = '';
                                }}
                            />
                            <Upload size={22} />
                            <strong>Click to Upload or Drag &amp; Drop Photos</strong>
                            <span className="muted fine">Add up to 8 photos · JPG, PNG up to 5MB · First image is cover</span>
                        </div>

                        <div className="svc-photo-grid">
                            {keepCover && (
                                <div className="svc-photo-tile">
                                    <span className="svc-cover-badge">★ Main Image</span>
                                    <img src={keepCover} alt="Main product" />
                                    <button
                                        type="button"
                                        className="svc-photo-del"
                                        title="Remove image"
                                        onClick={() => {
                                            setKeepCover(null);
                                            setRemovedCover(true);
                                        }}
                                    >
                                        <Trash2 size={13} />
                                    </button>
                                </div>
                            )}
                            {existingGallery.map((g, i) => {
                                const gid = String(g.id);
                                const isCover = !keepCover && i === 0;
                                return (
                                    <div key={gid} className="svc-photo-tile">
                                        {isCover && <span className="svc-cover-badge">★ Main Image</span>}
                                        <img src={String(g.url)} alt="Product gallery" />
                                        <button
                                            type="button"
                                            className="svc-photo-del"
                                            title="Remove image"
                                            onClick={() => {
                                                setExistingGallery(prev => prev.filter(x => String(x.id) !== gid));
                                                setRemovedGalleryIds(prev => [...prev, gid]);
                                            }}
                                        >
                                            <Trash2 size={13} />
                                        </button>
                                    </div>
                                );
                            })}
                            {newFiles.map((item, i) => {
                                const isCover = !keepCover && existingGallery.length === 0 && i === 0;
                                return (
                                    <div key={`${item.preview}-${i}`} className="svc-photo-tile">
                                        {isCover && <span className="svc-cover-badge">★ Main Image</span>}
                                        <img src={item.preview} alt="Preview" />
                                        <button
                                            type="button"
                                            className="svc-photo-del"
                                            title="Remove image"
                                            onClick={() => removeNewFile(i)}
                                        >
                                            <Trash2 size={13} />
                                        </button>
                                    </div>
                                );
                            })}
                            {totalPhotos < 8 && (
                                <button
                                    type="button"
                                    className="svc-photo-add"
                                    onClick={() => fileInputRef.current?.click()}
                                >
                                    <Plus size={18} />
                                    <span>Add Photo</span>
                                </button>
                            )}
                        </div>
                    </section>

                    <section className="panel svc-card">
                        <h3 className="svc-card-title">4. Status &amp; Visibility</h3>

                        <div className="svc-field">
                            <label className="field-label">Publication Status</label>
                            <div className="prod-status-seg">
                                {STATUS_OPTIONS.map(opt => (
                                    <button
                                        key={opt.value}
                                        type="button"
                                        className={`prod-status-btn ${status === opt.value ? 'active' : ''}`}
                                        onClick={() => setStatus(opt.value)}
                                    >
                                        {opt.label}
                                    </button>
                                ))}
                            </div>
                        </div>

                        <label className="prod-toggle-row">
                            <input
                                type="checkbox"
                                checked={isFeatured}
                                onChange={e => setIsFeatured(e.target.checked)}
                            />
                            <span className="prod-toggle-track" aria-hidden="true" />
                            <div>
                                <div className="prod-toggle-title">
                                    <Star size={14} className="prod-star" /> Feature this product on homepage
                                </div>
                                <div className="muted fine">Promotes this item to top recommended products carousel</div>
                            </div>
                        </label>
                    </section>
                </div>
            </div>

            {mutation.isError && <ErrorState error={mutation.error} />}

            <div className="panel svc-bottom-bar">
                <span className={`svc-ready-text ${isReady ? 'ready' : 'muted'}`}>
                    {isReady ? 'All required fields filled · SKU auto-generated' : 'Fill required fields (*): Title, Category, Selling Price, Stock'}
                </span>
                <div className="svc-bottom-actions">
                    <Link className="secondary" to={href('ecom/products')}>Cancel</Link>
                    <button
                        type="button"
                        className="secondary"
                        disabled={mutation.isPending}
                        onClick={() => submitProduct('draft')}
                    >
                        Save as Draft
                    </button>
                    <button
                        type="button"
                        className="primary"
                        disabled={mutation.isPending}
                        onClick={() => submitProduct()}
                    >
                        <Check size={15} />
                        {mutation.isPending ? 'Saving…' : mode === 'edit' ? 'Save Product Changes' : 'Add Product to Inventory'}
                    </button>
                </div>
            </div>
        </div>
    );
}
