import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Upload, X, Zap } from 'lucide-react';
import { money, obj, rows, text, write, type Data, type Row } from '../api';
import type { Field, FormSpec } from '../scope';
import { href, showToast, titleCase, useData } from '../lib/portal';
import { buildSlotLabel, stripSlotTimeRange, to12Hour, to24Hour } from '../lib/timeSlot';
import { ErrorState, Loading } from './Feedback';
import { Action } from './RowActions';

function initial(f: Field, record: Row) {
    if (f.type === 'checkbox') {
        if (f.name === 'is_available') {
            return record.status ? record.status === 'active' : Boolean(f.value);
        }
        if (f.name === 'is_active') {
            return typeof record.is_active === 'boolean'
                ? record.is_active
                : record.status
                    ? record.status === 'active'
                    : Boolean(f.value);
        }
        if (f.name === 'is_featured') {
            return Boolean(record.is_featured ?? f.value);
        }
        if (f.name === 'is_mono_pack') {
            return Boolean(record.is_mono_pack ?? f.value);
        }
        return Boolean(f.value);
    }
    const v = record[f.sourceKey ?? f.name] ?? f.value ?? '';
    if (Array.isArray(v)) {
        return v.map(x => String(x)).join('\n');
    }
    return f.type === 'date' ? String(v).slice(0, 10) : String(v);
}

const SERVICE_PRESETS = [
    {
        label: 'Switchboard & MCB Repair',
        categoryMatch: 'electrical',
        base_price: '299',
        duration: '45 mins',
        description: 'Complete inspection and repair of switchboards, sockets, and tripping MCBs.',
        inclusions: 'Fault diagnosis\nSwitch / MCB testing\nPost-work safety check',
        exclusions: 'Replacement spare parts',
    },
    {
        label: 'Split AC Foam Jet Servicing',
        categoryMatch: 'ac',
        base_price: '599',
        duration: '60 mins',
        description: 'Deep foam-jet cleaning of indoor & outdoor AC units with cooling check.',
        inclusions: 'Filter & coil foam wash\nDrain pipe flush\nGas pressure & cooling check',
        exclusions: 'Gas refill & spare parts',
    },
    {
        label: 'Ceiling Fan / Light Install',
        categoryMatch: 'light',
        base_price: '249',
        duration: '30 mins',
        description: 'Safe installation or replacement of ceiling fan, panel light, or fixture.',
        inclusions: 'Mounting & wiring connection\nBalancing & speed test',
        exclusions: 'Fan/light unit & extra wiring',
    },
    {
        label: 'Inverter & Battery Setup',
        categoryMatch: 'inverter',
        base_price: '699',
        duration: '90 mins',
        description: 'Complete home inverter and battery installation with backup load testing.',
        inclusions: 'Inverter-battery wiring\nLoad & backup verification',
        exclusions: 'Inverter, battery & heavy cabling',
    },
    {
        label: 'Plumbing Tap & Pipe Fix',
        categoryMatch: 'plumb',
        base_price: '249',
        duration: '30 mins',
        description: 'Quick fix for leaking taps, angle valves, and minor pipe joints.',
        inclusions: 'Leak inspection\nTap/washer replacement',
        exclusions: 'New fittings & concealed pipe work',
    },
];

