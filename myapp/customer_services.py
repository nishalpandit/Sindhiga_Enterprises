"""Shared customer-domain helpers for wallet, notifications, addresses, media, and pagination."""

import json
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from io import BytesIO
from django.db import transaction
from django.http import QueryDict

from .models import (
    CustomerAddress,
    CustomerNotification,
    CustomerWallet,
    CustomerWalletTransaction,
)

CUSTOMER_ROLES = ('USER', 'CUSTOMER')
PROVIDER_ROLES = ('SERVICE_PROVIDER', 'VENDOR')
SELLER_ROLES = ('SELLER', 'ECOM_SELLER', 'ECOMMERCE_SELLER')


def is_seller_role(user):
    """Return True if user is an active e-commerce seller (or superuser)."""
    return bool(
        user
        and user.is_active
        and (getattr(user, 'role', None) in SELLER_ROLES or user.is_superuser)
    )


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


def parse_request_payload(request, include_get_fallback=False):
    """Parse JSON, form-urlencoded, or multipart bodies across POST, PUT, and PATCH requests."""
    content_type = (request.content_type or '').lower()
    data = {}

    if request.method == 'POST':
        if 'application/json' in content_type:
            try:
                if request.body:
                    parsed = json.loads(request.body.decode('utf-8'))
                    if isinstance(parsed, dict):
                        data = parsed
            except Exception:
                pass
        elif 'multipart/form-data' in content_type or 'application/x-www-form-urlencoded' in content_type:
            data = request.POST.dict()
        else:
            try:
                raw = request.body.decode('utf-8').strip() if request.body else ''
                if raw.startswith('{'):
                    parsed = json.loads(raw)
                    if isinstance(parsed, dict):
                        data = parsed
            except Exception:
                pass
            if not data:
                try:
                    data = request.POST.dict()
                except Exception:
                    pass
    elif request.method in ('PUT', 'PATCH'):
        try:
            body = request.body or b''
        except Exception:
            body = b''
        if 'application/json' in content_type:
            try:
                if body:
                    parsed = json.loads(body.decode('utf-8'))
                    if isinstance(parsed, dict):
                        data = parsed
            except Exception:
                pass
        elif 'multipart/form-data' in content_type:
            try:
                if body:
                    meta = request.META.copy()
                    meta['REQUEST_METHOD'] = 'POST'
                    post_data, _files = request.parse_file_upload(meta, BytesIO(body))
                    data = post_data.dict()
            except Exception:
                pass
        elif 'application/x-www-form-urlencoded' in content_type:
            try:
                if body:
                    data = QueryDict(body, encoding=request.encoding or 'utf-8').dict()
            except Exception:
                pass
        else:
            try:
                raw = body.decode('utf-8').strip() if body else ''
                if raw.startswith('{'):
                    parsed = json.loads(raw)
                    if isinstance(parsed, dict):
                        data = parsed
                elif raw and '=' in raw:
                    data = QueryDict(body, encoding=request.encoding or 'utf-8').dict()
            except Exception:
                pass

    if not data and (include_get_fallback or request.method == 'GET') and request.GET:
        data = request.GET.dict()
    return data


def parse_decimal_coord(value, field_name='coordinate'):
    """Parse optional decimal coordinate, returning (Decimal|None, error_msg|None)."""
    if value is None or str(value).strip() == '':
        return None, None
    try:
        dec = Decimal(str(value).strip()).quantize(Decimal('0.000001'), rounding=ROUND_HALF_UP)
        return dec, None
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


MAX_SERVICE_RADIUS_KM = 10.0


