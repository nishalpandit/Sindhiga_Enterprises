import { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { UserCheck, X } from 'lucide-react';
import { errorText, rows, text, write, type Data, type Row } from '../api';
import { showToast } from '../lib/portal';
import { Details } from './Details';
import { Value } from './Table';

export function ServiceBookingModal({
    booking,
    data,
    onClose,
}: {
    booking: Row;
    data: Data;
    onClose: () => void;
}) {
    const qc = useQueryClient();
    const providers = rows(data.available_providers);
    const currentVendorId = booking.vendor_id ? String(booking.vendor_id) : '';
    const [providerId, setProviderId] = useState(currentVendorId);
    const canAssign = ['pending', 'rejected', 'assigned'].includes(String(booking.status ?? ''));

    const assignMutation = useMutation({
        mutationFn: () => {
            const body = new FormData();
            body.set('provider_id', providerId);
            return write(`services/bookings/${booking.id}/assign/`, body);
        },
        onSuccess: async res => {
            if (res?.message) showToast(res.message);
            await qc.invalidateQueries({ queryKey: ['admin'] });
            onClose();
        },
    });

    return (
        <div className="modal-backdrop" role="dialog" aria-modal="true" onClick={onClose}>
            <div className="modal-card modal-card-wide" onClick={e => e.stopPropagation()}>
                <div className="detail-card-head">
                    <div className="detail-title-group">
                        <span className="code-badge">{text(booking.booking_number)}</span>
                        <h2>{text(booking.service_title)}</h2>
                        <Value v={booking.status} kind="status" colKey="status" />
                    </div>
                    <button type="button" className="secondary" onClick={onClose}>
                        <X size={15} /> Close
                    </button>
                </div>

                <div className="detail-body modal-scroll-body">
                    <Details
                        data={booking}
                        fields={[
                            { key: 'package_name', label: 'Package' },
                            { key: 'customer', label: 'Customer' },
                            { key: 'customer_phone', label: 'Customer phone' },
                            { key: 'provider', label: 'Assigned provider' },
                            { key: 'scheduled_date', label: 'Scheduled date', kind: 'date' },
                            { key: 'time_slot', label: 'Time slot' },
                            { key: 'total_amount', label: 'Total amount', kind: 'money' },
                            { key: 'payment_method', label: 'Payment method' },
                            { key: 'payment_status', label: 'Payment status', kind: 'status' },
                            { key: 'created_at', label: 'Booked at', kind: 'date' },
                            { key: 'service_address', label: 'Service address', wide: true },
                            { key: 'customer_notes', label: 'Customer notes', wide: true },
                            { key: 'rejection_reason', label: 'Rejection reason', wide: true },
                        ]}
                    />

                    {canAssign && (
                        <form
                            className="product-quick-stock"
                            onSubmit={e => {
                                e.preventDefault();
                                if (providerId) assignMutation.mutate();
                            }}
                        >
                            <label className="product-quick-stock-label" style={{ flex: '1 1 240px' }}>
                                <span>{booking.vendor_id ? 'Reassign service provider' : 'Assign service provider'}</span>
                                <select
                                    value={providerId}
                                    required
                                    disabled={assignMutation.isPending}
                                    onChange={e => setProviderId(e.target.value)}
                                >
                                    <option value="">Select active provider</option>
                                    {providers.map(p => (
                                        <option key={String(p.id)} value={String(p.id)}>
                                            {text(p.name ?? p.username)}
                                        </option>
                                    ))}
                                </select>
                            </label>
                            <button
                                className="primary"
                                disabled={assignMutation.isPending || !providerId}
                            >
                                <UserCheck size={14} />
                                {assignMutation.isPending
                                    ? 'Saving…'
                                    : booking.vendor_id
                                        ? 'Reassign provider'
                                        : 'Assign provider'}
                            </button>
                            {assignMutation.isError && (
                                <span role="alert" className="small-error">{errorText(assignMutation.error)}</span>
                            )}
                        </form>
                    )}
                </div>

                <div className="modal-footer">
                    <button type="button" className="secondary" onClick={onClose}>Close</button>
                </div>
            </div>
        </div>
    );
}
