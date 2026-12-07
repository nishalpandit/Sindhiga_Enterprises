import { obj } from '../api';
import { useData } from '../lib/portal';
import { Details } from '../components/Details';
import { ErrorState, Heading, Loading } from '../components/Feedback';

export function Commissions() {
    const q = useData('commissions');

    return (
        <>
            <Heading title="Commissions" description="Existing configuration for platform commissions and service fees." />
            {q.isPending ? (
                <Loading />
            ) : q.isError ? (
                <ErrorState error={q.error} />
            ) : (
                <section className="panel detail-panel">
                    <h2>Current configuration</h2>
                    {q.data.settings_obj === null ? (
                        <p className="muted">No configuration has been saved. No default record has been created by this page.</p>
                    ) : (
                        <Details
                            data={obj(q.data.settings_obj)}
                            fields={[
                                { key: 'qs_commission_percent', label: 'Quick service commission (%)' },
                                { key: 'platform_commission_percent', label: 'Platform commission (%)' },
                                { key: 'platform_flat_fee', label: 'Platform flat fee', kind: 'money' },
                                { key: 'cgst_percent', label: 'CGST (%)' },
                                { key: 'sgst_percent', label: 'SGST (%)' },
                            ]}
                        />
                    )}
                </section>
            )}
        </>
    );
}
