import { money, obj, rows, text, type Row } from '../api';

function escapeHtml(val: unknown): string {
    return String(val ?? '')
        .replaceAll('&', '&amp;')
        .replaceAll('<', '&lt;')
        .replaceAll('>', '&gt;')
        .replaceAll('"', '&quot;')
        .replaceAll("'", '&#39;');
}

function renderTaxSummaryRows(gstInvoice: Row): string {
    const summary = obj(gstInvoice.summary);
    const isIgst = String(gstInvoice.tax_type ?? '') === 'IGST';
    const taxTypeLabel = isIgst
        ? `<div class="tot-row"><span>IGST (${Number(summary.igst_percent ?? 0).toFixed(2)}%)</span><span>${escapeHtml(money(summary.igst_amount))}</span></div>`
        : `
            <div class="tot-row"><span>CGST (${Number(summary.cgst_percent ?? 0).toFixed(2)}%)</span><span>${escapeHtml(money(summary.cgst_amount))}</span></div>
            <div class="tot-row"><span>SGST (${Number(summary.sgst_percent ?? 0).toFixed(2)}%)</span><span>${escapeHtml(money(summary.sgst_amount))}</span></div>
        `;
    return `
        <div class="tot-row"><span>Taxable Value</span><span>${escapeHtml(money(summary.taxable_amount))}</span></div>
        ${taxTypeLabel}
        <div class="tot-row"><span>Total GST</span><span>${escapeHtml(money(summary.total_tax_amount))}</span></div>
    `;
}

