import { useEffect, useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Percent, Save, Wallet } from 'lucide-react';
import { errorText, money, obj, rows, text, write } from '../api';
import { showToast, useData } from '../lib/portal';
import { ErrorState, Loading } from '../components/Feedback';
import { Table } from '../components/Table';

type FormState = {
    qs_commission_percent: string;
    qs_flat_fee: string;
    qs_cgst_percent: string;
    qs_sgst_percent: string;
    qs_tax_mode: string;
    platform_commission_percent: string;
    platform_flat_fee: string;
    cgst_percent: string;
    sgst_percent: string;
    tax_calculation_mode: string;
    gst_legal_name: string;
    gstin: string;
    gst_address: string;
    gst_state: string;
    gst_state_code: string;
    ecom_cgst_percent: string;
    ecom_sgst_percent: string;
    ecom_commission_percent: string;
    gst_price_inclusive: string;
};

const EMPTY_FORM: FormState = {
    qs_commission_percent: '10.00',
    qs_flat_fee: '0.00',
    qs_cgst_percent: '9.00',
    qs_sgst_percent: '9.00',
    qs_tax_mode: 'commission_only',
    platform_commission_percent: '10.00',
    platform_flat_fee: '0.00',
    cgst_percent: '9.00',
    sgst_percent: '9.00',
    tax_calculation_mode: 'commission_only',
    gst_legal_name: 'Sindhiga Enterprises',
    gstin: '',
    gst_address: 'Ranchi, Jharkhand',
    gst_state: 'Jharkhand',
    gst_state_code: '20',
    ecom_cgst_percent: '9.00',
    ecom_sgst_percent: '9.00',
    ecom_commission_percent: '10.00',
    gst_price_inclusive: 'true',
};

