import { useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import {
    ArrowLeft,
    BatteryCharging,
    Check,
    Clock,
    Droplets,
    Lightbulb,
    Plus,
    Snowflake,
    Sparkles,
    Trash2,
    Upload,
    Wrench,
    X,
    Zap,
} from 'lucide-react';
import { obj, rows, text, write, type Data, type Row } from '../api';
import { href, showToast, titleCase, useData } from '../lib/portal';
import { ErrorState, Loading } from '../components/Feedback';
import { SafeImage } from '../components/SafeImage';

const PRICE_PRESETS = ['299', '499', '799', '999', '1299', '1499', '1999'];
const DURATION_OPTIONS = ['30 mins', '45 mins', '60 mins', '90 mins', '120 mins', '2-3 hours'];
const STATUS_OPTIONS: Array<{ value: string; label: string; hint: string }> = [
    { value: 'active', label: 'Active', hint: 'Active services are immediately visible on the booking platform.' },
    { value: 'paused', label: 'Paused', hint: 'Paused services stay in your catalog but are hidden from new bookings.' },
    { value: 'draft', label: 'Draft', hint: 'Drafts are saved privately until you are ready to publish.' },
];

function categoryIcon(name: string) {
    const n = name.toLowerCase();
    if (n.includes('ac') || n.includes('cool') || n.includes('appliance')) return <Snowflake size={18} />;
    if (n.includes('light') || n.includes('fan')) return <Lightbulb size={18} />;
    if (n.includes('inverter') || n.includes('battery')) return <BatteryCharging size={18} />;
    if (n.includes('plumb') || n.includes('pipe') || n.includes('tap')) return <Droplets size={18} />;
    if (n.includes('electr') || n.includes('wire') || n.includes('switch')) return <Zap size={18} />;
    return <Wrench size={18} />;
}

function toStringList(raw: unknown): string[] {
    if (Array.isArray(raw)) return raw.map(x => String(x).trim()).filter(Boolean);
    if (typeof raw === 'string' && raw.trim()) {
        return raw.split(/[\n,]+/).map(x => x.trim()).filter(Boolean);
    }
    return [];
}

function suggestDetails(title: string, categoryName: string) {
    const t = `${title} ${categoryName}`.toLowerCase();
    if (t.includes('ac') || t.includes('cool')) {
        return {
            desc: 'Full deep foam jet cleaning for indoor and outdoor AC units. Includes filter washing, coil inspection, drain pipe flushing, and post-service cooling check.',
            inc: ['Foam jet wash', 'Filter & coil wash', 'Drain flush & cooling check'],
            exc: ['Gas refill', 'Replacement spare parts'],
        };
    }
    if (t.includes('inverter') || t.includes('battery')) {
        return {
            desc: 'Complete inverter and battery installation with neat terminal wiring, earthing check, and backup load testing.',
            inc: ['Inverter-battery setup', 'Load & backup test', 'Safety check'],
            exc: ['Inverter & battery unit', 'Heavy external cabling'],
        };
    }
    if (t.includes('plumb') || t.includes('pipe') || t.includes('tap') || t.includes('sink')) {
        return {
            desc: 'Professional plumbing inspection and leak repair for taps, angle valves, sinks, and minor pipe joints.',
            inc: ['Leak diagnosis', 'Valve / tap fitting', 'Pressure check'],
            exc: ['New sanitary fittings', 'Concealed wall breaking'],
        };
    }
    if (t.includes('light') || t.includes('chandelier') || t.includes('fan')) {
        return {
            desc: 'Safe mounting, wiring connection, and alignment check for ceiling fans, chandeliers, and LED panel lights.',
            inc: ['Secure mounting', 'Wiring connection', 'Operational test'],
            exc: ['Light fixture / fan unit', 'Extra conduit wiring'],
        };
    }
    return {
        desc: `Doorstep ${title.trim() || categoryName || 'electrical'} service by a verified technician with thorough inspection, safe execution, and post-work testing.`,
        inc: ['Safety inspection', 'Standard tool service', 'Post-work testing'],
        exc: ['Spare parts & consumables'],
    };
}

export function ServiceFormPage({ mode }: { mode: 'create' | 'edit' }) {
    const { id } = useParams();
    const path = `services/catalog/${mode === 'edit' ? `${id}/edit` : 'create'}`;
    const q = useData(path);

    if (q.isPending) return <Loading />;
    if (q.isError) return <ErrorState error={q.error} retry={() => q.refetch()} />;

    return <ServiceFormBody key={path} mode={mode} path={path} data={q.data} />;
}

function ServiceFormBody({ mode, path, data }: { mode: 'create' | 'edit'; path: string; data: Data }) {
    const nav = useNavigate();
    const qc = useQueryClient();
    const fileInputRef = useRef<HTMLInputElement>(null);
    const record = obj(data.service);
    const categories = rows(data.categories);
    const providers = rows(data.providers);

    const [title, setTitle] = useState(text(record.title) === '—' ? '' : text(record.title));
    const [categoryId, setCategoryId] = useState(String(record.category_id ?? ''));
    const [basePrice, setBasePrice] = useState(record.base_price != null ? String(record.base_price) : '');
    const [duration, setDuration] = useState(String(record.duration ?? '45 mins') || '45 mins');
    const [description, setDescription] = useState(String(record.description ?? ''));
    const [status, setStatus] = useState(String(record.status ?? 'active') || 'active');
    const [vendorId, setVendorId] = useState(String(record.vendor_id ?? ''));

    const [inclusions, setInclusions] = useState<string[]>(() => toStringList(record.inclusions));
    const [exclusions, setExclusions] = useState<string[]>(() => toStringList(record.exclusions));
    const [incDraft, setIncDraft] = useState('');
    const [excDraft, setExcDraft] = useState('');
    const [showIncInput, setShowIncInput] = useState(false);
    const [showExcInput, setShowExcInput] = useState(false);

    // Existing & new photos (max 6)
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
            nav(href('services/catalog'));
        },
    });

    const totalPhotos = (keepCover ? 1 : 0) + existingGallery.length + newFiles.length;

    const addFiles = (files: FileList | null) => {
        if (!files || files.length === 0) return;
        const remaining = Math.max(0, 6 - totalPhotos);
        if (remaining === 0) {
            showToast('Maximum 6 photos allowed per service.');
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

    const selectedCategory = categories.find(c => String(c.id) === categoryId);
    const isReady = title.trim().length > 0 && categoryId.length > 0 && basePrice.trim().length > 0;
    const durationChips = DURATION_OPTIONS.includes(duration) ? DURATION_OPTIONS : [duration, ...DURATION_OPTIONS];

    const submitService = (overrideStatus?: string) => {
        if (!title.trim()) {
            showToast('Service title is required.');
            return;
        }
        if (!categoryId) {
            showToast('Please select a category.');
            return;
        }
        if (!basePrice.trim() || Number.isNaN(Number(basePrice)) || Number(basePrice) < 0) {
            showToast('Enter a valid base price.');
            return;
        }
        const fd = new FormData();
        fd.append('title', title.trim());
        fd.append('category', categoryId);
        fd.append('base_price', basePrice.trim());
        fd.append('duration', duration);
        fd.append('description', description.trim());
        fd.append('status', overrideStatus ?? status);
        fd.append('vendor', vendorId);
        fd.append('delivery_mode', 'home');
        fd.append('gender', 'all');
        fd.append('service_radius_km', '10');
        fd.append('inclusions', JSON.stringify(inclusions));
        fd.append('exclusions', JSON.stringify(exclusions));
        if (removedCover) fd.append('remove_main_image', '1');
        removedGalleryIds.forEach(gid => fd.append('remove_gallery_ids', gid));
        newFiles.forEach(item => fd.append('gallery_images', item.file));
        mutation.mutate(fd);
    };

    const statusMeta = STATUS_OPTIONS.find(s => s.value === status) ?? STATUS_OPTIONS[0];

    return (
        <div className="svc-form-page">
            <div className="svc-page-head">
                <div className="svc-page-title-row">
                    <Link className="secondary svc-back-btn" to={href('services/catalog')}>
                        <ArrowLeft size={15} /> Back to Listings
                    </Link>
                    <div>
                        <div className="svc-title-badge-row">
                            <h2>{mode === 'edit' ? 'Edit Service' : 'Create New Service'}</h2>
                            <span className="svc-fast-pill"><Zap size={12} /> Fast &amp; Simple</span>
                        </div>
                        <p className="muted fine">Fill in the basics, upload photos, and publish your service instantly.</p>
                    </div>
                </div>
            </div>

            <div className="svc-two-col">
                {/* Left Column: 1. Service Basics */}
                <section className="panel svc-card">
                    <h3 className="svc-card-title">1. Service Basics</h3>

                    <div className="svc-field">
                        <label className="field-label">Service Title <span className="required">*</span></label>
                        <input
                            type="text"
                            placeholder="e.g. Split AC Foam Jet Servicing"
                            value={title}
                            onChange={e => setTitle(e.target.value)}
                        />
                        <span className="muted fine">Keep it clear and specific</span>
                    </div>

                    <div className="svc-field">
                        <label className="field-label">
                            Choose Category <span className="required">*</span>
                            <span className="muted fine">(No dropdown - click to select)</span>
                        </label>
                        <div className="svc-cat-grid">
                            {categories.map(c => {
                                const cid = String(c.id);
                                const cname = String(c.name ?? '');
                                const active = categoryId === cid;
                                const imgUrl = typeof c.image === 'string' && c.image ? c.image : null;
                                return (
                                    <button
                                        key={cid}
                                        type="button"
                                        className={`svc-cat-card ${active ? 'active' : ''}`}
                                        onClick={() => setCategoryId(cid)}
                                    >
                                        <span className="svc-cat-icon">
                                            <SafeImage src={imgUrl} alt={cname} fallback={categoryIcon(cname)} />
                                        </span>
                                        <span className="svc-cat-name">{titleCase(cname)}</span>
                                        {active && <span className="svc-cat-check"><Check size={12} /></span>}
                                    </button>
                                );
                            })}
                        </div>
                    </div>

                    <div className="svc-field">
                        <label className="field-label">Base Price (₹) <span className="required">*</span></label>
                        <div className="svc-price-input-wrap">
                            <span className="svc-rupee-prefix">₹</span>
                            <input
                                type="number"
                                min="0"
                                step="0.01"
                                placeholder="e.g. 499"
                                value={basePrice}
                                onChange={e => setBasePrice(e.target.value)}
                            />
                        </div>
                        <div className="svc-preset-pills">
                            {PRICE_PRESETS.map(p => (
                                <button
                                    key={p}
                                    type="button"
                                    className={`chip-btn ${basePrice === p ? 'active' : ''}`}
                                    onClick={() => setBasePrice(p)}
                                >
                                    ₹{Number(p).toLocaleString('en-IN')}
                                </button>
                            ))}
                        </div>
                    </div>

                    <div className="svc-field">
                        <label className="field-label">Service Duration <span className="required">*</span></label>
                        <div className="svc-preset-pills">
                            {durationChips.map(d => (
                                <button
                                    key={d}
                                    type="button"
                                    className={`chip-btn svc-dur-chip ${duration === d ? 'active' : ''}`}
                                    onClick={() => setDuration(d)}
                                >
                                    <Clock size={12} /> {d}
                                </button>
                            ))}
                        </div>
                    </div>

                    <div className="svc-field">
                        <div className="svc-desc-head">
                            <label className="field-label">Service Description</label>
                            <button
                                type="button"
                                className="svc-suggest-btn"
                                onClick={() => {
                                    const s = suggestDetails(title, String(selectedCategory?.name ?? ''));
                                    setDescription(s.desc);
                                    if (inclusions.length === 0) setInclusions(s.inc);
                                    if (exclusions.length === 0) setExclusions(s.exc);
                                }}
                            >
                                <Sparkles size={13} /> Suggest Description
                            </button>
                        </div>
                        <textarea
                            rows={3}
                            placeholder="Describe what is included in this service..."
                            value={description}
                            onChange={e => setDescription(e.target.value)}
                        />
                    </div>
                </section>

                {/* Right Column: Cards 2, 3, 4 */}
                <div className="svc-right-col">
                    {/* 2. Service Photos */}
                    <section className="panel svc-card">
                        <h3 className="svc-card-title">2. Service Photos (Click &amp; Upload)</h3>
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
                            <span className="muted fine">Add up to 6 photos · JPG, PNG up to 5MB · Cover photo is first</span>
                        </div>

                        <div className="svc-photo-grid">
                            {keepCover && (
                                <div className="svc-photo-tile">
                                    <span className="svc-cover-badge">★ Cover Photo</span>
                                    <img src={keepCover} alt="Cover" />
                                    <button
                                        type="button"
                                        className="svc-photo-del"
                                        title="Remove photo"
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
                                        {isCover && <span className="svc-cover-badge">★ Cover Photo</span>}
                                        <img src={String(g.url)} alt="Service" />
                                        <button
                                            type="button"
                                            className="svc-photo-del"
                                            title="Remove photo"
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
                                        {isCover && <span className="svc-cover-badge">★ Cover Photo</span>}
                                        <img src={item.preview} alt="Preview" />
                                        <button
                                            type="button"
                                            className="svc-photo-del"
                                            title="Remove photo"
                                            onClick={() => removeNewFile(i)}
                                        >
                                            <Trash2 size={13} />
                                        </button>
                                    </div>
                                );
                            })}
                            {totalPhotos < 6 && (
                                <button
                                    type="button"
                                    className="svc-photo-add"
                                    onClick={() => fileInputRef.current?.click()}
                                >
                                    <Plus size={18} />
                                    <span>{totalPhotos === 0 ? 'Upload Photo' : 'Add More'}</span>
                                </button>
                            )}
                        </div>
                    </section>

                    {/* 3. Inclusions & Exclusions */}
                    <section className="panel svc-card">
                        <h3 className="svc-card-title">3. Inclusions &amp; Exclusions</h3>
                        <div className="svc-inc-exc-grid">
                            <div>
                                <div className="svc-sub-label inc"><Check size={13} /> Inclusions</div>
                                <div className="svc-tag-list">
                                    {inclusions.map((item, i) => (
                                        <span key={`${item}-${i}`} className="svc-tag inc">
                                            <Check size={11} /> {item}
                                            <button
                                                type="button"
                                                onClick={() => setInclusions(prev => prev.filter((_, idx) => idx !== i))}
                                            >
                                                <X size={11} />
                                            </button>
                                        </span>
                                    ))}
                                    {showIncInput ? (
                                        <div className="svc-inline-add">
                                            <input
                                                type="text"
                                                autoFocus
                                                placeholder="Add inclusion..."
                                                value={incDraft}
                                                onChange={e => setIncDraft(e.target.value)}
                                                onKeyDown={e => {
                                                    if (e.key === 'Enter') {
                                                        e.preventDefault();
                                                        if (incDraft.trim()) {
                                                            setInclusions(prev => [...prev, incDraft.trim()]);
                                                            setIncDraft('');
                                                        }
                                                    } else if (e.key === 'Escape') {
                                                        setShowIncInput(false);
                                                    }
                                                }}
                                            />
                                            <button
                                                type="button"
                                                className="svc-tag-add-btn"
                                                onClick={() => {
                                                    if (incDraft.trim()) {
                                                        setInclusions(prev => [...prev, incDraft.trim()]);
                                                        setIncDraft('');
                                                    }
                                                    setShowIncInput(false);
                                                }}
                                            >
                                                Add
                                            </button>
                                        </div>
                                    ) : (
                                        <button type="button" className="svc-tag-add-btn" onClick={() => setShowIncInput(true)}>
                                            <Plus size={12} /> Add
                                        </button>
                                    )}
                                </div>
                            </div>

                            <div>
                                <div className="svc-sub-label exc"><X size={13} /> Exclusions</div>
                                <div className="svc-tag-list">
                                    {exclusions.map((item, i) => (
                                        <span key={`${item}-${i}`} className="svc-tag exc">
                                            <X size={11} /> {item}
                                            <button
                                                type="button"
                                                onClick={() => setExclusions(prev => prev.filter((_, idx) => idx !== i))}
                                            >
                                                <X size={11} />
                                            </button>
                                        </span>
                                    ))}
                                    {showExcInput ? (
                                        <div className="svc-inline-add">
                                            <input
                                                type="text"
                                                autoFocus
                                                placeholder="Add exclusion..."
                                                value={excDraft}
                                                onChange={e => setExcDraft(e.target.value)}
                                                onKeyDown={e => {
                                                    if (e.key === 'Enter') {
                                                        e.preventDefault();
                                                        if (excDraft.trim()) {
                                                            setExclusions(prev => [...prev, excDraft.trim()]);
                                                            setExcDraft('');
                                                        }
                                                    } else if (e.key === 'Escape') {
                                                        setShowExcInput(false);
                                                    }
                                                }}
                                            />
                                            <button
                                                type="button"
                                                className="svc-tag-add-btn"
                                                onClick={() => {
                                                    if (excDraft.trim()) {
                                                        setExclusions(prev => [...prev, excDraft.trim()]);
                                                        setExcDraft('');
                                                    }
                                                    setShowExcInput(false);
                                                }}
                                            >
                                                Add
                                            </button>
                                        </div>
                                    ) : (
                                        <button type="button" className="svc-tag-add-btn" onClick={() => setShowExcInput(true)}>
                                            <Plus size={12} /> Add
                                        </button>
                                    )}
                                </div>
                            </div>
                        </div>
                    </section>

                    {/* 4. Service Status & Provider (Provider at the end in right corner) */}
                    <section className="panel svc-card">
                        <h3 className="svc-card-title">4. Service Status &amp; Provider</h3>
                        <div className="svc-status-provider-row">
                            <div className="svc-status-col">
                                <label className="field-label">Listing Status</label>
                                <div className="chip-group">
                                    {STATUS_OPTIONS.map(opt => (
                                        <button
                                            key={opt.value}
                                            type="button"
                                            className={`chip-btn ${status === opt.value ? 'active' : ''}`}
                                            onClick={() => setStatus(opt.value)}
                                        >
                                            {opt.label}
                                        </button>
                                    ))}
                                </div>
                                <span className="muted fine">{statusMeta.hint}</span>
                            </div>
                            <div className="svc-provider-col">
                                <label className="field-label">Provider</label>
                                <select value={vendorId} onChange={e => setVendorId(e.target.value)}>
                                    <option value="">None (Unassigned)</option>
                                    {providers.map(p => (
                                        <option key={String(p.id)} value={String(p.id)}>
                                            {titleCase(text(p.name ?? p.username))}
                                        </option>
                                    ))}
                                </select>
                            </div>
                        </div>
                    </section>
                </div>
            </div>

            {mutation.isError && <ErrorState error={mutation.error} />}

            <div className="panel svc-bottom-bar">
                <span className={`svc-ready-text ${isReady ? 'ready' : 'muted'}`}>
                    {isReady ? 'All required fields filled' : 'Fill required fields (*): Title, Category, Base Price'}
                </span>
                <div className="svc-bottom-actions">
                    <Link className="secondary" to={href('services/catalog')}>Cancel</Link>
                    <button
                        type="button"
                        className="secondary"
                        disabled={mutation.isPending}
                        onClick={() => submitService('draft')}
                    >
                        Save as Draft
                    </button>
                    <button
                        type="button"
                        className="primary"
                        disabled={mutation.isPending}
                        onClick={() => submitService()}
                    >
                        <Check size={15} />
                        {mutation.isPending ? 'Saving…' : mode === 'edit' ? 'Save Service Listing' : 'Publish Service Listing'}
                    </button>
                </div>
            </div>
        </div>
    );
}
