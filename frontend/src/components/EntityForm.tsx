import { useState, type ReactNode } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { X } from 'lucide-react';
import { obj, rows, text, write, type Data, type Row } from '../api';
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
        return Boolean(f.value);
    }
    const v = record[f.sourceKey ?? f.name] ?? f.value ?? '';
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
    const [category, setCategory] = useState(String(record.category_id ?? ''));
    const mutation = useMutation({
        mutationFn: (body: FormData) => write(path + '/', body),
        onSuccess: async res => {
            if (res?.message) showToast(res.message);
            await qc.invalidateQueries({ queryKey: ['admin'] });
            if (onDone) onDone();
            else nav(href(spec.back));
        },
    });

    return (
        <form
            className="panel edit-form"
            onSubmit={e => {
                e.preventDefault();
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

                    return (
                        <label
                            key={f.name}
                            className={f.type === 'textarea' || f.type === 'file' ? 'wide' : f.type === 'checkbox' ? 'checkbox-field' : ''}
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
                                                onChange={e => setCategory(e.target.value)}
                                            >
                                                <option value="">Select category</option>
                                                {opts.map(o => (
                                                    <option key={o.value} value={o.value}>{titleCase(o.label)}</option>
                                                ))}
                                            </select>
                                        ) : (
                                            <select
                                                key={f.name === 'subcategory' ? category : undefined}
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
                                        <textarea name={f.name} rows={4} defaultValue={String(defaultValue)} />
                                    ) : f.type === 'file' ? (
                                        <>
                                            <input name={f.name} type="file" accept="image/*" />
                                            {record.image && typeof record.image === 'string' ? (
                                                <img className="preview-image" src={record.image} alt="Existing uploaded image" />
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
