import { Link, useLocation } from 'react-router-dom';
import { ChevronRight } from 'lucide-react';
import { groups } from '../scope';
import { href, titleCase } from '../lib/portal';

export function Breadcrumbs() {
    const { pathname } = useLocation();
    const rel = pathname.replace(/^\/super-admin\/?/, '');
    const crumbs: { label: string; to?: string }[] = [{ label: 'Dashboard', to: href('dashboard') }];

    if (rel && rel !== 'dashboard') {
        let matched = false;
        for (const g of groups) {
            for (const [p, label] of g.items) {
                if (rel === p || rel.startsWith(p + '/')) {
                    crumbs.push({ label: g.title });
                    crumbs.push({ label, to: rel === p ? undefined : href(p) });
                    if (rel.endsWith('/create')) crumbs.push({ label: 'Create' });
                    else if (rel.endsWith('/edit')) crumbs.push({ label: 'Edit' });
                    else if (rel !== p) crumbs.push({ label: 'Details' });
                    matched = true;
                    break;
                }
            }
            if (matched) break;
        }
        if (!matched) {
            crumbs.push({ label: titleCase(rel.split('/')[0] || 'Page') });
        }
    }

    return (
        <nav className="breadcrumbs" aria-label="Breadcrumb">
            {crumbs.map((c, i) => (
                <span key={i} className="crumb-item">
                    {i > 0 && <ChevronRight size={14} className="crumb-sep" />}
                    {c.to && i < crumbs.length - 1 ? <Link to={c.to}>{c.label}</Link> : <strong>{c.label}</strong>}
                </span>
            ))}
        </nav>
    );
}