export function printOrderInvoice(order: Row, items: Row[]) {
    const win = window.open('', '_blank', 'width=880,height=740');
    if (!win) return;

    const gstInvoice = obj(order.gst_invoice);
    const hasGst = Boolean(gstInvoice.invoice_number);
    const seller = obj(gstInvoice.seller);
    const summary = obj(gstInvoice.summary);
    const gstItems = rows(gstInvoice.items);
    const isIgst = String(gstInvoice.tax_type ?? '') === 'IGST';

    const rowsHtml = (hasGst && gstItems.length > 0 ? gstItems : items).map((it, idx) => {
        if (hasGst && gstItems.length > 0) {
            const taxCols = isIgst
                ? `<td style="text-align:right">${escapeHtml(money(it.igst_amount))} (${Number(it.igst_percent ?? 0).toFixed(1)}%)</td>`
                : `<td style="text-align:right">${escapeHtml(money(it.cgst_amount))} (${Number(it.cgst_percent ?? 0).toFixed(1)}%)</td>
                   <td style="text-align:right">${escapeHtml(money(it.sgst_amount))} (${Number(it.sgst_percent ?? 0).toFixed(1)}%)</td>`;
            return `
                <tr>
                    <td>${idx + 1}</td>
                    <td>${escapeHtml(text(it.title))}</td>
                    <td>${escapeHtml(text(it.sku_hsn))}</td>
                    <td style="text-align:center">${escapeHtml(text(it.quantity))} ${escapeHtml(it.unit ? String(it.unit) : '')}</td>
                    <td style="text-align:right">${escapeHtml(money(it.taxable_amount))}</td>
                    ${taxCols}
                    <td style="text-align:right"><strong>${escapeHtml(money(it.line_total))}</strong></td>
                </tr>
            `;
        }
        return `
            <tr>
                <td>${idx + 1}</td>
                <td>${escapeHtml(text(it.product_title))}</td>
                <td>—</td>
                <td style="text-align:center">${escapeHtml(text(it.quantity))} ${escapeHtml(it.unit ? String(it.unit) : '')}</td>
                <td style="text-align:right">${escapeHtml(money(it.unit_price))}</td>
                <td style="text-align:right">—</td>
                <td style="text-align:right">—</td>
                <td style="text-align:right"><strong>${escapeHtml(money(it.total_price))}</strong></td>
            </tr>
        `;
    }).join('');

    const addrParts = [
        order.delivery_address_text,
        order.delivery_city,
        order.delivery_state,
        order.delivery_pincode,
    ].filter(Boolean).map(escapeHtml).join(', ');

    const taxHeaders = hasGst && gstItems.length > 0 && isIgst
        ? `<th style="text-align:right">IGST</th>`
        : `<th style="text-align:right">CGST</th><th style="text-align:right">SGST</th>`;

    const html = `<!doctype html>
<html>
<head>
<meta charset="utf-8" />
<title>${escapeHtml(hasGst ? text(gstInvoice.invoice_number) : `Invoice ${text(order.order_number)}`)}</title>
<style>
  body { font-family: Inter, Arial, sans-serif; color: #0f172a; margin: 32px; font-size: 13px; }
  .head { display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 2px solid #822438; padding-bottom: 16px; margin-bottom: 20px; }
  .brand { font-size: 22px; font-weight: 800; color: #822438; }
  .badge { display: inline-block; margin-top: 4px; padding: 2px 8px; border-radius: 4px; background: #fdf2f4; color: #822438; font-weight: 700; font-size: 11px; }
  .meta { text-align: right; line-height: 1.6; }
  .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; margin-bottom: 22px; }
  .box { border: 1px solid #e2e8f0; border-radius: 8px; padding: 12px 14px; background: #f8fafc; line-height: 1.55; }
  .box h4 { margin: 0 0 6px; font-size: 11px; text-transform: uppercase; letter-spacing: .5px; color: #64748b; }
  table { width: 100%; border-collapse: collapse; margin-bottom: 20px; }
  th { background: #f1f5f9; text-align: left; padding: 9px 10px; font-size: 11px; text-transform: uppercase; color: #475569; border-bottom: 1px solid #cbd5e1; }
  td { padding: 9px 10px; border-bottom: 1px solid #e2e8f0; }
  .totals { width: 320px; margin-left: auto; border-top: 1px solid #cbd5e1; padding-top: 10px; }
  .tot-row { display: flex; justify-content: space-between; padding: 4px 0; }
  .tot-grand { font-size: 15px; font-weight: 800; color: #822438; border-top: 1px solid #cbd5e1; margin-top: 6px; padding-top: 8px; }
  @media print { button { display: none; } body { margin: 16px; } }
</style>
</head>
<body>
  <div class="head">
    <div>
      <div class="brand">${escapeHtml(hasGst ? text(seller.legal_name) : 'Elec Mart')}</div>
      <div class="badge">${hasGst ? 'TAX INVOICE (GST)' : 'E-Commerce Order Invoice'}</div>
      ${seller.gstin ? `<div><strong>GSTIN:</strong> ${escapeHtml(text(seller.gstin))}</div>` : ''}
      ${seller.address ? `<div>${escapeHtml(text(seller.address))}</div>` : ''}
    </div>
    <div class="meta">
      <div><strong>Invoice No:</strong> ${escapeHtml(hasGst ? text(gstInvoice.invoice_number) : text(order.order_number))}</div>
      <div><strong>Order No:</strong> ${escapeHtml(text(order.order_number))}</div>
      <div><strong>Date:</strong> ${escapeHtml(String(order.created_at ?? '').slice(0, 16).replace('T', ' '))}</div>
      ${hasGst ? `<div><strong>Place of Supply:</strong> ${escapeHtml(text(gstInvoice.place_of_supply))}</div>` : ''}
    </div>
  </div>
  <div class="grid">
    <div class="box">
      <h4>Billed &amp; Delivered To</h4>
      <div><strong>${escapeHtml(text(order.customer_name))}</strong></div>
      <div>${escapeHtml(text(order.customer_phone))}</div>
      <div>${addrParts}</div>
    </div>
    <div class="box">
      <h4>Payment &amp; Fulfillment</h4>
      <div><strong>Payment Method:</strong> ${escapeHtml(text(order.payment_method))}</div>
      <div><strong>Payment Status:</strong> ${escapeHtml(text(order.payment_status))}</div>
      ${order.transaction_id ? `<div><strong>Transaction ID:</strong> ${escapeHtml(text(order.transaction_id))}</div>` : ''}
      <div><strong>Tax Mode:</strong> ${escapeHtml(hasGst ? text(gstInvoice.tax_type) : 'Standard')}</div>
    </div>
  </div>
  <table>
    <thead>
      <tr>
        <th>#</th>
        <th>Product</th>
        <th>SKU / HSN</th>
        <th style="text-align:center">Qty</th>
        <th style="text-align:right">${hasGst ? 'Taxable' : 'Unit Price'}</th>
        ${taxHeaders}
        <th style="text-align:right">Total</th>
      </tr>
    </thead>
    <tbody>${rowsHtml}</tbody>
  </table>
  <div class="totals">
    <div class="tot-row"><span>Items Subtotal</span><span>${escapeHtml(money(order.items_subtotal))}</span></div>
    ${Number(order.coupon_discount ?? 0) > 0 ? `<div class="tot-row"><span>Coupon Discount</span><span>-${escapeHtml(money(order.coupon_discount))}</span></div>` : ''}
    <div class="tot-row"><span>Delivery Fee</span><span>${escapeHtml(money(order.delivery_fee))}</span></div>
    ${hasGst ? renderTaxSummaryRows(gstInvoice) : ''}
    <div class="tot-row tot-grand"><span>Grand Total</span><span>${escapeHtml(money(hasGst ? summary.grand_total : order.total_amount))}</span></div>
  </div>
  <script>window.onload = function() { window.print(); };</script>
</body>
</html>`;

    win.document.open();
    win.document.write(html);
    win.document.close();
}

