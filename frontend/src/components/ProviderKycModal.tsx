import { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { ExternalLink, FileCheck2, ShieldCheck, ShieldX, User, X } from 'lucide-react';
import { errorText, rows, text, write, type Row } from '../api';
import { showToast } from '../lib/portal';
import { Details } from './Details';
import { Value } from './Table';

export function ProviderKycModal({
    provider,
    onClose,
    onOpenLightbox,
}: {
    provider: Row;
    onClose: () => void;
    onOpenLightbox: (images: string[], index: number, title: string) => void;
}) {
    const qc = useQueryClient();
    const [notes, setNotes] = useState(
        typeof provider.kyc_admin_notes === 'string' ? provider.kyc_admin_notes : ''
    );
    const [isServiceProvider, setIsServiceProvider] = useState(provider.is_service_provider !== false);
    const [isEcomVendor, setIsEcomVendor] = useState(Boolean(provider.is_ecom_vendor));
    const [ecomCommission, setEcomCommission] = useState(
        provider.ecom_commission_percent !== null && provider.ecom_commission_percent !== undefined
            ? String(provider.ecom_commission_percent)
            : ''
    );
    const [modeError, setModeError] = useState('');
    const [profileImgBroken, setProfileImgBroken] = useState(false);
    const [brokenDocs, setBrokenDocs] = useState<Record<string, boolean>>({});
    const providerImage =
        typeof provider.image === 'string' && provider.image
            ? provider.image
            : typeof provider.profile_image === 'string' && provider.profile_image
                ? provider.profile_image
                : '';
    const docs = rows(provider.kyc_documents).filter(d => typeof d.url === 'string' && d.url.length > 0);
    const imageUrls = docs.filter(d => Boolean(d.is_image)).map(d => String(d.url));
    const isVerified = Boolean(provider.is_verified);
    const hasKycRecord = Boolean(provider.kyc_id);
    const kycStatus = String(provider.kyc_status ?? 'not_submitted');

    const mutation = useMutation({
        mutationFn: (action: 'approve' | 'reject' | 'revoke') => {
            const body = new FormData();
            body.set('action', action);
            if (notes.trim()) body.set('admin_notes', notes.trim());
            return write(`services/providers/${provider.id}/verify/`, body);
        },
        onSuccess: async res => {
            if (res?.message) showToast(res.message);
            await qc.invalidateQueries({ queryKey: ['admin'] });
            onClose();
        },
    });

    const modesMutation = useMutation({
        mutationFn: () => {
            const body = new FormData();
            body.set('is_service_provider', isServiceProvider ? 'true' : 'false');
            body.set('is_ecom_vendor', isEcomVendor ? 'true' : 'false');
            body.set('ecom_commission_percent', ecomCommission.trim());
            return write(`services/providers/${provider.id}/modes/`, body);
        },
        onSuccess: async res => {
            setModeError('');
            if (res?.message) showToast(res.message);
            await qc.invalidateQueries({ queryKey: ['admin'] });
        },
        onError: err => setModeError(errorText(err)),
    });

    const providerDetails: Row = {
        ...provider,
        experience_label:
            provider.experience !== null && provider.experience !== undefined && provider.experience !== ''
                ? `${provider.experience} yrs`
                : '—',
    };

    const subtitleParts = [
        typeof provider.company_name === 'string' ? provider.company_name : '',
        typeof provider.location === 'string' ? provider.location : '',
        providerDetails.experience_label !== '—' ? String(providerDetails.experience_label) : '',
    ].filter(Boolean);

    return (
        <div className="modal-backdrop" role="dialog" aria-modal="true" onClick={onClose}>
            <div className="modal-card modal-card-wide" onClick={e => e.stopPropagation()}>
                <div className="detail-card-head">
                    <div className="detail-title-group">
                        {typeof provider.vendor_code === 'string' && provider.vendor_code && (
                            <span className="code-badge">{provider.vendor_code}</span>
                        )}
                        <h2>{text(provider.name)}</h2>
                        <Value v={kycStatus} kind="status" colKey="kyc_status" />
                    </div>
                    <button type="button" className="secondary" onClick={onClose}>
                        <X size={15} /> Close
                    </button>
                </div>

                <div className="detail-body modal-scroll-body">
                    <div className="provider-profile-banner">
                        {providerImage && !profileImgBroken ? (
                            <button
                                type="button"
                                className="thumb-btn"
                                title="View profile photo full screen"
                                onClick={() =>
                                    onOpenLightbox([providerImage], 0, `${text(provider.name)} — Profile photo`)
                                }
                            >
                                <img
                                    src={providerImage}
                                    alt={text(provider.name)}
                                    className="provider-photo-lg"
                                    onError={() => setProfileImgBroken(true)}
                                />
                            </button>
                        ) : (
                            <div className="provider-photo-empty" aria-hidden="true">
                                <User size={26} />
                            </div>
                        )}
                        <div className="provider-banner-meta">
                            <strong>{text(provider.name)}</strong>
                            {subtitleParts.length > 0 && (
                                <span className="muted fine">{subtitleParts.join(' · ')}</span>
                            )}
                            <span className="muted fine">
                                {providerImage && !profileImgBroken
                                    ? 'Click photo to preview full screen'
                                    : 'No profile photo uploaded yet'}
                                {docs.length > 0 ? ` · ${docs.length} KYC file${docs.length === 1 ? '' : 's'} attached` : ''}
                            </span>
                        </div>
                    </div>

                    <Details
                        data={providerDetails}
                        fields={[
                            { key: 'company_name', label: 'Business name' },
                            { key: 'phone', label: 'Phone' },
                            { key: 'email', label: 'Email' },
                            { key: 'location', label: 'Location / city' },
                            { key: 'experience_label', label: 'Experience' },
                            { key: 'is_active', label: 'Account status', kind: 'status' },
                            { key: 'date_joined', label: 'Joined', kind: 'date' },
                            { key: 'address', label: 'Address', wide: true },
                        ]}
                    />

                    <div className="kyc-section">
                        <div className="kyc-section-head">
                            <span className="return-items-label">Partner Capabilities &amp; Store Mode</span>
                        </div>
                        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 16, alignItems: 'center', marginTop: 8 }}>
                            <label style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
                                <input
                                    type="checkbox"
                                    checked={isServiceProvider}
                                    onChange={e => setIsServiceProvider(e.target.checked)}
                                    disabled={modesMutation.isPending}
                                />
                                <span>Service Provider</span>
                            </label>
                            <label style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
                                <input
                                    type="checkbox"
                                    checked={isEcomVendor}
                                    onChange={e => setIsEcomVendor(e.target.checked)}
                                    disabled={modesMutation.isPending}
                                />
                                <span>E-Commerce Vendor</span>
                            </label>
                            {isEcomVendor && (
                                <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                                    <span className="muted fine">E-Com Commission % (blank = default)</span>
                                    <input
                                        type="number"
                                        min="0"
                                        max="100"
                                        step="0.01"
                                        style={{ width: 96 }}
                                        value={ecomCommission}
                                        onChange={e => setEcomCommission(e.target.value)}
                                        placeholder="Global"
                                        disabled={modesMutation.isPending}
                                    />
                                </label>
                            )}
                            <button
                                type="button"
                                className="secondary"
                                disabled={modesMutation.isPending || (!isServiceProvider && !isEcomVendor)}
                                onClick={() => modesMutation.mutate()}
                            >
                                {modesMutation.isPending ? 'Saving...' : 'Save Capabilities'}
                            </button>
                        </div>
                        {!isServiceProvider && !isEcomVendor && (
                            <p role="alert" className="small-error" style={{ marginTop: 6 }}>
                                Select at least one capability (Service Provider or E-Commerce Vendor).
                            </p>
                        )}
                        {modeError && (
                            <p role="alert" className="small-error" style={{ marginTop: 6 }}>
                                {modeError}
                            </p>
                        )}
                    </div>

                    <div className="kyc-section">
                        <div className="kyc-section-head">
                            <span className="return-items-label">KYC verification & documents</span>
                        </div>

                        {docs.length > 0 ? (
                            <div className="kyc-docs-grid">
                                {docs.map(doc => {
                                    const url = String(doc.url);
                                    const docKey = String(doc.key ?? url);
                                    const label = text(doc.label);
                                    const isImage = Boolean(doc.is_image) && !brokenDocs[docKey];
                                    const imgIdx = imageUrls.indexOf(url);
                                    return (
                                        <div key={docKey} className="kyc-doc-card">
                                            <span className="kyc-doc-label">{label}</span>
                                            {isImage ? (
                                                <button
                                                    type="button"
                                                    className="thumb-btn kyc-doc-thumb-btn"
                                                    title={`View ${label} full screen`}
                                                    onClick={() =>
                                                        onOpenLightbox(
                                                            imageUrls,
                                                            imgIdx >= 0 ? imgIdx : 0,
                                                            `${text(provider.name)} — ${label}`
                                                        )
                                                    }
                                                >
                                                    <img
                                                        src={url}
                                                        alt={label}
                                                        className="kyc-doc-thumb"
                                                        onError={() =>
                                                            setBrokenDocs(prev => ({ ...prev, [docKey]: true }))
                                                        }
                                                    />
                                                </button>
                                            ) : (
                                                <a className="secondary kyc-file-link" href={url} target="_blank" rel="noreferrer">
                                                    <FileCheck2 size={15} /> Open file <ExternalLink size={13} />
                                                </a>
                                            )}
                                        </div>
                                    );
                                })}
                            </div>
                        ) : (
                            <p className="muted fine kyc-empty-note">No KYC documents submitted yet.</p>
                        )}

                        <Details
                            data={provider}
                            fields={[
                                { key: 'kyc_status', label: 'KYC status', kind: 'status' },
                                { key: 'id_type', label: 'ID document type' },
                                { key: 'id_number', label: 'ID number' },
                                { key: 'kyc_submitted_at', label: 'Submitted at', kind: 'date' },
                                { key: 'kyc_reviewed_at', label: 'Reviewed at', kind: 'date' },
                                { key: 'kyc_admin_notes', label: 'Admin notes', wide: true },
                            ]}
                        />
                    </div>

                    <label className="kyc-notes-field">
                        Verification / rejection notes (optional)
                        <textarea
                            rows={2}
                            value={notes}
                            onChange={e => setNotes(e.target.value)}
                            placeholder="Add approval note or rejection reason shown to the service provider"
                            disabled={mutation.isPending}
                        />
                    </label>

                    {mutation.isError && (
                        <p role="alert" className="small-error">
                            {errorText(mutation.error)}
                        </p>
                    )}
                </div>

                <div className="modal-footer">
                    {hasKycRecord && kycStatus !== 'rejected' && (
                        <button
                            type="button"
                            className="btn-reject"
                            disabled={mutation.isPending}
                            onClick={() => mutation.mutate('reject')}
                        >
                            <ShieldX size={15} />
                            {mutation.isPending ? 'Working…' : 'Reject KYC'}
                        </button>
                    )}
                    {isVerified ? (
                        <button
                            type="button"
                            className="btn-action btn-action-warn"
                            disabled={mutation.isPending}
                            onClick={() => mutation.mutate('revoke')}
                        >
                            {mutation.isPending ? 'Working…' : 'Revoke verification'}
                        </button>
                    ) : (
                        <button
                            type="button"
                            className="primary"
                            disabled={mutation.isPending}
                            onClick={() => mutation.mutate('approve')}
                        >
                            <ShieldCheck size={15} />
                            {mutation.isPending ? 'Verifying…' : 'Verify & approve'}
                        </button>
                    )}
                </div>
            </div>
        </div>
    );
}