def parse_geo_pair(lat_val, lng_val):
    """Parse optional latitude/longitude pair into (float|None, float|None, error_msg|None)."""
    lat_dec, lat_err = parse_decimal_coord(lat_val, 'latitude')
    if lat_err:
        return None, None, lat_err
    lng_dec, lng_err = parse_decimal_coord(lng_val, 'longitude')
    if lng_err:
        return None, None, lng_err
    if (lat_dec is None) != (lng_dec is None):
        return None, None, 'Both latitude and longitude must be provided together.'
    if lat_dec is None:
        return None, None, None
    lat_f, lng_f = float(lat_dec), float(lng_dec)
    if not (-90.0 <= lat_f <= 90.0) or not (-180.0 <= lng_f <= 180.0):
        return None, None, 'latitude must be between -90 and 90, longitude between -180 and 180.'
    return lat_f, lng_f, None


def resolve_provider_coords(vendor_user, allow_text_fallback=True):
    """Resolve (lat, lng) for a service provider from VendorProfile or city/location fallback."""
    if not vendor_user:
        return None, None
    vp = getattr(vendor_user, 'vendor_profile', None)
    if not vp:
        return None, None
    if vp.latitude is not None and vp.longitude is not None:
        return float(vp.latitude), float(vp.longitude)
    if allow_text_fallback:
        from .views import resolve_coordinates_for_location
        loc_txt = ' '.join(x for x in (vp.city, vp.location, vp.address) if x)
        if loc_txt.strip():
            coords = resolve_coordinates_for_location(loc_txt, default_coords=None)
            if coords:
                return float(coords[0]), float(coords[1])
    return None, None


def resolve_service_coords(service, allow_text_fallback=True):
    """Resolve (lat, lng) from QuickService, falling back to its provider profile or locality."""
    if not service:
        return None, None
    if service.latitude is not None and service.longitude is not None:
        return float(service.latitude), float(service.longitude)
    v_lat, v_lng = resolve_provider_coords(getattr(service, 'vendor', None), allow_text_fallback=False)
    if v_lat is not None and v_lng is not None:
        return v_lat, v_lng
    if allow_text_fallback:
        from .views import resolve_coordinates_for_location
        loc_txt = ' '.join(
            x for x in (
                getattr(service, 'locality', None),
                service.location.city if getattr(service, 'location', None) else None,
            ) if x
        )
        if loc_txt.strip():
            coords = resolve_coordinates_for_location(loc_txt, default_coords=None)
            if coords:
                return float(coords[0]), float(coords[1])
        return resolve_provider_coords(getattr(service, 'vendor', None), allow_text_fallback=True)
    return None, None


def resolve_booking_customer_coords(booking):
    """Resolve customer GPS coordinates for a ServiceBooking via matching saved CustomerAddress."""
    if not booking or not getattr(booking, 'customer_id', None):
        return None, None
    addrs = CustomerAddress.objects.filter(
        user_id=booking.customer_id,
        latitude__isnull=False,
        longitude__isnull=False,
    )
    addr_txt = (booking.service_address or '').strip().lower()
    for a in addrs:
        if a.address_line_1 and a.address_line_1.strip().lower() in addr_txt:
            return float(a.latitude), float(a.longitude)
    default_addr = addrs.filter(is_default=True).first() or addrs.first()
    if default_addr:
        return float(default_addr.latitude), float(default_addr.longitude)
    return None, None


def effective_service_radius(service=None, requested_radius=None):
    """Return service radius capped at MAX_SERVICE_RADIUS_KM (10.0 km)."""
    base = MAX_SERVICE_RADIUS_KM
    if service is not None and getattr(service, 'service_radius_km', None):
        try:
            base = min(float(service.service_radius_km), MAX_SERVICE_RADIUS_KM)
        except (ValueError, TypeError):
            base = MAX_SERVICE_RADIUS_KM
    if requested_radius is not None:
        try:
            base = min(base, max(0.5, float(requested_radius)))
        except (ValueError, TypeError):
            pass
    return base


