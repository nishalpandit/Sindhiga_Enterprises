import { Link, Navigate, Route, Routes } from 'react-router-dom';
import { forms, lists } from './scope';
import { href } from './lib/portal';
import { Layout } from './components/Layout';
import { Commissions } from './pages/Commissions';
import { CustomerDetail } from './pages/CustomerDetail';
import { CustomersPage } from './pages/CustomersPage';
import { Dashboard } from './pages/Dashboard';
import { FormPage } from './pages/FormPage';
import { ListPage } from './pages/ListPage';
import { Login } from './pages/Login';
import { OrderDetail } from './pages/OrderDetail';
import { OrdersPage } from './pages/OrdersPage';
import { Payments } from './pages/Payments';
import { ProductFormPage } from './pages/ProductFormPage';
import { Reports } from './pages/Reports';
import { ReturnsPage } from './pages/ReturnsPage';
import { ServiceBookingDetail } from './pages/ServiceBookingDetail';
import { ServiceBookingsPage } from './pages/ServiceBookingsPage';
import { ServiceCatalogPage } from './pages/ServiceCatalogPage';
import { ServiceablePincodesPage } from './pages/ServiceablePincodesPage';
import { ServiceFormPage } from './pages/ServiceFormPage';
import { ServiceProvidersPage } from './pages/ServiceProvidersPage';
import { BannersPage } from './pages/BannersPage';
import { ReviewsPage } from './pages/ReviewsPage';
import { SupportFeedbackPage } from './pages/SupportFeedbackPage';

export default function App() {
    return (
        <Routes>
            <Route path="/" element={<Navigate to={href('dashboard')} replace />} />
            <Route path={href('login')} element={<Login />} />
            <Route path="/super-admin" element={<Layout />}>
                <Route index element={<Navigate to="dashboard" replace />} />
                <Route path="dashboard" element={<Dashboard />} />
                {lists.filter(s => !['customers', 'ecom/orders', 'ecom/returns', 'services/bookings', 'services/catalog', 'services/providers'].includes(s.path)).map(s => (
                    <Route key={s.path} path={s.path} element={<ListPage key={s.path} spec={s} />} />
                ))}
                <Route path="customers" element={<CustomersPage />} />
                <Route path="support" element={<SupportFeedbackPage />} />
                <Route path="reviews" element={<ReviewsPage />} />
                <Route path="ecom/orders" element={<OrdersPage />} />
                <Route path="ecom/sellers" element={<Navigate to={href('services/providers')} replace />} />
                <Route path="ecom/banners" element={<BannersPage />} />
                <Route path="ecom/returns" element={<ReturnsPage />} />
                <Route path="services/catalog" element={<ServiceCatalogPage />} />
                <Route path="services/providers" element={<ServiceProvidersPage />} />
                <Route path="services/bookings" element={<ServiceBookingsPage />} />
                <Route path="services/bookings/:id" element={<ServiceBookingDetail />} />
                <Route path="pincodes" element={<ServiceablePincodesPage />} />
                <Route path="ecom/products/create" element={<ProductFormPage key="ecom/products/create" mode="create" />} />
                <Route path="ecom/products/:id/edit" element={<ProductFormPage key="ecom/products/edit" mode="edit" />} />
                <Route path="services/catalog/create" element={<ServiceFormPage key="services/catalog/create" mode="create" />} />
                <Route path="services/catalog/:id/edit" element={<ServiceFormPage key="services/catalog/edit" mode="edit" />} />
                {forms.filter(f => f.path !== 'services/catalog' && f.path !== 'ecom/products').flatMap(f => [
                    <Route
                        key={`${f.path}/create`}
                        path={`${f.path}/create`}
                        element={<FormPage key={`${f.path}/create`} spec={f} mode="create" />}
                    />,
                    <Route
                        key={`${f.path}/edit`}
                        path={`${f.path}/:id/edit`}
                        element={<FormPage key={`${f.path}/edit`} spec={f} mode="edit" />}
                    />,
                ])}
                <Route path="customers/:id" element={<CustomerDetail />} />
                <Route path="ecom/orders/:id" element={<OrderDetail />} />
                <Route path="payments" element={<Payments />} />
                <Route path="commissions" element={<Commissions />} />
                <Route path="reports" element={<Reports />} />
                <Route path="users" element={<Navigate to={href('customers')} replace />} />
                <Route path="vendors" element={<Navigate to={href('services/providers')} replace />} />
                <Route path="quick-services" element={<Navigate to={href('services/bookings')} replace />} />
                <Route
                    path="*"
                    element={
                        <div className="state">
                            Page not in the approved scope. <Link to={href('dashboard')}>Return to dashboard</Link>
                        </div>
                    }
                />
            </Route>
            <Route path="*" element={<Navigate to={href('dashboard')} replace />} />
        </Routes>
    );
}
