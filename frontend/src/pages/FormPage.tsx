import { Link, useParams } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';
import type { FormSpec } from '../scope';
import { href, useData } from '../lib/portal';
import { EntityForm } from '../components/EntityForm';
import { ErrorState, Loading } from '../components/Feedback';

export function FormPage({ spec, mode }: {
    spec: FormSpec;
    mode: 'create' | 'edit';
}) {
    const { id } = useParams();
    const path = `${spec.path}/${mode === 'edit' ? `${id}/edit` : 'create'}`;
    const q = useData(path);

    if (q.isPending) return <Loading />;
    if (q.isError) return <ErrorState error={q.error} retry={() => q.refetch()} />;

    return (
        <div className="form-shell">
            <div className="form-card-head">
                <div>
                    <span className="form-badge">{mode === 'edit' ? 'Edit' : 'New'}</span>
                    <h2>{spec.title}</h2>
                </div>
                <Link className="secondary" to={href(spec.back)}>
                    <ArrowLeft size={16} /> Back
                </Link>
            </div>
            <EntityForm key={path} spec={spec} data={q.data} path={path} />
        </div>
    );
}
