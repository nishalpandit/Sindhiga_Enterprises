"""Shared GST tax-invoice calculation and HTML rendering for e-commerce orders and service bookings."""

from decimal import Decimal, ROUND_HALF_UP
from html import escape
from .models import CustomerAddress, GlobalSettings


TWO_DP = Decimal('0.01')


def _q2(val):
    return Decimal(str(val or '0.00')).quantize(TWO_DP, rounding=ROUND_HALF_UP)


def _split_gst(amount, cgst_pct, sgst_pct, is_interstate=False, inclusive=True):
    """Return taxable, CGST, SGST, IGST, total tax, and grand total as rounded Decimals."""
    amt = max(Decimal('0.00'), _q2(amount))
    cgst_rate = max(Decimal('0.00'), _q2(cgst_pct))
    sgst_rate = max(Decimal('0.00'), _q2(sgst_pct))
    total_rate = cgst_rate + sgst_rate

    if amt <= Decimal('0.00') or total_rate <= Decimal('0.00'):
        return {
            'taxable_amount': amt,
            'cgst_percent': Decimal('0.00') if is_interstate else cgst_rate,
            'cgst_amount': Decimal('0.00'),
            'sgst_percent': Decimal('0.00') if is_interstate else sgst_rate,
            'sgst_amount': Decimal('0.00'),
            'igst_percent': total_rate if is_interstate else Decimal('0.00'),
            'igst_amount': Decimal('0.00'),
            'total_tax_amount': Decimal('0.00'),
            'grand_total': amt,
        }

    if inclusive:
        divisor = Decimal('1.00') + (total_rate / Decimal('100.00'))
        taxable = (amt / divisor).quantize(TWO_DP, rounding=ROUND_HALF_UP)
        total_tax = (amt - taxable).quantize(TWO_DP, rounding=ROUND_HALF_UP)
        grand_total = amt
    else:
        taxable = amt
        total_tax = (taxable * (total_rate / Decimal('100.00'))).quantize(TWO_DP, rounding=ROUND_HALF_UP)
        grand_total = (taxable + total_tax).quantize(TWO_DP, rounding=ROUND_HALF_UP)

    if is_interstate:
        return {
            'taxable_amount': taxable,
            'cgst_percent': Decimal('0.00'),
            'cgst_amount': Decimal('0.00'),
            'sgst_percent': Decimal('0.00'),
            'sgst_amount': Decimal('0.00'),
            'igst_percent': total_rate,
            'igst_amount': total_tax,
            'total_tax_amount': total_tax,
            'grand_total': grand_total,
        }

    cgst_amt = ((total_tax * cgst_rate) / total_rate).quantize(TWO_DP, rounding=ROUND_HALF_UP)
    sgst_amt = (total_tax - cgst_amt).quantize(TWO_DP, rounding=ROUND_HALF_UP)
    return {
        'taxable_amount': taxable,
        'cgst_percent': cgst_rate,
        'cgst_amount': cgst_amt,
        'sgst_percent': sgst_rate,
        'sgst_amount': sgst_amt,
        'igst_percent': Decimal('0.00'),
        'igst_amount': Decimal('0.00'),
        'total_tax_amount': total_tax,
        'grand_total': grand_total,
    }


def _seller_info(settings_obj):
    return {
        'legal_name': (settings_obj.gst_legal_name or settings_obj.site_title or 'Sindhiga Enterprises').strip(),
        'gstin': (settings_obj.gstin or '').strip(),
        'address': (settings_obj.gst_address or '').strip(),
        'state': (settings_obj.gst_state or 'Jharkhand').strip(),
        'state_code': (settings_obj.gst_state_code or '20').strip(),
        'email': settings_obj.contact_email or '',
        'phone': settings_obj.support_phone or '',
    }


def _states_differ(seller_state, buyer_state):
    s = (seller_state or '').strip().lower()
    b = (buyer_state or '').strip().lower()
    return bool(s and b and s != b)


def _tax_payload_to_floats(tax_dict):
    return {k: float(v) for k, v in tax_dict.items()}


