"""Shared multi-vendor e-commerce helpers for sub-order splitting, syncing, and seller payouts."""

import re
import secrets
from decimal import Decimal, ROUND_HALF_UP
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .models import (
    GlobalSettings,
    Product,
    SellerOrder,
    VendorWallet,
    WalletTransaction,
)


def generate_product_sku(title: str, brand: str = '', category=None) -> str:
    """Generate a concise uppercase AAA-BBB-XXX SKU matching catalog conventions."""
    source_brand = (brand or '').strip()
    if not source_brand or source_brand.lower() == 'elec mart':
        source_brand = (title or '').strip()
    brand_letters = re.sub(r'[^A-Za-z]', '', source_brand).upper()
    brand_code = (brand_letters[:3] or 'ELM').ljust(3, 'X')

    cat_source = getattr(category, 'name', '') if category else ''
    cat_letters = re.sub(r'[^A-Za-z]', '', cat_source or title or '').upper()
    cat_code = (cat_letters[:3] or 'PRD').ljust(3, 'X')

    for _ in range(25):
        suffix = secrets.token_hex(2).upper()[:3]
        candidate = f"{brand_code}-{cat_code}-{suffix}"
        if not Product.objects.filter(sku__iexact=candidate).exists():
            return candidate
    return f"{brand_code}-{cat_code}-{secrets.token_hex(3).upper()}"


def _q2(val) -> Decimal:
    return Decimal(str(val or '0.00')).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def _parse_bool_flag(val, default=False):
    if isinstance(val, bool):
        return val
    if val is None:
        return default
    s = str(val).strip().lower()
    if s in ('true', '1', 'yes', 'on'):
        return True
    if s in ('false', '0', 'no', 'off'):
        return False
    return default


def parse_vendor_modes(data, default_service=True, default_ecom=False):
    """Resolve (is_service_provider, is_ecom_vendor, error_msg) from signup/profile payloads."""
    raw_mode = (
        data.get('partner_mode')
        or data.get('vendor_mode')
        or data.get('account_mode')
        or data.get('role_option')
        or ''
    )
    mode = str(raw_mode).strip().lower().replace(' ', '_').replace('-', '_')
    has_sp = 'is_service_provider' in data
    has_ev = 'is_ecom_vendor' in data

    if mode:
        if mode in ('both', 'all', 'service_and_vendor', 'vendor_and_service'):
            return True, True, None
        if mode in ('service', 'service_provider', 'services'):
            return True, False, None
        if mode in ('vendor', 'ecom', 'ecom_vendor', 'ecommerce', 'ecommerce_vendor', 'seller'):
            return False, True, None
        return None, None, "partner_mode must be 'service_provider', 'ecom_vendor', or 'both'."

    if has_sp or has_ev:
        is_sp = _parse_bool_flag(data.get('is_service_provider'), default=default_service) if has_sp else default_service
        is_ev = _parse_bool_flag(data.get('is_ecom_vendor'), default=default_ecom) if has_ev else default_ecom
        if not is_sp and not is_ev:
            return None, None, 'Select at least one option: Service Provider, E-Commerce Vendor, or Both.'
        return is_sp, is_ev, None

    return default_service, default_ecom, None


def partner_modes_list(vp) -> list:
    if not vp:
        return ['service_provider']
    modes = []
    if getattr(vp, 'is_service_provider', True):
        modes.append('service_provider')
    if getattr(vp, 'is_ecom_vendor', False):
        modes.append('ecom_vendor')
    return modes


def approved_catalog_q() -> Q:
    """Customer-visible e-commerce products must be admin-approved and from active e-com vendors (or platform)."""
    return Q(approval_status='approved') & (
        Q(seller__isnull=True)
        | (Q(seller__is_active=True) & Q(seller__vendor_profile__is_ecom_vendor=True))
        | (Q(seller__is_active=True) & Q(seller__seller_profile__isnull=False))
    )


def effective_seller_commission_percent(seller, settings_obj=None) -> Decimal:
    """Resolve vendor-specific commission override or platform e-commerce default."""
    if seller is not None:
        vp = getattr(seller, 'vendor_profile', None)
        if vp and vp.ecom_commission_percent is not None:
            return _q2(vp.ecom_commission_percent)
        sp = getattr(seller, 'seller_profile', None)
        if sp and sp.commission_percent is not None:
            return _q2(sp.commission_percent)
    if settings_obj is None:
        settings_obj = GlobalSettings.objects.first()
    if settings_obj and settings_obj.ecom_commission_percent is not None:
        return _q2(settings_obj.ecom_commission_percent)
    return Decimal('10.00')


def seller_display_name(seller) -> str:
    if not seller:
        return 'Elec Mart (Platform)'
    vp = getattr(seller, 'vendor_profile', None)
    if vp and vp.company_name:
        return vp.company_name
    sp = getattr(seller, 'seller_profile', None)
    if sp and sp.store_name:
        return sp.store_name
    return seller.get_full_name() or seller.first_name or seller.username


