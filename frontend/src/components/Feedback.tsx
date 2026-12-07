import type { ReactNode } from 'react';
import { AlertCircle, RefreshCw } from 'lucide-react';
import { errorText } from '../api';

export function Loading() {
    return (
        <div className="state">
            <RefreshCw className="spin" size={19} /> Loading from Django…
        </div>
    );
}

export function ErrorState({ error, retry }: { error: unknown; retry?: () => void }) {
    return (
        <div className="state error" role="alert">
            <AlertCircle size={20} />
            <span>{errorText(error)}</span>
            {retry && (
                <button onClick={retry} className="secondary">
                    Retry
                </button>
            )}
        </div>
    );
}

export function Heading({ children }: {
    title?: string;
    description?: string;
    children?: ReactNode;
}) {
    return children ? (
        <div className="page-heading page-actions-only">
            <div className="heading-actions">{children}</div>
        </div>
    ) : null;
}