def build_order_gst_invoice(order):
    """Build structured GST invoice breakdown for a ProductOrder."""
    settings_obj, _ = GlobalSettings.objects.get_or_create(pk=1)
    seller = _seller_info(settings_obj)

    cgst_pct = settings_obj.ecom_cgst_percent if settings_obj.ecom_cgst_percent is not None else settings_obj.cgst_percent
    sgst_pct = settings_obj.ecom_sgst_percent if settings_obj.ecom_sgst_percent is not None else settings_obj.sgst_percent
    inclusive = bool(settings_obj.gst_price_inclusive)
    buyer_state = (order.delivery_state or '').strip()
    is_interstate = _states_differ(seller['state'], buyer_state)

    raw_items = list(order.items.select_related('product').all())
    subtotal = _q2(order.items_subtotal)
    discount = _q2(order.coupon_discount)
    delivery_fee = _q2(order.delivery_fee)
    net_order_total = _q2(order.total_amount)
    taxable_basis = max(Decimal('0.00'), net_order_total)

    overall_tax = _split_gst(
        taxable_basis,
        cgst_pct,
        sgst_pct,
        is_interstate=is_interstate,
        inclusive=inclusive,
    )

    line_items = []
    for it in raw_items:
        line_total = _q2(it.total_price)
        line_tax = _split_gst(line_total, cgst_pct, sgst_pct, is_interstate=is_interstate, inclusive=inclusive)
        sku = it.product.sku if it.product_id and getattr(it.product, 'sku', None) else ''
        line_items.append({
            'title': it.product_title,
            'sku_hsn': sku or 'HSN-85',
            'quantity': int(it.quantity or 1),
            'unit': it.unit if hasattr(it, 'unit') and it.unit else (it.product.unit if it.product_id else '1 Unit'),
            'unit_price': float(_q2(it.unit_price)),
            'line_total': float(line_total),
            'taxable_amount': float(line_tax['taxable_amount']),
            'cgst_percent': float(line_tax['cgst_percent']),
            'cgst_amount': float(line_tax['cgst_amount']),
            'sgst_percent': float(line_tax['sgst_percent']),
            'sgst_amount': float(line_tax['sgst_amount']),
            'igst_percent': float(line_tax['igst_percent']),
            'igst_amount': float(line_tax['igst_amount']),
            'total_tax_amount': float(line_tax['total_tax_amount']),
        })

    addr_parts = [
        order.delivery_address_text,
        order.delivery_city,
        order.delivery_state,
        order.delivery_pincode,
    ]
    full_addr = ', '.join(str(p).strip() for p in addr_parts if p and str(p).strip())

    return {
        'document_type': 'TAX INVOICE',
        'source': 'ecommerce',
        'invoice_number': f"INV-{order.order_number}",
        'reference_number': order.order_number,
        'order_id': order.id,
        'invoice_date': order.created_at.strftime('%Y-%m-%d %H:%M') if order.created_at else '',
        'tax_type': 'IGST' if is_interstate else 'CGST+SGST',
        'price_inclusive': inclusive,
        'place_of_supply': buyer_state or seller['state'],
        'seller': seller,
        'buyer': {
            'name': order.customer_name,
            'phone': order.customer_phone,
            'address': full_addr,
            'city': order.delivery_city or '',
            'state': buyer_state,
            'pincode': order.delivery_pincode or '',
        },
        'payment': {
            'method': order.payment_method,
            'status': order.payment_status,
            'transaction_id': order.transaction_id or '',
        },
        'items': line_items,
        'summary': {
            'items_subtotal': float(subtotal),
            'coupon_code': order.coupon.code if order.coupon else None,
            'coupon_discount': float(discount),
            'delivery_fee': float(delivery_fee),
            **_tax_payload_to_floats(overall_tax),
        },
    }


def _infer_booking_buyer_state(booking):
    cust = getattr(booking, 'customer', None)
    if cust:
        addrs = CustomerAddress.objects.filter(user=cust)
        addr_txt = (booking.service_address or '').lower()
        for a in addrs:
            if a.state and a.state.strip().lower() in addr_txt:
                return a.state.strip()
        default_addr = addrs.filter(is_default=True).first() or addrs.first()
        if default_addr and default_addr.state:
            return default_addr.state.strip()
        prof = getattr(cust, 'user_profile', None)
        if prof and prof.state:
            return prof.state.strip()
    return ''