def distance_within_radius(lat1, lng1, lat2, lng2, max_radius_km=MAX_SERVICE_RADIUS_KM):
    """Return (is_within, distance_km). Returns (True, None) if either point lacks coords."""
    if lat1 is None or lng1 is None or lat2 is None or lng2 is None:
        return True, None
    from .views import haversine_distance_km
    dist = haversine_distance_km(lat1, lng1, lat2, lng2)
    if dist is None:
        return True, None
    return dist <= float(max_radius_km), dist


def is_provider_kyc_verified(user):
    """Return True if the provider has an approved VendorKYC document."""
    if not user:
        return False
    from .models import VendorKYC
    return VendorKYC.objects.filter(vendor=user, status='approved').exists()


def verified_service_providers_qs():
    """Return active, KYC-verified service providers (excluding e-commerce-only accounts)."""
    from django.db.models import Q
    from .models import CustomUser
    return CustomUser.objects.filter(
        role__in=PROVIDER_ROLES,
        is_active=True,
        kyc_document__status='approved',
    ).filter(
        Q(vendor_profile__isnull=True) | Q(vendor_profile__is_service_provider=True)
    )


def normalize_pincode(value):
    """Keep digits only from a pincode string."""
    return ''.join(ch for ch in str(value or '').strip() if ch.isdigit())


def check_pincode_serviceability(pincode, service_type='both'):
    """Check whether a pincode is serviceable for products and/or home services.

    When no ServiceablePincode entries exist yet in admin, returns serviceable=True
    (open mode) so existing deployments are not locked out before admin configures
    pincodes. As soon as at least one row exists, only active matching rows are allowed.
    """
    from .models import ServiceablePincode

    clean = normalize_pincode(pincode)
    stype = str(service_type or 'both').strip().lower()
    if stype not in ('both', 'products', 'services'):
        stype = 'both'

    if not ServiceablePincode.objects.exists():
        return {
            'pincode': clean or None,
            'serviceable': True,
            'coming_soon': False,
            'products_available': True,
            'services_available': True,
            'availability_status': 'available',
            'availability_label': 'Available',
            'message': 'Service is available in your area.',
            'city': None,
            'state': None,
            'allowlist_configured': False,
        }

    if not clean or len(clean) < 5 or len(clean) > 10:
        return {
            'pincode': clean or None,
            'serviceable': False,
            'coming_soon': True,
            'products_available': False,
            'services_available': False,
            'availability_status': 'coming_soon',
            'availability_label': 'Coming Soon',
            'message': 'Coming Soon! Enter a valid serviceable pincode to check availability.',
            'city': None,
            'state': None,
            'allowlist_configured': True,
        }

    row = ServiceablePincode.objects.filter(pincode=clean).first()
    if not row or not row.is_active:
        msg = (
            row.coming_soon_message.strip()
            if (row and row.coming_soon_message and row.coming_soon_message.strip())
            else f'Coming Soon! Services and product delivery are not available at pincode {clean} yet.'
        )
        return {
            'pincode': clean,
            'serviceable': False,
            'coming_soon': True,
            'products_available': False,
            'services_available': False,
            'availability_status': 'coming_soon',
            'availability_label': 'Coming Soon',
            'message': msg,
            'city': (row.city if row else '') or None,
            'state': (row.state if row else '') or None,
            'allowlist_configured': True,
        }

    prod_ok = bool(row.products_available)
    svc_ok = bool(row.services_available)
    if stype == 'products':
        ok = prod_ok
        fail_msg = row.coming_soon_message.strip() or f'Coming Soon! Product delivery is not available at pincode {clean} yet.'
    elif stype == 'services':
        ok = svc_ok
        fail_msg = row.coming_soon_message.strip() or f'Coming Soon! Home services are not available at pincode {clean} yet.'
    else:
        ok = prod_ok or svc_ok
        fail_msg = row.coming_soon_message.strip() or f'Coming Soon! Neither products nor services are available at pincode {clean} yet.'

    if ok:
        return {
            'pincode': clean,
            'serviceable': True,
            'coming_soon': False,
            'products_available': prod_ok,
            'services_available': svc_ok,
            'availability_status': 'available',
            'availability_label': 'Available',
            'message': f'Available at pincode {clean}.',
            'city': row.city or None,
            'state': row.state or None,
            'allowlist_configured': True,
        }

    return {
        'pincode': clean,
        'serviceable': False,
        'coming_soon': True,
        'products_available': prod_ok,
        'services_available': svc_ok,
        'availability_status': 'coming_soon',
        'availability_label': 'Coming Soon',
        'message': fail_msg,
        'city': row.city or None,
        'state': row.state or None,
        'allowlist_configured': True,
    }