export function Commissions() {
    const qc = useQueryClient();
    const q = useData('commissions');
    const data = q.data ?? {};
    const s = obj(data.settings_obj);
    const summary = obj(data.summary);
    const earnings = rows(data.provider_earnings);
    const sellerEarnings = rows(data.seller_earnings);

    const [form, setForm] = useState<FormState>(EMPTY_FORM);

    useEffect(() => {
        if (!q.data) return;
        setForm({
            qs_commission_percent: String(s.qs_commission_percent ?? '10.00'),
            qs_flat_fee: String(s.qs_flat_fee ?? '0.00'),
            qs_cgst_percent: String(s.qs_cgst_percent ?? '9.00'),
            qs_sgst_percent: String(s.qs_sgst_percent ?? '9.00'),
            qs_tax_mode: String(s.qs_tax_mode ?? 'commission_only'),
            platform_commission_percent: String(s.platform_commission_percent ?? '10.00'),
            platform_flat_fee: String(s.platform_flat_fee ?? '0.00'),
            cgst_percent: String(s.cgst_percent ?? '9.00'),
            sgst_percent: String(s.sgst_percent ?? '9.00'),
            tax_calculation_mode: String(s.tax_calculation_mode ?? 'commission_only'),
            gst_legal_name: String(s.gst_legal_name ?? 'Sindhiga Enterprises'),
            gstin: String(s.gstin ?? ''),
            gst_address: String(s.gst_address ?? 'Ranchi, Jharkhand'),
            gst_state: String(s.gst_state ?? 'Jharkhand'),
            gst_state_code: String(s.gst_state_code ?? '20'),
            ecom_cgst_percent: String(s.ecom_cgst_percent ?? '9.00'),
            ecom_sgst_percent: String(s.ecom_sgst_percent ?? '9.00'),
            ecom_commission_percent: String(s.ecom_commission_percent ?? s.platform_commission_percent ?? '10.00'),
            gst_price_inclusive: String(s.gst_price_inclusive ?? true),
        });
    }, [q.data]);

    const saveMutation = useMutation({
        mutationFn: () => {
            const body = new FormData();
            (Object.keys(form) as (keyof FormState)[]).forEach(k => body.set(k, form[k]));
            return write('commissions/', body);
        },
        onSuccess: async res => {
            if (res?.message) showToast(res.message);
            await qc.invalidateQueries({ queryKey: ['admin'] });
        },
    });

    const setField = (k: keyof FormState, v: string) => setForm(prev => ({ ...prev, [k]: v }));

    const svcComm = Number(summary.service_commission ?? 0);
    const ecomComm = Number(summary.ecom_commission ?? 0);
    const totalComm = svcComm + ecomComm;

    const cPct = Number.parseFloat(form.qs_commission_percent || '0') || 0;
    const flat = Number.parseFloat(form.qs_flat_fee || '0') || 0;
    const gstPct = (Number.parseFloat(form.qs_cgst_percent || '0') || 0) + (Number.parseFloat(form.qs_sgst_percent || '0') || 0);
    const sampleCut = 500 * (cPct / 100) + flat;
    const sampleTax = (form.qs_tax_mode === 'commission_only' ? sampleCut : 500 + sampleCut) * (gstPct / 100);
    const sampleCustomerTotal = Math.round(500 + sampleCut + sampleTax);

    if (q.isPending) return <Loading />;
    if (q.isError) return <ErrorState error={q.error} retry={() => q.refetch()} />;

    return (
        <div className="detail-stack">
            <div className="kpis kpis-3">
                <div className="kpi">
                    <div className="kpi-head">
                        <span>Total Commission</span>
                        <span className="kpi-icon"><Percent size={18} /></span>
                    </div>
                    <strong>{money(totalComm)}</strong>
                    <span className="muted fine">
                        Services {money(svcComm)} · E-Commerce {money(ecomComm)}
                    </span>
                </div>
                <div className="kpi">
                    <div className="kpi-head">
                        <span>Provider Net Earnings</span>
                        <span className="kpi-icon"><Wallet size={18} /></span>
                    </div>
                    <strong>{money(summary.provider_net_earnings)}</strong>
                    <span className="muted fine">
                        From {money(summary.service_gross)} ({text(summary.service_count)} paid bookings)
                    </span>
                </div>
                <div className="kpi">
                    <div className="kpi-head">
                        <span>Current Rates</span>
                        <span className="kpi-icon"><Percent size={18} /></span>
                    </div>
                    <strong>{text(form.qs_commission_percent)}% / {text(form.platform_commission_percent)}%</strong>
                    <span className="muted fine">
                        Service / E-Com · GST {gstPct.toFixed(0)}%
                    </span>
                </div>
            </div>

            <form
                className="panel edit-form comm-card-compact"
                onSubmit={e => {
                    e.preventDefault();
                    saveMutation.mutate();
                }}
            >
                <div className="comm-head-row">
                    <div>
                        <h3>Commission Settings</h3>
                        <span className="muted fine">
                            Example on ₹500 service payout: +{money(sampleCut)} commission, +{money(sampleTax)} GST → Customer pays {money(sampleCustomerTotal)}
                        </span>
                    </div>
                    <button className="primary" disabled={saveMutation.isPending}>
                        <Save size={15} /> {saveMutation.isPending ? 'Saving…' : 'Save rates'}
                    </button>
                </div>

                <div className="comm-simple-grid">
                    <label>
                        <span className="field-label">Service commission (%)</span>
                        <input
                            type="number"
                            step="0.01"
                            min="0"
                            max="100"
                            required
                            value={form.qs_commission_percent}
                            onChange={e => setField('qs_commission_percent', e.target.value)}
                        />
                    </label>
                    <label>
                        <span className="field-label">E-Commerce commission (%)</span>
                        <input
                            type="number"
                            step="0.01"
                            min="0"
                            max="100"
                            required
                            value={form.ecom_commission_percent}
                            onChange={e => {
                                setField('ecom_commission_percent', e.target.value);
                                setField('platform_commission_percent', e.target.value);
                            }}
                        />
                    </label>
                    <label>
                        <span className="field-label">CGST (%)</span>
                        <input
                            type="number"
                            step="0.01"
                            min="0"
                            max="100"
                            required
                            value={form.qs_cgst_percent}
                            onChange={e => {
                                setField('qs_cgst_percent', e.target.value);
                                setField('cgst_percent', e.target.value);
                            }}
                        />
                    </label>
                    <label>
                        <span className="field-label">SGST (%)</span>
                        <input
                            type="number"
                            step="0.01"
                            min="0"
                            max="100"
                            required
                            value={form.qs_sgst_percent}
                            onChange={e => {
                                setField('qs_sgst_percent', e.target.value);
                                setField('sgst_percent', e.target.value);
                            }}
                        />
                    </label>
                </div>

                <details className="comm-advanced">
                    <summary>Advanced flat fee &amp; tax mode options</summary>
                    <div className="comm-simple-grid" style={{ marginTop: 12 }}>
                        <label>
                            <span className="field-label">Service flat fee (₹)</span>
                            <input type="number" step="0.01" min="0" value={form.qs_flat_fee} onChange={e => setField('qs_flat_fee', e.target.value)} />
                        </label>
                        <label>
                            <span className="field-label">E-Commerce flat fee (₹)</span>
                            <input type="number" step="0.01" min="0" value={form.platform_flat_fee} onChange={e => setField('platform_flat_fee', e.target.value)} />
                        </label>
                        <label>
                            <span className="field-label">Service tax mode</span>
                            <select value={form.qs_tax_mode} onChange={e => setField('qs_tax_mode', e.target.value)}>
                                <option value="commission_only">Tax on Platform Cut Only</option>
                                <option value="total_invoice">Tax on Total Service Price</option>
                            </select>
                        </label>
                        <label>
                            <span className="field-label">Platform tax mode</span>
                            <select value={form.tax_calculation_mode} onChange={e => setField('tax_calculation_mode', e.target.value)}>
                                <option value="commission_only">Tax on Platform Fee Only</option>
                                <option value="total_invoice">Tax on Total Invoice</option>
                            </select>
                        </label>
                        <label>
                            <span className="field-label">Seller Legal Name</span>
                            <input type="text" value={form.gst_legal_name} onChange={e => setField('gst_legal_name', e.target.value)} />
                        </label>
                        <label>
                            <span className="field-label">GSTIN</span>
                            <input type="text" maxLength={20} placeholder="e.g. 20ABCDE1234F1Z5" value={form.gstin} onChange={e => setField('gstin', e.target.value.toUpperCase())} />
                        </label>
                        <label>
                            <span className="field-label">Registered State</span>
                            <input type="text" value={form.gst_state} onChange={e => setField('gst_state', e.target.value)} />
                        </label>
                        <label>
                            <span className="field-label">State Code</span>
                            <input type="text" maxLength={10} value={form.gst_state_code} onChange={e => setField('gst_state_code', e.target.value)} />
                        </label>
                        <label>
                            <span className="field-label">E-Com Customer CGST (%)</span>
                            <input type="number" step="0.01" min="0" max="100" value={form.ecom_cgst_percent} onChange={e => setField('ecom_cgst_percent', e.target.value)} />
                        </label>
                        <label>
                            <span className="field-label">E-Com Customer SGST (%)</span>
                            <input type="number" step="0.01" min="0" max="100" value={form.ecom_sgst_percent} onChange={e => setField('ecom_sgst_percent', e.target.value)} />
                        </label>
                        <label>
                            <span className="field-label">Invoice Tax Calculation</span>
                            <select value={form.gst_price_inclusive} onChange={e => setField('gst_price_inclusive', e.target.value)}>
                                <option value="true">GST Inclusive in Listed Prices</option>
                                <option value="false">GST Added Exclusive on Top</option>
                            </select>
                        </label>
                        <label style={{ gridColumn: '1 / -1' }}>
                            <span className="field-label">Registered GST Business Address</span>
                            <input type="text" value={form.gst_address} onChange={e => setField('gst_address', e.target.value)} />
                        </label>
                    </div>
                </details>

                {saveMutation.isError && <p role="alert" className="small-error">{errorText(saveMutation.error)}</p>}
            </form>

            <section className="panel">
                <div className="panel-toolbar compact">
                    <div className="toolbar-meta">
                        <strong>Provider Earnings Breakdown</strong>
                        <span className="count-pill">{earnings.length}</span>
                    </div>
                </div>
                <Table
                    data={earnings}
                    empty="No service bookings assigned to providers yet."
                    columns={[
                        { key: 'name', label: 'Provider' },
                        { key: 'total_bookings', label: 'Total bookings' },
                        { key: 'completed_bookings', label: 'Completed' },
                        { key: 'gross_amount', label: 'Gross revenue', kind: 'money' },
                        { key: 'commission_cut', label: 'Commission cut', kind: 'money' },
                        { key: 'tax_amount', label: 'GST / Tax', kind: 'money' },
                        { key: 'net_earnings', label: 'Net provider earnings', kind: 'money' },
                    ]}
                />
            </section>

            <section className="panel">
                <div className="panel-toolbar compact">
                    <div className="toolbar-meta">
                        <strong>E-Commerce Seller Earnings Breakdown</strong>
                        <span className="count-pill">{sellerEarnings.length}</span>
                    </div>
                </div>
                <Table
                    data={sellerEarnings}
                    empty="No delivered seller sub-orders yet."
                    columns={[
                        { key: 'name', label: 'Seller Store' },
                        { key: 'total_orders', label: 'Sub-orders' },
                        { key: 'delivered_orders', label: 'Delivered' },
                        { key: 'gross_amount', label: 'Gross sales', kind: 'money' },
                        { key: 'commission_cut', label: 'Platform commission', kind: 'money' },
                        { key: 'net_earnings', label: 'Net seller payout', kind: 'money' },
                    ]}
                />
            </section>
        </div>
    );
}
