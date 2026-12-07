import { useState } from 'react';
import { rows } from '../api';
import { useData } from '../lib/portal';
import { ErrorState, Heading, Loading } from '../components/Feedback';
import { Filters } from '../components/Filters';
import { Table } from '../components/Table';

export function Payments() {
    const [params, setParams] = useState<Record<string, string>>({});
    const q = useData('payments', params);

    return (
        <>
            <Heading title="Payments" description="Existing paid orders and service booking records." />
            <section className="panel">
                <Filters
                    spec={[
                        { key: 'q', label: 'Search' },
                        {
                            key: 'method',
                            label: 'Payment method',
                            options: [
                                { value: 'COD', label: 'COD' },
                                { value: 'ONLINE', label: 'Online' },
                            ],
                        },
                    ]}
                    params={params}
                    update={setParams}
                />
                {q.isPending ? (
                    <Loading />
                ) : q.isError ? (
                    <ErrorState error={q.error} />
                ) : (
                    <>
                        <h2 className="padded">E-commerce payments</h2>
                        <Table
                            data={rows(q.data.paid_orders)}
                            columns={[
                                { key: 'order_number', label: 'Order' },
                                { key: 'customer_name', label: 'Customer' },
                                { key: 'total_amount', label: 'Amount', kind: 'money' },
                                { key: 'payment_method', label: 'Method' },
                                { key: 'created_at', label: 'Created', kind: 'date' },
                            ]}
                        />
                        <h2 className="padded">Service booking payments</h2>
                        <Table
                            data={rows(q.data.paid_services)}
                            columns={[
                                { key: 'booking_number', label: 'Booking' },
                                { key: 'customer', label: 'Customer' },
                                { key: 'total_amount', label: 'Amount', kind: 'money' },
                                { key: 'payment_method', label: 'Method' },
                                { key: 'created_at', label: 'Created', kind: 'date' },
                            ]}
                        />
                        <p className="fine padded muted">
                            The existing HTML handler limits each payment section to 25 records. This preview preserves that behavior.
                        </p>
                    </>
                )}
            </section>
        </>
    );
}
