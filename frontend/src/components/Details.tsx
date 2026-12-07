import type { Row } from '../api';
import type { Column } from '../scope';
import { Value } from './Table';

export function Details({ data, fields }: {
    data: Row;
    fields: (Column & { wide?: boolean })[];
}) {
    return (
        <dl className="details">
            {fields.map(f => (
                <div key={f.key} className={f.wide ? 'detail-wide' : undefined}>
                    <dt>{f.label}</dt>
                    <dd><Value v={data[f.key]} kind={f.kind} colKey={f.key} /></dd>
                </div>
            ))}
        </dl>
    );
}