def find_nearby_available_providers(lat, lng, service=None, category_id=None, max_radius_km=MAX_SERVICE_RADIUS_KM, limit=10):
    """Return KYC-verified, active, online service providers within max_radius_km (<= 10 km), nearest first."""
    from .models import QuickService
    from .views import haversine_distance_km

    if lat is None or lng is None:
        return []
    try:
        radius = min(max(0.5, float(max_radius_km or MAX_SERVICE_RADIUS_KM)), MAX_SERVICE_RADIUS_KM)
    except (ValueError, TypeError):
        radius = MAX_SERVICE_RADIUS_KM

    providers_qs = verified_service_providers_qs().filter(
        vendor_profile__is_online=True,
    ).select_related('vendor_profile')

    # Prefer providers offering the requested service/category if specified
    target_cat_id = category_id or (service.category_id if service else None)
    preferred_ids = set()
    if service is not None:
        if service.vendor_id:
            preferred_ids.add(service.vendor_id)
    if target_cat_id:
        cat_vendors = QuickService.objects.filter(
            category_id=target_cat_id,
            status='active',
            approval_status='approved',
            vendor_id__isnull=False,
        ).values_list('vendor_id', flat=True).distinct()
        preferred_ids.update(cat_vendors)

    if preferred_ids:
        providers_qs = providers_qs.filter(id__in=preferred_ids)

    matched = []
    for prov in providers_qs:
        p_lat, p_lng = resolve_provider_coords(prov, allow_text_fallback=True)
        if p_lat is None or p_lng is None:
            continue
        dist = haversine_distance_km(float(lat), float(lng), p_lat, p_lng)
        if dist is None or dist > radius:
            continue
        vp = getattr(prov, 'vendor_profile', None)
        matched.append({
            'provider_id': prov.id,
            'vendor_code': (vp.vendor_code if vp and vp.vendor_code else f'VEN{prov.id:03d}'),
            'name': prov.get_full_name() or prov.first_name or prov.username,
            'company_name': (vp.company_name or '') if vp else '',
            'rating': float(vp.rating) if (vp and vp.rating is not None) else 0.0,
            'experience': int(vp.experience) if (vp and vp.experience is not None) else 0,
            'distance_km': round(dist, 1),
            'is_online': bool(vp.is_online) if vp else True,
            'is_verified': True,
        })

    matched.sort(key=lambda x: (x['distance_km'], -x['rating']))
    return matched[:limit]