export function EntityForm({ spec, data, path, onCancel, onDone, extraFooter }: {
    spec: FormSpec;
    data: Data;
    path: string;
    onCancel?: () => void;
    onDone?: () => void;
    extraFooter?: ReactNode;
}) {
    const nav = useNavigate();
    const qc = useQueryClient();
    const record = obj(data[spec.record]);
    const isProductForm = spec.path === 'ecom/products';
    const isServiceForm = spec.path === 'services/catalog';
    const isTimeSlotForm = spec.path === 'services/time-slots';
    const hasGalleryForm = isProductForm || isServiceForm;
    const formRef = useRef<HTMLFormElement>(null);
    const [category, setCategory] = useState(String(record.category_id ?? ''));
    const [subcategory, setSubcategory] = useState(String(record.subcategory_id ?? ''));
    const [priceVal, setPriceVal] = useState(String(record.sale_price ?? ''));
    const [mrpVal, setMrpVal] = useState(String(record.mrp_price ?? ''));
    const [slotName, setSlotName] = useState(() => stripSlotTimeRange(String(record.label ?? '')));
    const [slotStart24, setSlotStart24] = useState(() => to24Hour(String(record.start_time ?? '')) || '09:00');
    const [slotEnd24, setSlotEnd24] = useState(() => to24Hour(String(record.end_time ?? '')) || '11:00');
    const [chipValues, setChipValues] = useState<Record<string, string>>(() => {
        const init: Record<string, string> = {};
        spec.fields.forEach(f => {
            if (f.chips) init[f.name] = String(initial(f, record));
        });
        return init;
    });
    const [filePreviews, setFilePreviews] = useState<Record<string, string[]>>({});
    const [dragField, setDragField] = useState<string | null>(null);
    const [removeMainImg, setRemoveMainImg] = useState(false);

    const applyServicePreset = (preset: (typeof SERVICE_PRESETS)[number]) => {
        const form = formRef.current;
        if (!form) return;
        const setInput = (name: string, value: string) => {
            const el = form.elements.namedItem(name) as HTMLInputElement | HTMLTextAreaElement | null;
            if (el) el.value = value;
        };
        setInput('title', preset.label);
        setInput('base_price', preset.base_price);
        setInput('description', preset.description);
        setInput('inclusions', preset.inclusions);
        setInput('exclusions', preset.exclusions);
        setChipValues(prev => ({ ...prev, duration: preset.duration, status: 'active' }));
        const cats = rows(data.categories);
        const match = cats.find(c => String(c.name ?? '').toLowerCase().includes(preset.categoryMatch));
        if (match) setCategory(String(match.id));
    };

    useEffect(() => {
        return () => {
            Object.values(filePreviews).flat().forEach(url => URL.revokeObjectURL(url));
        };
    }, [filePreviews]);

    const mutation = useMutation({
        mutationFn: (body: FormData) => write(path + '/', body),
        onSuccess: async res => {
            if (res?.message) showToast(res.message);
            await qc.invalidateQueries({ queryKey: ['admin'] });
            if (onDone) onDone();
            else nav(href(spec.back));
        },
    });

    const handleFileChange = (fieldName: string, files: FileList | null) => {
        setFilePreviews(prev => {
            (prev[fieldName] ?? []).forEach(url => URL.revokeObjectURL(url));
            const nextUrls = files ? Array.from(files).map(file => URL.createObjectURL(file)) : [];
            return { ...prev, [fieldName]: nextUrls };
        });
        if (fieldName === 'main_image' && files && files.length > 0) {
            setRemoveMainImg(false);
        }
    };

    const saleNum = Number.parseFloat(priceVal);
    const mrpNum = Number.parseFloat(mrpVal);
    const invalidMrp = isProductForm && Number.isFinite(saleNum) && Number.isFinite(mrpNum) && mrpNum > 0 && mrpNum < saleNum;
    const discountPct =
        isProductForm && Number.isFinite(saleNum) && Number.isFinite(mrpNum) && mrpNum > saleNum && mrpNum > 0
            ? Math.round(((mrpNum - saleNum) / mrpNum) * 100)
            : 0;

    const primaryFields = spec.fields.filter(f => !f.optional);
    const optionalFields = spec.fields.filter(f => f.optional);

    const renderField = (f: Field) => {
        const defaultValue = initial(f, record);
        const rawOpts = f.options ?? rows(data[f.source ?? ''])
            .filter(r => f.name !== 'subcategory' || !category || String(r.category_id) === category)
            .map(r => ({ value: String(r.id), label: text(r.name ?? r.title ?? r.username) }));
        const opts =
            f.type === 'select' && defaultValue && !rawOpts.some(o => o.value === String(defaultValue)) && f.name !== 'category' && f.name !== 'subcategory'
                ? [{ value: String(defaultValue), label: String(defaultValue) }, ...rawOpts]
                : rawOpts;
        const picked = filePreviews[f.name] ?? [];
        const hasSeparateMainField = spec.fields.some(sf => sf.name === 'main_image' || sf.name === 'image');
        const existingGallery = hasGalleryForm && f.name === 'gallery_images' ? rows(record.gallery_images) : [];
        const existingMainUrl =
            !f.multiple && !removeMainImg && typeof record.image === 'string' && record.image
                ? record.image
                : null;
        const unbundledMainUrl =
            f.name === 'gallery_images' && !hasSeparateMainField && typeof record.image === 'string' && record.image &&
            !existingGallery.some(g => String(g.url) === record.image)
                ? record.image
                : null;

        return (
            <label
                key={f.name}
                className={f.type === 'textarea' || f.type === 'file' ? 'span-2' : f.type === 'checkbox' ? 'checkbox-field' : ''}
            >
                {f.type === 'checkbox' ? (
                    <>
                        <input type="checkbox" name={f.name} defaultChecked={Boolean(defaultValue)} />
                        <span>{f.label}</span>
                    </>
                ) : (
                    <>
                        <span className="field-label">
                            {f.label}
                            {f.required && <span className="required"> *</span>}
                        </span>
                        {f.type === 'select' ? (
                            f.name === 'category' ? (
                                <select
                                    name={f.name}
                                    required={f.required}
                                    value={category}
                                    onChange={e => {
                                        const nextCat = e.target.value;
                                        setCategory(nextCat);
                                        const validSubs = rows(data.subcategories)
                                            .filter(s => !nextCat || String(s.category_id) === nextCat)
                                            .map(s => String(s.id));
                                        if (subcategory && !validSubs.includes(subcategory)) {
                                            setSubcategory('');
                                        }
                                    }}
                                >
                                    <option value="">Select category</option>
                                    {opts.map(o => (
                                        <option key={o.value} value={o.value}>{titleCase(o.label)}</option>
                                    ))}
                                </select>
                            ) : f.name === 'subcategory' ? (
                                <select
                                    name={f.name}
                                    required={f.required}
                                    value={subcategory}
                                    onChange={e => setSubcategory(e.target.value)}
                                >
                                    <option value="">None</option>
                                    {opts.map(o => (
                                        <option key={o.value} value={o.value}>{titleCase(o.label)}</option>
                                    ))}
                                </select>
                            ) : f.chips ? (
                                <>
                                    <input type="hidden" name={f.name} value={chipValues[f.name] ?? String(defaultValue)} />
                                    <div className="chip-group" role="group" aria-label={f.label}>
                                        {opts.map(o => {
                                            const activeChip = (chipValues[f.name] ?? String(defaultValue)) === o.value;
                                            return (
                                                <button
                                                    key={o.value}
                                                    type="button"
                                                    className={`chip-btn ${activeChip ? 'active' : ''}`}
                                                    onClick={() => setChipValues(prev => ({ ...prev, [f.name]: o.value }))}
                                                >
                                                    {f.options ? o.label : titleCase(o.label)}
                                                </button>
                                            );
                                        })}
                                    </div>
                                </>
                            ) : (
                                <select
                                    name={f.name}
                                    required={f.required}
                                    defaultValue={String(defaultValue)}
                                >
                                    {!f.required && !f.options && <option value="">None</option>}
                                    {f.required && <option value="">Select an option</option>}
                                    {opts.map(o => (
                                        <option key={o.value} value={o.value}>{f.options ? o.label : titleCase(o.label)}</option>
                                    ))}
                                </select>
                            )
                        ) : f.type === 'textarea' ? (
                            <textarea name={f.name} rows={2} defaultValue={String(defaultValue)} />
                        ) : f.type === 'file' ? (
                            <>
                                <div
                                    className={`file-dropzone ${dragField === f.name ? 'dragging' : ''}`}
                                    onDragOver={e => {
                                        e.preventDefault();
                                        setDragField(f.name);
                                    }}
                                    onDragLeave={() => setDragField(null)}
                                    onDrop={e => {
                                        e.preventDefault();
                                        setDragField(null);
                                        const dtFiles = e.dataTransfer.files;
                                        if (dtFiles && dtFiles.length > 0) {
                                            const inputEl = formRef.current?.elements.namedItem(f.name) as HTMLInputElement | null;
                                            if (inputEl) {
                                                const dt = new DataTransfer();
                                                Array.from(dtFiles).forEach(file => dt.items.add(file));
                                                inputEl.files = dt.files;
                                            }
                                            handleFileChange(f.name, dtFiles);
                                        }
                                    }}
                                >
                                    <input
                                        name={f.name}
                                        type="file"
                                        accept="image/*"
                                        multiple={f.multiple}
                                        className="file-dropzone-input"
                                        onChange={e => handleFileChange(f.name, e.target.files)}
                                    />
                                    <Upload size={15} />
                                    <span>
                                        {picked.length > 0
                                            ? `${picked.length} image${picked.length > 1 ? 's' : ''} selected (click or drop to change)`
                                            : `Click or drag & drop ${f.multiple ? 'images' : 'image'} here`}
                                    </span>
                                </div>
                                {removeMainImg && !f.multiple && (
                                    <input type="hidden" name="remove_main_image" value="1" />
                                )}
                                {picked.length > 0 && (
                                    <div className="form-image-previews">
                                        {picked.map((src, i) => (
                                            <img key={`${src}-${i}`} className="preview-image" src={src} alt="Selected preview" />
                                        ))}
                                    </div>
                                )}
                                {picked.length === 0 && existingMainUrl && (
                                    <div className="form-image-existing">
                                        <img className="preview-image" src={existingMainUrl} alt="Existing uploaded image" />
                                        {hasGalleryForm && f.name === 'main_image' && (
                                            <button
                                                type="button"
                                                className="secondary btn-clear-img"
                                                onClick={() => setRemoveMainImg(true)}
                                            >
                                                Remove uploaded image
                                            </button>
                                        )}
                                    </div>
                                )}
                                {(existingGallery.length > 0 || unbundledMainUrl) && (
                                    <div className="gallery-edit-grid">
                                        {unbundledMainUrl && (
                                            <label className="gallery-edit-item">
                                                <img src={unbundledMainUrl} alt="Cover item" className="gallery-edit-thumb" />
                                                <span className="gallery-remove-check">
                                                    <input type="checkbox" name="remove_main_image" value="1" />
                                                    Remove
                                                </span>
                                            </label>
                                        )}
                                        {existingGallery.map(g => (
                                            <label key={String(g.id)} className="gallery-edit-item">
                                                <img src={String(g.url)} alt="Gallery item" className="gallery-edit-thumb" />
                                                <span className="gallery-remove-check">
                                                    <input type="checkbox" name="remove_gallery_ids" value={String(g.id)} />
                                                    Remove
                                                </span>
                                            </label>
                                        ))}
                                    </div>
                                )}
                            </>
                        ) : isProductForm && f.name === 'price' ? (
                            <input
                                name={f.name}
                                type="number"
                                required={f.required}
                                step={f.step}
                                min={f.min}
                                value={priceVal}
                                onChange={e => setPriceVal(e.target.value)}
                            />
                        ) : isProductForm && f.name === 'mrp' ? (
                            <>
                                <input
                                    name={f.name}
                                    type="number"
                                    required={f.required}
                                    step={f.step}
                                    min={f.min}
                                    value={mrpVal}
                                    onChange={e => setMrpVal(e.target.value)}
                                />
                                {invalidMrp ? (
                                    <span className="small-error">MRP should be greater than or equal to selling price.</span>
                                ) : discountPct > 0 ? (
                                    <span className="muted fine">{discountPct}% OFF · Saves {money(mrpNum - saleNum)}</span>
                                ) : null}
                            </>
                        ) : isTimeSlotForm && f.name === 'label' ? (
                            <>
                                <input type="hidden" name="label" value={buildSlotLabel(slotName, slotStart24, slotEnd24)} />
                                <input
                                    type="text"
                                    required={f.required}
                                    placeholder="e.g. Morning, Late Evening"
                                    value={slotName}
                                    onChange={e => setSlotName(e.target.value)}
                                />
                                <span className="muted fine">
                                    Synced label: <strong>{buildSlotLabel(slotName, slotStart24, slotEnd24) || '—'}</strong>
                                </span>
                            </>
                        ) : isTimeSlotForm && f.name === 'start_time' ? (
                            <>
                                <input type="hidden" name="start_time" value={to12Hour(slotStart24)} />
                                <input
                                    type="time"
                                    required={f.required}
                                    value={slotStart24}
                                    onChange={e => setSlotStart24(e.target.value)}
                                />
                                <span className="muted fine">12-hour format: <strong>{to12Hour(slotStart24) || '—'}</strong></span>
                            </>
                        ) : isTimeSlotForm && f.name === 'end_time' ? (
                            <>
                                <input type="hidden" name="end_time" value={to12Hour(slotEnd24)} />
                                <input
                                    type="time"
                                    required={f.required}
                                    value={slotEnd24}
                                    onChange={e => setSlotEnd24(e.target.value)}
                                />
                                {slotStart24 && slotEnd24 && slotEnd24 <= slotStart24 ? (
                                    <span className="small-error">End time must be after start time.</span>
                                ) : (
                                    <span className="muted fine">12-hour format: <strong>{to12Hour(slotEnd24) || '—'}</strong></span>
                                )}
                            </>
                        ) : (
                            <input
                                name={f.name}
                                type={f.type ?? 'text'}
                                required={f.required}
                                step={f.step}
                                min={f.min}
                                defaultValue={String(defaultValue)}
                            />
                        )}
                    </>
                )}
            </label>
        );
    };

    return (
        <form
            ref={formRef}
            className="panel edit-form"
            onSubmit={e => {
                e.preventDefault();
                if (invalidMrp) {
                    showToast('MRP must be greater than or equal to selling price.');
                    return;
                }
                if (isTimeSlotForm) {
                    if (!stripSlotTimeRange(slotName)) {
                        showToast('Enter a slot name (for example: Morning or Late Evening).');
                        return;
                    }
                    if (!slotStart24 || !slotEnd24 || slotEnd24 <= slotStart24) {
                        showToast('End time must be after start time.');
                        return;
                    }
                }
                mutation.mutate(new FormData(e.currentTarget));
            }}
        >
            {isServiceForm && !record.id && (
                <div className="quick-presets-bar">
                    <span className="quick-presets-label"><Zap size={13} /> Quick fill:</span>
                    <div className="quick-presets-list">
                        {SERVICE_PRESETS.map(p => (
                            <button
                                key={p.label}
                                type="button"
                                className="preset-chip"
                                onClick={() => applyServicePreset(p)}
                            >
                                + {p.label}
                            </button>
                        ))}
                    </div>
                </div>
            )}
            {spec.path === 'services/categories' && <input type="hidden" name="service_type" value="quick_service" />}
            {spec.path === 'services/catalog' && (
                <>
                    <input type="hidden" name="delivery_mode" value="home" />
                    <input type="hidden" name="gender" value="all" />
                </>
            )}
            <div className="form-grid">
                {primaryFields.map(renderField)}
            </div>
            {optionalFields.length > 0 && (
                <details className="form-optional-details">
                    <summary>More options (optional — Area, Radius, Tags, Inclusions &amp; Exclusions)</summary>
                    <div className="form-grid">
                        {optionalFields.map(renderField)}
                    </div>
                </details>
            )}
            {mutation.isError && <ErrorState error={mutation.error} />}
            <div className="form-footer">
                {extraFooter}
                {onCancel ? (
                    <button type="button" className="secondary" onClick={onCancel}>Cancel</button>
                ) : (
                    <Link className="secondary" to={href(spec.back)}>Cancel</Link>
                )}
                <button className="primary" disabled={mutation.isPending}>
                    {mutation.isPending ? 'Saving…' : 'Save changes'}
                </button>
            </div>
        </form>
    );
}

