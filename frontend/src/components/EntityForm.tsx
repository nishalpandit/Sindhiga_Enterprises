import { useEffect, useState, type ReactNode } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { X } from 'lucide-react';
import { money, obj, rows, text, write, type Data, type Row } from '../api';
import type { Field, FormSpec } from '../scope';
import { href, showToast, titleCase, useData } from '../lib/portal';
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
    const hasGalleryForm = isProductForm || isServiceForm;
    const [category, setCategory] = useState(String(record.category_id ?? ''));
    const [subcategory, setSubcategory] = useState(String(record.subcategory_id ?? ''));
    const [priceVal, setPriceVal] = useState(String(record.sale_price ?? ''));
    const [mrpVal, setMrpVal] = useState(String(record.mrp_price ?? ''));
    const [filePreviews, setFilePreviews] = useState<Record<string, string[]>>({});
    const [removeMainImg, setRemoveMainImg] = useState(false);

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

    return (
        <form
            className="panel edit-form"
            onSubmit={e => {
                e.preventDefault();
                if (invalidMrp) {
                    showToast('MRP must be greater than or equal to selling price.');
                    return;
                }
                mutation.mutate(new FormData(e.currentTarget));
            }}
        >
            {spec.path === 'services/categories' && <input type="hidden" name="service_type" value="quick_service" />}
            {spec.path === 'services/catalog' && (
                <>
                    <input type="hidden" name="delivery_mode" value="home" />
                    <input type="hidden" name="gender" value="all" />
                </>
            )}
            <div className="form-grid">
                {spec.fields.map(f => {
                    const defaultValue = initial(f, record);
                    const opts = f.options ?? rows(data[f.source ?? ''])
                        .filter(r => f.name !== 'subcategory' || !category || String(r.category_id) === category)
                        .map(r => ({ value: String(r.id), label: text(r.name ?? r.title ?? r.username) }));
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
                                        ) : (
                                            <select
                                                name={f.name}
                                                required={f.required}
                                                defaultValue={String(defaultValue)}
                                            >
                                                <option value="">{f.required ? 'Select an option' : 'None'}</option>
                                                {opts.map(o => (
                                                    <option key={o.value} value={o.value}>{titleCase(o.label)}</option>
                                                ))}
                                            </select>
                                        )
                                    ) : f.type === 'textarea' ? (
                                        <textarea name={f.name} rows={2} defaultValue={String(defaultValue)} />
                                    ) : f.type === 'file' ? (
                                        <>
                                            <input
                                                name={f.name}
                                                type="file"
                                                accept="image/*"
                                                multiple={f.multiple}
                                                onChange={e => handleFileChange(f.name, e.target.files)}
                                            />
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
                })}
            </div>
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
