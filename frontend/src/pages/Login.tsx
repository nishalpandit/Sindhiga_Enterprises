import { useState, type FormEvent } from 'react';
import { Navigate, useNavigate } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Eye, EyeOff } from 'lucide-react';
import logo from '../assets/logo.png';
import { login, session } from '../api';
import { href } from '../lib/portal';
import { ErrorState } from '../components/Feedback';
import { BrightcodeWatermark } from '../components/BrightcodeWatermark';

export function Login() {
    const auth = useQuery({ queryKey: ['session'], queryFn: session });
    const qc = useQueryClient();
    const nav = useNavigate();
    const [showPassword, setShowPassword] = useState(false);
    const mutation = useMutation({
        mutationFn: login,
        onSuccess: async () => {
            await qc.invalidateQueries({ queryKey: ['session'] });
            nav(href('dashboard'), { replace: true });
        },
    });

    function submit(e: FormEvent<HTMLFormElement>) {
        e.preventDefault();
        mutation.mutate(new FormData(e.currentTarget));
    }

    if (auth.data?.authenticated) return <Navigate to={href('dashboard')} replace />;

    return (
        <div className="login-screen">
            <section className="login-identity">
                <div />
                <div>
                    <p className="eyebrow">Elec Mart</p>
                    <h1>Administration<br />portal</h1>
                </div>
                <span className="login-foot">Super Admin access only</span>
            </section>
            <section className="login-content">
                <img className="login-logo" src={logo} alt="Elec Mart" />
                <form className="login-form" onSubmit={submit}>
                    <div className="login-header">
                        <p className="eyebrow">SUPER ADMIN</p>
                        <h1>Sign in</h1>
                    </div>
                    {auth.isError && <ErrorState error={auth.error} retry={() => auth.refetch()} />}
                    <label>
                        Username
                        <input name="username" autoComplete="username" required autoFocus />
                    </label>
                    <label>
                        Password
                        <div className="password-field">
                            <input
                                name="password"
                                type={showPassword ? 'text' : 'password'}
                                autoComplete="current-password"
                                required
                            />
                            <button
                                type="button"
                                className="password-toggle"
                                onClick={() => setShowPassword(v => !v)}
                                aria-label={showPassword ? 'Hide password' : 'Show password'}
                                title={showPassword ? 'Hide password' : 'Show password'}
                            >
                                {showPassword ? <EyeOff size={17} /> : <Eye size={17} />}
                            </button>
                        </div>
                    </label>
                    {mutation.isError && <ErrorState error={mutation.error} />}
                    <button className="primary" disabled={mutation.isPending || !auth.isSuccess}>
                        {mutation.isPending ? 'Signing in…' : 'Sign in'}
                    </button>
                </form>
                <BrightcodeWatermark className="login-watermark" />
            </section>
        </div>
    );
}
