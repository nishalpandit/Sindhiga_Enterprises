import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';
import { itemImages, money, obj, rows, text } from '../api';
import { href, useData } from '../lib/portal';
import { Details } from '../components/Details';
import { ErrorState, Loading } from '../components/Feedback';
import { ImageLightbox, ThumbStrip } from '../components/ImageLightbox';
import { Action } from '../components/RowActions';
import { Table, Value } from '../components/Table';

export function OrderDetail() {
    const { id } = useParams();
    const q = useData(`ecom/orders/${id}`);
    const [lightbox, setLightbox] = useState<{ images: string[]; index: number; title: string } | null>(null);
    const data = q.data ?? {};
    const order = obj(data.order);
    const itemRows = rows(data.items);

    if (q.isPending) return <Loading />;
    if (q.isError) return <ErrorState error={q.error} />;

    return (
        <div className="detail-stack">
            <section className="panel">
                <div className="detail-card-head">
                    <div className="detail-title-group">
                        <span className="code-badge">{text(order.order_number)}</span>
                        <h2>Order details</h2>
                    </div>
                    <div className="toolbar-actions">
                        {['PENDING', 'CONFIRMED'].includes(String(order.order_status)) && (
                            <Action path={`ecom/orders/${id}/pack`} label="Mark packed" />
                        )}
                        <Link className="secondary" to={href('ecom/orders')}>
                            <ArrowLeft size={15} /> Orders
                        </Link>
                    </div>
                </div>
                <div className="detail-body">
                    <Details
                        data={order}
                        fields={[
                            { key: 'customer_name', label: 'Customer' },
                            { key: 'customer_phone', label: 'Phone' },
                            { key: 'delivery_address_text', label: 'Delivery address' },
                            { key: 'order_status', label: 'Order status', kind: 'status' },
                            { key: 'payment_method', label: 'Payment method' },
                            { key: 'payment_status', label: 'Payment status', kind: 'status' },
                            { key: 'delivery_partner', label: 'Delivery partner' },
                            { key: 'delivery_assignment_status', label: 'Assignment', kind: 'status' },
                            { key: 'total_amount', label: 'Total amount', kind: 'money' },
                        ]}
                    />
                </div>
            </section>

            <section className="panel">
                <div className="panel-toolbar compact">
                    <div className="toolbar-meta">
                        <strong>Order items</strong>
                        <span className="count-pill">{itemRows.length}</span>
                    </div>
                    <div className="order-totals">
                        <span>Subtotal: <strong>{money(order.items_subtotal)}</strong></span>
                        <span>Delivery: <strong>{money(order.delivery_fee)}</strong></span>
                        <span>Total: <strong className="amount-highlight">{money(order.total_amount)}</strong></span>
                    </div>
                </div>
                <Table
                    data={itemRows}
                    columns={[
                        { key: 'product_title', label: 'Product' },
                        { key: 'unit_price', label: 'Unit price', kind: 'money' },
                        { key: 'quantity', label: 'Quantity' },
                        { key: 'total_price', label: 'Total', kind: 'money' },
                    ]}
                    renderCell={(r, c) => {
                        if (c.key === 'product_title') {
                            const imgs = itemImages(r);
                            return (
                                <div className="order-item-cell">
                                    <ThumbStrip
                                        images={imgs}
                                        alt={text(r.product_title)}
                                        onOpen={i => setLightbox({ images: imgs, index: i, title: text(r.product_title) })}
                                    />
                                    <strong className="cell-primary">{text(r.product_title)}</strong>
                                </div>
                            );
                        }
                        if (c.kind) return <Value v={r[c.key]} kind={c.kind} colKey={c.key} />;
                        return <>{text(r[c.key])}</>;
                    }}
                />
            </section>

            {lightbox && (
                <ImageLightbox
                    images={lightbox.images}
                    initialIndex={lightbox.index}
                    title={lightbox.title}
                    onClose={() => setLightbox(null)}
                />
            )}
        </div>
    );
}