export function FormModal({ spec, mode, id, onClose }: {
    spec: FormSpec;
    mode: 'create' | 'edit';
    id?: string;
    onClose: () => void;
}) {
    const path = `${spec.path}/${mode === 'edit' ? `${id}/edit` : 'create'}`;
    const q = useData(path);

    return (
        <div className="modal-backdrop" role="dialog" aria-modal="true" onClick={onClose}>
            <div className="modal-card modal-form-card" onClick={e => e.stopPropagation()}>
                <div className="detail-card-head">
                    <div className="detail-title-group">
                        <span className="form-badge">{mode === 'edit' ? 'Edit' : 'New'}</span>
                        <h2>{spec.title}</h2>
                    </div>
                    <button type="button" className="secondary" onClick={onClose}>
                        <X size={15} /> Close
                    </button>
                </div>
                {q.isPending ? (
                    <Loading />
                ) : q.isError ? (
                    <ErrorState error={q.error} retry={() => q.refetch()} />
                ) : (
                    <EntityForm
                        key={path + JSON.stringify(q.data?.[spec.record] ?? {})}
                        spec={spec}
                        data={q.data}
                        path={path}
                        onCancel={onClose}
                        onDone={onClose}
                        extraFooter={mode === 'edit' && spec.path === 'ecom/subcategories' && id ? (
                            <div className="modal-footer-left">
                                <Action path={`ecom/subcategories/${id}/delete`} label="Delete" onDone={onClose} />
                            </div>
                        ) : undefined}
                    />
                )}
            </div>
        </div>
    );
}
