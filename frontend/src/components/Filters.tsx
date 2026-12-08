import { rows, text, type Data } from '../api';
import type { Filter } from '../scope';
import { titleCase } from '../lib/portal';

export function Filters({ spec, data, params, update }: {
    spec: Filter[];
    data?: Data;
    params: Record<string, string>;
    update: (p: Record<string, string>) => void;
}) {
    return (
        <form
            key={JSON.stringify(params)}
            className="filters"
            onSubmit={e => {
                e.preventDefault();
                const next: Record<string, string> = {};
                new FormData(e.currentTarget).forEach((v, k) => {
                    if (v) next[k] = String(v);
                });
                update(next);
            }}
        >
            {spec.map(f => (
                <label key={f.key}>
                    {f.label}
                    {f.options || f.source ? (
                        <select
                            name={f.key}
                            defaultValue={params[f.key] ?? ''}
                            onChange={e => e.currentTarget.form?.requestSubmit()}
                        >
                            <option value="">All</option>
                            {(f.options ?? rows(data?.[f.source ?? '']).map(r => ({
                                value: String(r.id),
                                label: text(r.name ?? r.title),
                            }))).map(o => (
                                <option key={o.value} value={o.value}>
                                    {titleCase(o.label)}
                                </option>
                            ))}
                        </select>
                    ) : (
                        <input
                            type={f.type ?? 'search'}
                            name={f.key}
                            defaultValue={params[f.key] ?? ''}
                            placeholder={f.type === 'date' ? undefined : 'Search records'}
                        />
                    )}
                </label>
            ))}
            <button className="secondary" type="submit">Apply filters</button>
            <button className="secondary" type="reset" onClick={() => update({})}>Reset</button>
        </form>
    );
}
