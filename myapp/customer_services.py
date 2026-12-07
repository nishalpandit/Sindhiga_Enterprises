"""Shared customer-domain helpers for wallet, notifications, addresses, media, and pagination."""

from decimal import Decimal, InvalidOperation
from django.db import transaction

from .models import (
    CustomerAddress,
    CustomerNotification,
    CustomerWallet,
    CustomerWalletTransaction,
)

CUSTOMER_ROLES = ('USER', 'CUSTOMER')
PROVIDER_ROLES = ('SERVICE_PROVIDER', 'VENDOR')


def is_customer_role(user):
    """Return True if user is an active customer or superuser/admin."""
    return bool(
        user
        and user.is_active
        and (getattr(user, 'role', None) in CUSTOMER_ROLES or user.is_superuser or getattr(user, 'role', None) == 'ADMIN')
    )


def is_provider_role(user):
    """Return True if user is an active service provider (or superuser)."""
    return bool(
        user
        and user.is_active
        and (getattr(user, 'role', None) in PROVIDER_ROLES or user.is_superuser)
    )


def get_customer_phone(user, fallback=''):
    """Safely read customer phone number from UserProfile."""
    if not user:
        return fallback
    try:
        profile = user.user_profile
        if profile and profile.phone_number:
            return profile.phone_number
    except Exception:
        pass
    return getattr(user, 'phone_number', '') or fallback


def abs_media_url(request, image_field=None, image_url_str=None):
    """Build an absolute media URL when an image or URL is set."""
    raw = ''
    if image_field:
        try:
            raw = image_field.url
        except Exception:
            raw = ''
    if not raw and image_url_str:
        raw = str(image_url_str).strip()
    if not raw:
        return ''
    if raw.startswith(('http://', 'https://')):
        return raw
    if request is not None:
        return request.build_absolute_uri(raw)
    return raw


def get_order_item_images(item, request=None):
    """Collect deduplicated product images for an OrderItem."""
    urls = []
    candidates = [item.product_image] if item.product_image else []
    product = getattr(item, 'product', None)
    if product:
        if product.image:
            candidates.append(product.image.url)
        if product.image_url:
            candidates.append(product.image_url)
        candidates.extend(gi.image.url for gi in product.gallery_images.all() if gi.image)
    for cand in candidates:
        full = abs_media_url(request, image_url_str=cand) if cand else ''
        if full and full not in urls:
            urls.append(full)
    return urls


def parse_decimal_coord(value, field_name='coordinate'):
    """Parse optional decimal coordinate, returning (Decimal|None, error_msg|None)."""
    if value is None or str(value).strip() == '':
        return None, None
    try:
        return Decimal(str(value).strip()), None
    except (InvalidOperation, ValueError, TypeError):
        return None, f"Invalid numeric value for '{field_name}'."


def format_address_text(address_obj):
    """Return a clean full-line representation of a CustomerAddress."""
    parts = [
        address_obj.address_line_1,
        address_obj.address_line_2,
        address_obj.city,
        address_obj.state,
        address_obj.pincode,
    ]
    return ', '.join(str(p).strip() for p in parts if p and str(p).strip())


def serialize_address(address_obj):
    """Serialize a CustomerAddress instance."""
    return {
        'id': address_obj.id,
        'title': address_obj.title,
        'address_line_1': address_obj.address_line_1,
        'address_line_2': address_obj.address_line_2 or '',
        'city': address_obj.city,
        'state': address_obj.state,
        'pincode': address_obj.pincode,
        'latitude': float(address_obj.latitude) if address_obj.latitude is not None else None,
        'longitude': float(address_obj.longitude) if address_obj.longitude is not None else None,
        'is_default': address_obj.is_default,
        'full_address': format_address_text(address_obj),
    }


def promote_default_address(user):
    """Ensure the customer has a default address if any saved address remains."""
    remaining = CustomerAddress.objects.filter(user=user)
    if remaining.exists() and not remaining.filter(is_default=True).exists():
        first_addr = remaining.first()
        first_addr.is_default = True
        first_addr.save(update_fields=['is_default'])


def notify_customer(user, title, message, notification_type='system', reference_id='', data=None):
    """Persist a push-ready customer notification safely."""
    if not user or not getattr(user, 'id', None):
        return None
    return CustomerNotification.objects.create(
        user=user,
        title=str(title)[:150],
        message=str(message),
        notification_type=notification_type,
        reference_id=str(reference_id or '')[:60],
        data=data if isinstance(data, dict) else {},
    )