export function printBookingReceipt(b: Row) {
    const win = window.open('', '_blank', 'width=840,height=700');
    if (!win) return;

    const gstInvoice = obj(b.gst_invoice);
    const hasGst = Boolean(gstInvoice.invoice_number);
    const seller = obj(gstInvoice.seller);
    const summary = obj(gstInvoice.summary);

    const html = `<!doctype html>
<html>
<head>
<meta charset="utf-8" />
<title>${escapeHtml(hasGst ? text(gstInvoice.invoice_number) : `Receipt ${text(b.booking_number)}`)}</title>
<style>
  body { font-family: Inter, Arial, sans-serif; color: #0f172a; margin: 32px; font-size: 13px; }
  .head { display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 2px solid #822438; padding-bottom: 16px; margin-bottom: 20px; }
  .brand { font-size: 22px; font-weight: 800; color: #822438; }
  .badge { display: inline-block; margin-top: 4px; padding: 2px 8px; border-radius: 4px; background: #fdf2f4; color: #822438; font-weight: 700; font-size: 11px; }
  .meta { text-align: right; line-height: 1.6; }
  .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-bottom: 20px; }
  .box { border: 1px solid #e2e8f0; border-radius: 8px; padding: 12px 14px; background: #f8fafc; line-height: 1.6; }
  .box h4 { margin: 0 0 6px; font-size: 11px; text-transform: uppercase; letter-spacing: .5px; color: #64748b; }
  .totals { width: 320px; margin-left: auto; border-top: 1px solid #cbd5e1; padding-top: 10px; margin-top: 16px; }
  .tot-row { display: flex; justify-content: space-between; padding: 4px 0; }
  .tot-grand { font-size: 15px; font-weight: 800; color: #822438; border-top: 1px solid #cbd5e1; margin-top: 6px; padding-top: 8px; }
  .total-card { border: 1px solid #e2e8f0; border-radius: 8px; padding: 14px 16px; display: flex; justify-content: space-between; align-items: center; background: #fdf6f7; }
  .total-val { font-size: 20px; font-weight: 800; color: #822438; }
  @media print { body { margin: 16px; } }
</style>
</head>
<body>
  <div class="head">
    <div>
      <div class="brand">${escapeHtml(hasGst ? text(seller.legal_name) : 'Elec Mart')}</div>
      <div class="badge">${hasGst ? 'SERVICE TAX INVOICE (GST · SAC 9987)' : 'Home Service Booking Receipt'}</div>
      ${seller.gstin ? `<div><strong>GSTIN:</strong> ${escapeHtml(text(seller.gstin))}</div>` : ''}
      ${seller.address ? `<div>${escapeHtml(text(seller.address))}</div>` : ''}
    </div>
    <div class="meta">
      <div><strong>Invoice No:</strong> ${escapeHtml(hasGst ? text(gstInvoice.invoice_number) : text(b.booking_number))}</div>
      <div><strong>Booking ID:</strong> ${escapeHtml(text(b.booking_number))}</div>
      <div><strong>Booked At:</strong> ${escapeHtml(String(b.created_at ?? '').slice(0, 16).replace('T', ' '))}</div>
      ${hasGst ? `<div><strong>Place of Supply:</strong> ${escapeHtml(text(gstInvoice.place_of_supply))}</div>` : ''}
    </div>
  </div>
  <div class="grid">
    <div class="box">
      <h4>Service &amp; Schedule</h4>
      <div><strong>${escapeHtml(text(b.service_title))}</strong></div>
      <div>Package: ${escapeHtml(text(b.package_name))}</div>
      <div>Date: ${escapeHtml(text(b.scheduled_date))}</div>
      <div>Slot: ${escapeHtml(text(b.time_slot))}</div>
    </div>
    <div class="box">
      <h4>Customer &amp; Technician</h4>
      <div><strong>Customer:</strong> ${escapeHtml(text(b.customer))}</div>
      <div>Phone: ${escapeHtml(text(b.customer_phone))}</div>
      <div>Address: ${escapeHtml(text(b.service_address))}</div>
      <div><strong>Technician:</strong> ${escapeHtml(text(b.provider) === '—' ? 'Unassigned' : text(b.provider))}</div>
    </div>
  </div>
  <div class="total-card">
    <div>
      <div><strong>Payment Method:</strong> ${escapeHtml(text(b.payment_method))}</div>
      <div><strong>Payment Status:</strong> ${escapeHtml(text(b.payment_status))}</div>
    </div>
    <div class="total-val">${escapeHtml(money(hasGst ? summary.grand_total : b.total_amount))}</div>
  </div>
  ${hasGst ? `<div class="totals">
    <div class="tot-row"><span>Service Charge</span><span>${escapeHtml(money(b.total_amount))}</span></div>
    ${Number(b.additional_charges ?? 0) > 0 ? `<div class="tot-row"><span>Additional Charges</span><span>${escapeHtml(money(b.additional_charges))}</span></div>` : ''}
    ${renderTaxSummaryRows(gstInvoice)}
    <div class="tot-row tot-grand"><span>Grand Total</span><span>${escapeHtml(money(summary.grand_total))}</span></div>
  </div>` : ''}
  <script>window.onload = function() { window.print(); };</script>
</body>
</html>`;

    win.document.open();
    win.document.write(html);
    win.document.close();
}