def check_location_serviceability(
    lat=None,
    lng=None,
    city='',
    state='',
    location_text='',
    radius_km=None,
    service=None,
    service_id=None,
    category_id=None,
):
    """Evaluate whether service providers/offerings are available within 10 km or coming soon."""
    from django.db.models import Q
    from .models import QuickService
    from .views import haversine_distance_km, resolve_coordinates_for_location

    try:
        requested_radius = min(
            max(0.5, float(radius_km or MAX_SERVICE_RADIUS_KM)),
            MAX_SERVICE_RADIUS_KM,
        )
    except (ValueError, TypeError):
        requested_radius = MAX_SERVICE_RADIUS_KM

    user_lat, user_lng, geo_err = parse_geo_pair(lat, lng)
    if geo_err:
        return None, geo_err

    if user_lat is None and (location_text or city):
        lookup_txt = ' '.join(x for x in (location_text, city, state) if x and str(x).strip())
        coords = resolve_coordinates_for_location(lookup_txt, default_coords=None)
        if coords:
            user_lat, user_lng = float(coords[0]), float(coords[1])

    if user_lat is None or user_lng is None:
        return {
            'serviceable': False,
            'availability_status': 'location_required',
            'availability_label': 'Select your location',
            'message': 'Share your location coordinates or city to check service availability.',
            'radius_km': requested_radius,
            'latitude': None,
            'longitude': None,
            'city': (city or '').strip() or None,
            'nearest_distance_km': None,
            'available_services_count': 0,
            'available_providers_count': 0,
        }, None

    svc_qs = QuickService.objects.filter(
        status='active',
        approval_status='approved',
    ).filter(
        Q(category__isnull=True) | Q(category__service_type__in=['quick_service', 'both'])
    ).select_related('vendor', 'vendor__vendor_profile', 'location', 'category')

    if service is not None:
        svc_qs = svc_qs.filter(pk=service.pk)
    elif service_id:
        svc_qs = svc_qs.filter(pk=service_id)
    if category_id:
        svc_qs = svc_qs.filter(category_id=category_id)

    nearest_dist = None
    available_services = 0
    matched_provider_ids = set()

    for svc in svc_qs:
        svc_lat, svc_lng = resolve_service_coords(svc, allow_text_fallback=True)
        if svc_lat is None or svc_lng is None:
            continue
        dist = haversine_distance_km(user_lat, user_lng, svc_lat, svc_lng)
        if dist is None:
            continue
        if nearest_dist is None or dist < nearest_dist:
            nearest_dist = dist
        allowed_km = effective_service_radius(svc, requested_radius=requested_radius)
        if dist <= allowed_km:
            available_services += 1
            if svc.vendor_id and is_provider_kyc_verified(svc.vendor):
                vp = getattr(svc.vendor, 'vendor_profile', None)
                if vp and vp.is_online:
                    matched_provider_ids.add(svc.vendor_id)

    if service is None and not service_id and not category_id:
        providers_qs = verified_service_providers_qs().filter(
            vendor_profile__is_online=True,
        ).select_related('vendor_profile')
        for prov in providers_qs:
            p_lat, p_lng = resolve_provider_coords(prov, allow_text_fallback=True)
            if p_lat is None or p_lng is None:
                continue
            dist = haversine_distance_km(user_lat, user_lng, p_lat, p_lng)
            if dist is None:
                continue
            if nearest_dist is None or dist < nearest_dist:
                nearest_dist = dist
            if dist <= requested_radius:
                matched_provider_ids.add(prov.id)

    available_providers = len(matched_provider_ids)
    is_serviceable = available_services > 0 or (
        service is None and not service_id and not category_id and available_providers > 0
    )

    if is_serviceable:
        return {
            'serviceable': True,
            'availability_status': 'available',
            'availability_label': 'Available in your area',
            'message': f'Service providers are available within {requested_radius:.0f} km of your location.',
            'radius_km': requested_radius,
            'latitude': round(user_lat, 6),
            'longitude': round(user_lng, 6),
            'city': (city or '').strip() or None,
            'nearest_distance_km': round(nearest_dist, 1) if nearest_dist is not None else None,
            'available_services_count': available_services,
            'available_providers_count': available_providers,
        }, None

    return {
        'serviceable': False,
        'availability_status': 'coming_soon',
        'availability_label': 'Coming soon in your area',
        'message': f'No service providers are available within {requested_radius:.0f} km right now. Services will be available in your location soon.',
        'radius_km': requested_radius,
        'latitude': round(user_lat, 6),
        'longitude': round(user_lng, 6),
        'city': (city or '').strip() or None,
        'nearest_distance_km': round(nearest_dist, 1) if nearest_dist is not None else None,
        'available_services_count': 0,
        'available_providers_count': 0,
    }, None