def build_booking_gst_invoice(booking):
    """Build structured GST invoice breakdown for a ServiceBooking."""
    settings_obj, _ = GlobalSettings.objects.get_or_create(pk=1)
    seller = _seller_info(settings_obj)

    cgst_pct = settings_obj.get_qs_cgst_percent()
    sgst_pct = settings_obj.get_qs_sgst_percent()
    inclusive = bool(settings_obj.gst_price_inclusive)

    buyer_state = _infer_booking_buyer_state(booking)
    is_interstate = _states_differ(seller['state'], buyer_state)

    base_total = _q2(booking.total_amount)
    extra = _q2(booking.additional_charges)
    gross_total = _q2(base_total + extra)

    overall_tax = _split_gst(
        gross_total,
        cgst_pct,
        sgst_pct,
        is_interstate=is_interstate,
        inclusive=inclusive,
    )

    cust = getattr(booking, 'customer', None)
    prof = getattr(cust, 'user_profile', None) if cust else None
    cust_name = (cust.get_full_name() or cust.username) if cust else 'Customer'
    cust_phone = getattr(prof, 'phone_number', '') or ''
    svc_title = booking.package_name or (booking.quick_service.title if booking.quick_service else 'Home Service')

    line_items = [
        {
            'title': svc_title,
            'sku_hsn': 'SAC-9987',
            'quantity': 1,
            'unit': 'Service',
            'unit_price': float(base_total),
            'line_total': float(gross_total),
            'taxable_amount': float(overall_tax['taxable_amount']),
            'cgst_percent': float(overall_tax['cgst_percent']),
            'cgst_amount': float(overall_tax['cgst_amount']),
            'sgst_percent': float(overall_tax['sgst_percent']),
            'sgst_amount': float(overall_tax['sgst_amount']),
            'igst_percent': float(overall_tax['igst_percent']),
            'igst_amount': float(overall_tax['igst_amount']),
            'total_tax_amount': float(overall_tax['total_tax_amount']),
        }
    ]

    return {
        'document_type': 'TAX INVOICE',
        'source': 'service',
        'invoice_number': f"INV-{booking.booking_number}",
        'reference_number': booking.booking_number,
        'booking_id': booking.id,
        'invoice_date': booking.created_at.strftime('%Y-%m-%d %H:%M') if booking.created_at else '',
        'tax_type': 'IGST' if is_interstate else 'CGST+SGST',
        'price_inclusive': inclusive,
        'place_of_supply': buyer_state or seller['state'],
        'seller': seller,
        'buyer': {
            'name': cust_name,
            'phone': cust_phone,
            'address': booking.service_address or '',
            'city': getattr(prof, 'city', '') or '',
            'state': buyer_state,
            'pincode': '',
        },
        'payment': {
            'method': (booking.payment_method or 'COD').upper(),
            'status': (booking.payment_status or 'pending').upper(),
            'transaction_id': booking.transaction_reference or '',
        },
        'items': line_items,
        'summary': {
            'service_amount': float(base_total),
            'additional_charges': float(extra),
            **_tax_payload_to_floats(overall_tax),
        },
    }


def compact_gst_summary(invoice):
    """Return compact GST invoice summary suitable for embedding in detail APIs."""
    summary = invoice.get('summary') or {}
    seller = invoice.get('seller') or {}
    return {
        'invoice_number': invoice.get('invoice_number'),
        'tax_type': invoice.get('tax_type'),
        'gstin': seller.get('gstin') or '',
        'place_of_supply': invoice.get('place_of_supply') or '',
        'price_inclusive': bool(invoice.get('price_inclusive', True)),
        'taxable_amount': summary.get('taxable_amount', 0.0),
        'cgst_percent': summary.get('cgst_percent', 0.0),
        'cgst_amount': summary.get('cgst_amount', 0.0),
        'sgst_percent': summary.get('sgst_percent', 0.0),
        'sgst_amount': summary.get('sgst_amount', 0.0),
        'igst_percent': summary.get('igst_percent', 0.0),
        'igst_amount': summary.get('igst_amount', 0.0),
        'total_tax_amount': summary.get('total_tax_amount', 0.0),
        'grand_total': summary.get('grand_total', 0.0),
    }


