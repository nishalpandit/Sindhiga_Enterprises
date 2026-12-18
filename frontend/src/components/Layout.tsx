import { useEffect, useState } from 'react';
import { Link, NavLink, Navigate, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
    LayoutDashboard, Users, Boxes, Package, ShoppingBag, Ticket, RotateCcw,
    Wrench, CalendarDays, Clock, Truck, ClipboardList, MapPin, Wallet,
    Percent, Landmark, ChartNoAxesCombined, LogOut, Menu, X, LifeBuoy, Megaphone, Star, Store,
} from 'lucide-react';
import logo from '../assets/logo.png';
import { errorText, logout, session } from '../api';
import { groups } from '../scope';
import { href, registerToastListener } from '../lib/portal';
import { Breadcrumbs } from './Breadcrumbs';
import { ErrorState, Loading } from './Feedback';
import { BrightcodeWatermark } from './BrightcodeWatermark';

const icons: Record<string, typeof LayoutDashboard> = {
    dashboard: LayoutDashboard,
    customers: Users,
    categories: Boxes,
    products: Package,
    orders: ShoppingBag,
    coupons: Ticket,
    returns: RotateCcw,
    services: Wrench,
    calendar: CalendarDays,
    clock: Clock,
    truck: Truck,
    assign: ClipboardList,
    tracking: MapPin,
    wallet: Wallet,
    percent: Percent,
    bank: Landmark,
    reports: ChartNoAxesCombined,
    support: LifeBuoy,
    banners: Megaphone,
    reviews: Star,
    store: Store,
};

export function Layout() {
    const auth = useQuery({ queryKey: ['session'], queryFn: session });
    const qc = useQueryClient();
    const nav = useNavigate();
    const location = useLocation();
    const [open, setOpen] = useState(false);
    const [toast, setToast] = useState<string | null>(null);

    useEffect(() => setOpen(false), [location.pathname]);
    useEffect(() => registerToastListener(msg => {
        setToast(msg);
        window.setTimeout(() => setToast(cur => (cur === msg ? null : cur)), 3200);
    }), []);

    const signout = useMutation({
        mutationFn: logout,
        onSuccess: () => {
            qc.clear();
            nav(href('login'), { replace: true });
        },
    });

    if (auth.isPending) return <Loading />;
    if (auth.isError) return <ErrorState error={auth.error} retry={() => auth.refetch()} />;
    if (!auth.data.authenticated) return <Navigate to={href('login')} replace />;

    return (
        <div className="shell">
            <aside className={`sidebar ${open ? 'open' : ''}`}>
                <Link className="brand" to={href('dashboard')}>
                    <span className="brand-mark"><img src={logo} alt="Elec Mart" /></span>
                    <span className="brand-title">Elec Mart</span>
                </Link>
                <nav aria-label="Administration">
                    {groups.map(g => (
                        <section className="nav-group" key={g.title}>
                            <h2>{g.title}</h2>
                            {g.items.map(([path, label, icon]) => {
                                const Icon = icons[icon] ?? Package;
                                return (
                                    <NavLink
                                        key={path}
                                        to={href(path)}
                                        className={({ isActive }) => `nav-link ${isActive ? 'selected' : ''}`}
                                    >
                                        <Icon size={17} />
                                        <span>{label}</span>
                                    </NavLink>
                                );
                            })}
                        </section>
                    ))}
                </nav>
                <div className="sidebar-bottom">
                    <button className="nav-link" onClick={() => signout.mutate()} disabled={signout.isPending}>
                        <LogOut size={18} /> Sign out
                    </button>
                    {signout.isError && <span className="small-error">{errorText(signout.error)}</span>}
                </div>
            </aside>
            {open && <button className="scrim" aria-label="Close navigation" onClick={() => setOpen(false)} />}
            <div className="workspace">
                <header className="topbar">
                    <div className="topbar-left">
                        <button className="menu-button" onClick={() => setOpen(!open)} aria-label="Toggle navigation">
                            {open ? <X size={22} /> : <Menu size={22} />}
                        </button>
                        <Breadcrumbs />
                    </div>
                    <div className="identity">
                        <span className="avatar">{auth.data.username?.slice(0, 1).toUpperCase()}</span>
                        <span>
                            <strong>{auth.data.username}</strong>
                            <small>Super Administrator</small>
                        </span>
                    </div>
                </header>
                <main className="content">
                    {toast && <div className="toast-banner" role="status">{toast}</div>}
                    <Outlet />
                </main>
                <footer className="portal-footer">
                    <BrightcodeWatermark />
                </footer>
            </div>
        </div>
    );
}
