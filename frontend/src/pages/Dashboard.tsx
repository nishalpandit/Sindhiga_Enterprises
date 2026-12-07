import { CalendarDays, IndianRupee, ShoppingBag, Users } from 'lucide-react';
import { money, text } from '../api';
import { useData } from '../lib/portal';
import { ErrorState, Heading, Loading } from '../components/Feedback';

export function Dashboard() {
    const q = useData('dashboard');
    const specs = [
        ['total_customers', 'Total Customers', Users],
        ['total_orders', 'Total Orders', ShoppingBag],
        ['total_service_bookings', 'Total Service Bookings', CalendarDays],
        ['total_revenue', 'Total Revenue', IndianRupee],
    ] as const;

    return (
        <>
            <Heading title="Dashboard" description="Overview of the approved business operations." />
            <div className="kpis">
                {specs.map(([key, label, Icon]) => (
                    <article className="kpi" key={key}>
                        <div className="kpi-top">
                            <span>{label}</span>
                            <span className="kpi-icon"><Icon size={21} /></span>
                        </div>
                        <strong>
                            {q.isSuccess ? (key === 'total_revenue' ? money(q.data[key]) : text(q.data[key])) : '—'}
                        </strong>
                    </article>
                ))}
            </div>
            {q.isPending && <Loading />}
            {q.isError && <ErrorState error={q.error} retry={() => q.refetch()} />}
        </>
    );
}