def split_order_into_seller_orders(order, item_product_pairs, coupon_discount=Decimal('0.00')):
    """Group order items by product.seller and create internal SellerOrder sub-orders."""
    if not item_product_pairs:
        return []

    settings_obj = GlobalSettings.objects.first()
    groups = {}
    group_order = []
    for order_item, product in item_product_pairs:
        sid = product.seller_id if product else None
        if sid not in groups:
            groups[sid] = {'seller': product.seller if product else None, 'items': [], 'subtotal': Decimal('0.00')}
            group_order.append(sid)
        groups[sid]['items'].append(order_item)
        groups[sid]['subtotal'] += _q2(order_item.total_price)

    total_subtotal = sum((g['subtotal'] for g in groups.values()), Decimal('0.00'))
    remaining_discount = _q2(coupon_discount)
    init_status = 'CONFIRMED' if order.order_status == 'CONFIRMED' else 'PENDING'

    created = []
    total_groups = len(group_order)
    for idx, sid in enumerate(group_order, start=1):
        grp = groups[sid]
        sub_total = _q2(grp['subtotal'])
        if idx == total_groups or total_subtotal <= Decimal('0.00'):
            sub_disc = min(sub_total, remaining_discount)
        else:
            share = (sub_total / total_subtotal) * _q2(coupon_discount)
            sub_disc = min(sub_total, _q2(share))
            remaining_discount = max(Decimal('0.00'), remaining_discount - sub_disc)

        seller = grp['seller']
        comm_pct = effective_seller_commission_percent(seller, settings_obj) if seller else Decimal('0.00')
        taxable_net_basis = max(Decimal('0.00'), sub_total - sub_disc)
        comm_amt = _q2((taxable_net_basis * comm_pct) / Decimal('100.00')) if seller else Decimal('0.00')
        payout = max(Decimal('0.00'), taxable_net_basis - comm_amt) if seller else taxable_net_basis

        sub_order = SellerOrder.objects.create(
            order=order,
            seller=seller,
            sub_order_number=f"{order.order_number}-S{idx}",
            items_subtotal=sub_total,
            coupon_discount=sub_disc,
            commission_percent=comm_pct,
            commission_amount=comm_amt,
            net_seller_payout=payout,
            status=init_status,
            fulfillment_mode='platform_delivery' if seller is None else 'third_party',
        )
        for oi in grp['items']:
            oi.seller = seller
            oi.seller_order = sub_order
            oi.save(update_fields=['seller', 'seller_order'])
        created.append(sub_order)

    return created


def settle_seller_sub_order_payout(sub_order_id):
    """Credit a seller's wallet once a seller sub-order reaches DELIVERED."""
    with transaction.atomic():
        sub = (
            SellerOrder.objects.select_for_update()
            .select_related('seller', 'order')
            .filter(pk=sub_order_id)
            .first()
        )
        if not sub or not sub.seller_id or sub.payout_credited or sub.status != 'DELIVERED':
            return False
        payout = _q2(sub.net_seller_payout)
        if payout > Decimal('0.00'):
            wallet, _ = VendorWallet.objects.get_or_create(vendor=sub.seller)
            wallet.available_balance = _q2(wallet.available_balance) + payout
            wallet.total_earned = _q2(wallet.total_earned) + payout
            wallet.save(update_fields=['available_balance', 'total_earned', 'updated_at'])

            WalletTransaction.objects.create(
                wallet=wallet,
                transaction_type='credit',
                amount=payout,
                description=f"Earnings for Seller Order {sub.sub_order_number} (Order {sub.order.order_number})",
            )
        sub.payout_credited = True
        sub.save(update_fields=['payout_credited', 'updated_at'])
        return True


def sync_parent_order_from_sub_orders(order):
    """Recompute parent ProductOrder fulfillment state & timestamps from its SellerOrders."""
    sub_orders = list(order.sub_orders.all())
    if not sub_orders:
        return order

    now = timezone.now()
    statuses = [s.status for s in sub_orders]
    active = [s for s in sub_orders if s.status != 'CANCELLED']

    if not active:
        new_status = 'CANCELLED'
    else:
        active_statuses = [s.status for s in active]
        if all(st == 'RETURNED' for st in active_statuses):
            new_status = 'RETURNED'
        elif any(st == 'RETURN_REQUESTED' for st in active_statuses):
            new_status = 'RETURN_REQUESTED'
        elif all(st == 'DELIVERED' for st in active_statuses):
            new_status = 'DELIVERED'
            if not order.delivered_at:
                order.delivered_at = now
            if order.payment_method == 'COD' and order.payment_status == 'PENDING':
                order.payment_status = 'PAID'
        elif all(st in ('OUT_FOR_DELIVERY', 'DELIVERED') for st in active_statuses):
            new_status = 'OUT_FOR_DELIVERY'
        elif any(st in ('SHIPPED', 'OUT_FOR_DELIVERY', 'DELIVERED') for st in active_statuses):
            new_status = 'PICKED_UP'
            if not order.picked_up_at:
                order.picked_up_at = now
        elif all(st == 'PACKED' for st in active_statuses):
            new_status = 'PACKED'
            if not order.packed_at:
                order.packed_at = now
        elif all(st in ('CONFIRMED', 'PACKED') for st in active_statuses):
            new_status = 'CONFIRMED'
            if not order.confirmed_at:
                order.confirmed_at = now
        else:
            new_status = 'CONFIRMED' if any(st != 'PENDING' for st in statuses) else 'PENDING'

    order.order_status = new_status
    order.save(
        update_fields=[
            'order_status',
            'payment_status',
            'confirmed_at',
            'packed_at',
            'picked_up_at',
            'delivered_at',
            'updated_at',
        ]
    )
    return order