def _fmt_inr(val):
    try:
        return f"₹{float(val):,.2f}"
    except (ValueError, TypeError):
        return '₹0.00'


def render_gst_invoice_html(invoice):
    """Render a printable self-contained HTML GST Tax Invoice."""
    seller = invoice.get('seller') or {}
    buyer = invoice.get('buyer') or {}
    payment = invoice.get('payment') or {}
    summary = invoice.get('summary') or {}
    items = invoice.get('items') or []
    is_igst = invoice.get('tax_type') == 'IGST'

    rows_html = []
    for idx, item in enumerate(items, 1):
        tax_cells = (
            f"<td style='text-align:right'>{_fmt_inr(item.get('igst_amount'))} ({item.get('igst_percent', 0):.1f}%)</td>"
            if is_igst
            else (
                f"<td style='text-align:right'>{_fmt_inr(item.get('cgst_amount'))} ({item.get('cgst_percent', 0):.1f}%)</td>"
                f"<td style='text-align:right'>{_fmt_inr(item.get('sgst_amount'))} ({item.get('sgst_percent', 0):.1f}%)</td>"
            )
        )
        rows_html.append(
            f"<tr>"
            f"<td>{idx}</td>"
            f"<td>{escape(str(item.get('title') or ''))}</td>"
            f"<td>{escape(str(item.get('sku_hsn') or ''))}</td>"
            f"<td style='text-align:center'>{escape(str(item.get('quantity') or 1))}</td>"
            f"<td style='text-align:right'>{_fmt_inr(item.get('taxable_amount'))}</td>"
            f"{tax_cells}"
            f"<td style='text-align:right'><strong>{_fmt_inr(item.get('line_total'))}</strong></td>"
            f"</tr>"
        )

    tax_headers = (
        "<th style='text-align:right'>IGST</th>"
        if is_igst
        else "<th style='text-align:right'>CGST</th><th style='text-align:right'>SGST</th>"
    )
    tax_rows = (
        f"<div class='tot-row'><span>IGST ({summary.get('igst_percent', 0):.2f}%)</span><span>{_fmt_inr(summary.get('igst_amount'))}</span></div>"
        if is_igst
        else (
            f"<div class='tot-row'><span>CGST ({summary.get('cgst_percent', 0):.2f}%)</span><span>{_fmt_inr(summary.get('cgst_amount'))}</span></div>"
            f"<div class='tot-row'><span>SGST ({summary.get('sgst_percent', 0):.2f}%)</span><span>{_fmt_inr(summary.get('sgst_amount'))}</span></div>"
        )
    )
    extra_rows = ''
    if invoice.get('source') == 'ecommerce':
        if summary.get('coupon_discount', 0):
            extra_rows += f"<div class='tot-row'><span>Coupon Discount</span><span>-{_fmt_inr(summary.get('coupon_discount'))}</span></div>"
        extra_rows += f"<div class='tot-row'><span>Delivery Fee</span><span>{_fmt_inr(summary.get('delivery_fee'))}</span></div>"
    elif summary.get('additional_charges', 0):
        extra_rows += f"<div class='tot-row'><span>Additional Charges</span><span>{_fmt_inr(summary.get('additional_charges'))}</span></div>"

    gstin_line = f"<div><strong>GSTIN:</strong> {escape(seller['gstin'])}</div>" if seller.get('gstin') else "<div><strong>GSTIN:</strong> Unregistered / Pending</div>"
    inclusive_note = "Prices are inclusive of GST" if invoice.get('price_inclusive') else "GST added on taxable value"

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>{escape(str(invoice.get('invoice_number') or 'GST Invoice'))}</title>
<style>
  body {{ font-family: Inter, Arial, sans-serif; color: #0f172a; margin: 28px; font-size: 13px; }}
  .head {{ display: flex; justify-content: space-between; border-bottom: 2px solid #822438; padding-bottom: 14px; margin-bottom: 18px; }}
  .brand {{ font-size: 20px; font-weight: 800; color: #822438; }}
  .doc-badge {{ display: inline-block; margin-top: 4px; padding: 2px 8px; border-radius: 4px; background: #fdf2f4; color: #822438; font-weight: 700; font-size: 11px; }}
  .meta {{ text-align: right; line-height: 1.6; }}
  .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-bottom: 18px; }}
  .box {{ border: 1px solid #e2e8f0; border-radius: 8px; padding: 12px 14px; background: #f8fafc; line-height: 1.55; }}
  .box h4 {{ margin: 0 0 6px; font-size: 11px; text-transform: uppercase; color: #64748b; }}
  table {{ width: 100%; border-collapse: collapse; margin-bottom: 18px; }}
  th {{ background: #f1f5f9; text-align: left; padding: 8px 10px; font-size: 11px; text-transform: uppercase; color: #475569; border-bottom: 1px solid #cbd5e1; }}
  td {{ padding: 8px 10px; border-bottom: 1px solid #e2e8f0; }}
  .totals {{ width: 320px; margin-left: auto; border-top: 1px solid #cbd5e1; padding-top: 10px; }}
  .tot-row {{ display: flex; justify-content: space-between; padding: 4px 0; }}
  .tot-grand {{ font-size: 15px; font-weight: 800; color: #822438; border-top: 1px solid #cbd5e1; margin-top: 6px; padding-top: 8px; }}
  .foot {{ margin-top: 18px; font-size: 11px; color: #64748b; }}
</style>
</head>
<body>
  <div class="head">
    <div>
      <div class="brand">{escape(str(seller.get('legal_name') or 'Sindhiga Enterprises'))}</div>
      <div class="doc-badge">{escape(str(invoice.get('document_type') or 'TAX INVOICE'))}</div>
      {gstin_line}
      <div>{escape(str(seller.get('address') or ''))}</div>
    </div>
    <div class="meta">
      <div><strong>Invoice No:</strong> {escape(str(invoice.get('invoice_number') or ''))}</div>
      <div><strong>Reference:</strong> {escape(str(invoice.get('reference_number') or ''))}</div>
      <div><strong>Date:</strong> {escape(str(invoice.get('invoice_date') or ''))}</div>
      <div><strong>Place of Supply:</strong> {escape(str(invoice.get('place_of_supply') or ''))}</div>
    </div>
  </div>
  <div class="grid">
    <div class="box">
      <h4>Billed To (Customer)</h4>
      <div><strong>{escape(str(buyer.get('name') or 'Customer'))}</strong></div>
      <div>{escape(str(buyer.get('phone') or ''))}</div>
      <div>{escape(str(buyer.get('address') or ''))}</div>
    </div>
    <div class="box">
      <h4>Payment &amp; Tax Summary</h4>
      <div><strong>Method:</strong> {escape(str(payment.get('method') or ''))}</div>
      <div><strong>Status:</strong> {escape(str(payment.get('status') or ''))}</div>
      {f"<div><strong>Transaction ID:</strong> {escape(str(payment['transaction_id']))}</div>" if payment.get('transaction_id') else ""}
      <div><strong>Tax Mode:</strong> {escape(str(invoice.get('tax_type') or 'CGST+SGST'))} ({inclusive_note})</div>
    </div>
  </div>
  <table>
    <thead>
      <tr>
        <th>#</th>
        <th>Description</th>
        <th>HSN/SAC</th>
        <th style="text-align:center">Qty</th>
        <th style="text-align:right">Taxable</th>
        {tax_headers}
        <th style="text-align:right">Total</th>
      </tr>
    </thead>
    <tbody>{''.join(rows_html)}</tbody>
  </table>
  <div class="totals">
    {extra_rows}
    <div class="tot-row"><span>Taxable Value</span><span>{_fmt_inr(summary.get('taxable_amount'))}</span></div>
    {tax_rows}
    <div class="tot-row"><span>Total GST</span><span>{_fmt_inr(summary.get('total_tax_amount'))}</span></div>
    <div class="tot-row tot-grand"><span>Grand Total</span><span>{_fmt_inr(summary.get('grand_total'))}</span></div>
  </div>
  <div class="foot">This is a computer-generated GST tax invoice ({inclusive_note}).</div>
</body>
</html>"""