def get_or_create_customer_wallet(user):
    """Fetch or create a CustomerWallet for the given user."""
    wallet, _ = CustomerWallet.objects.get_or_create(user=user)
    return wallet


def credit_customer_wallet(
    user,
    amount,
    source='topup',
    reference_id='',
    order=None,
    booking=None,
    description='',
    txn_type='credit',
    notify=True,
):
    """Atomically credit or refund funds to a CustomerWallet and log transaction."""
    amt = Decimal(str(amount)).quantize(Decimal('0.01'))
    if amt <= Decimal('0.00'):
        raise ValueError('Credit amount must be greater than zero.')

    with transaction.atomic():
        wallet, _ = CustomerWallet.objects.select_for_update().get_or_create(user=user)
        wallet.balance = (Decimal(str(wallet.balance or 0)) + amt).quantize(Decimal('0.01'))
        wallet.total_credited = (Decimal(str(wallet.total_credited or 0)) + amt).quantize(Decimal('0.01'))
        wallet.save(update_fields=['balance', 'total_credited', 'updated_at'])

        txn = CustomerWalletTransaction.objects.create(
            wallet=wallet,
            amount=amt,
            transaction_type=txn_type,
            source=source,
            reference_id=reference_id or '',
            order=order,
            booking=booking,
            description=description or f"Wallet {txn_type} of ₹{amt:.2f}",
        )
        if notify:
            notify_customer(
                user=user,
                title=f"Wallet {'Refunded' if txn_type == 'refund' else 'Credited'}: ₹{amt:.2f}",
                message=txn.description,
                notification_type='wallet',
                reference_id=reference_id or str(txn.id),
                data={'transaction_id': txn.id, 'balance': float(wallet.balance), 'type': txn_type},
            )
    return wallet, txn


def debit_customer_wallet(
    user,
    amount,
    source='order_payment',
    reference_id='',
    order=None,
    booking=None,
    description='',
    notify=True,
):
    """Atomically debit funds from CustomerWallet if sufficient balance exists."""
    amt = Decimal(str(amount)).quantize(Decimal('0.01'))
    if amt <= Decimal('0.00'):
        return False, 'Debit amount must be greater than zero.'

    with transaction.atomic():
        wallet, _ = CustomerWallet.objects.select_for_update().get_or_create(user=user)
        current = Decimal(str(wallet.balance or 0))
        if current < amt:
            return False, f"Insufficient wallet balance. Available balance is ₹{current:.2f}."
        wallet.balance = (current - amt).quantize(Decimal('0.01'))
        wallet.total_spent = (Decimal(str(wallet.total_spent or 0)) + amt).quantize(Decimal('0.01'))
        wallet.save(update_fields=['balance', 'total_spent', 'updated_at'])

        txn = CustomerWalletTransaction.objects.create(
            wallet=wallet,
            amount=amt,
            transaction_type='debit',
            source=source,
            reference_id=reference_id or '',
            order=order,
            booking=booking,
            description=description or f"Wallet payment of ₹{amt:.2f}",
        )
        if notify:
            notify_customer(
                user=user,
                title=f"Wallet Debited: ₹{amt:.2f}",
                message=txn.description,
                notification_type='wallet',
                reference_id=reference_id or str(txn.id),
                data={'transaction_id': txn.id, 'balance': float(wallet.balance), 'type': 'debit'},
            )
    return True, txn


def paginate_items(items, request, default_page_size=20, max_page_size=100):
    """Slice a queryset or list cleanly by page & page_size query params."""
    try:
        page = max(1, int(request.GET.get('page', 1)))
    except (ValueError, TypeError):
        page = 1
    try:
        page_size = max(1, min(int(request.GET.get('page_size', default_page_size)), max_page_size))
    except (ValueError, TypeError):
        page_size = default_page_size

    total = items.count() if hasattr(items, 'count') and callable(items.count) and not isinstance(items, list) else len(items)
    total_pages = max(1, (total + page_size - 1) // page_size) if total else 1
    start = (page - 1) * page_size
    end = start + page_size
    sliced = items[start:end]
    return sliced, {
        'page': page,
        'page_size': page_size,
        'total': total,
        'total_pages': total_pages,
        'has_next': page < total_pages,
        'has_previous': page > 1,
    }
