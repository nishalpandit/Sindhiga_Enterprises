import { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { csv } from '../api';
import { useData } from '../lib/portal';
import { Details } from '../components/Details';
import { ErrorState, Heading, Loading } from '../components/Feedback';
import { Filters } from '../components/Filters';

export function Reports() {
    const [params, setParams] = useState<Record<string, string>>({});
    const q = useData('reports', params);
    const exportCsv = useMutation({ mutationFn: () => csv(params) });

    return (
        <>
            <Heading title="Sales & booking reports" description="Existing revenue and order/booking counts.">
                <button className="secondary" disabled={!q.isSuccess || exportCsv.isPending} onClick={() => exportCsv.mutate()}>
                    Export CSV
                </button>
            </Heading>
            {exportCsv.isError && <ErrorState error={exportCsv.error} />}
            <section className="panel">
                <Filters
                    spec={[
                        { key: 'start_date', label: 'Start date', type: 'date' },
                        { key: 'end_date', label: 'End date', type: 'date' },
                    ]}
                    params={params}
                    update={setParams}
                />
                {q.isPending ? (
                    <Loading />
                ) : q.isError ? (
                    <ErrorState error={q.error} />
                ) : (
                    <Details
                        data={q.data}
                        fields={[
                            { key: 'ecom_total', label: 'E-commerce revenue', kind: 'money' },
                            { key: 'services_total', label: 'Service revenue', kind: 'money' },
                            { key: 'grand_total', label: 'Total revenue', kind: 'money' },
                            { key: 'orders_count', label: 'Orders' },
                            { key: 'delivered_count', label: 'Delivered orders' },
                            { key: 'bookings_count', label: 'Service bookings' },
                            { key: 'completed_bookings', label: 'Completed bookings' },
                        ]}
                    />
                )}
            </section>
        </>
    );
}
