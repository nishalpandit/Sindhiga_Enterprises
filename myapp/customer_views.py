"""Customer App APIs covering Sections A (Auth/Profile/Addresses/History) & D (Notifications/Offers/Wallet/Support/Feedback)."""

from decimal import Decimal
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from .Api_views import (
    _generate_otp,
    _get_or_create_auth_token,
    _normalize_phone,
    _resolve_user_identifier,
    _verify_otp_code,
)
from .customer_services import (
    CUSTOMER_ROLES,
    abs_media_url,
    credit_customer_wallet,
    get_customer_phone,
    get_or_create_customer_wallet,
    notify_customer,
    paginate_items,
    parse_decimal_coord,
    promote_default_address,
    serialize_address,
)
from .models import (
    AuthToken,
    Coupon,
    CustomerAddress,
    CustomerDeviceToken,
    CustomerNotification,
    CustomerWalletTransaction,
    GlobalSettings,
    Product,
    ProductOrder,
    PromotionalBanner,
    ServiceBooking,
    SiteBranding,
    SupportFeedbackTicket,
    SupportTicketMessage,
    UserProfile,
)
from .sindhiga_ecommerce_views import _auth_user, _get_payload

User = get_user_model()


def _extract_bearer_key(request):
    auth_header = request.headers.get('Authorization') or request.META.get('HTTP_AUTHORIZATION', '')
    parts = auth_header.strip().split()
    if len(parts) == 2 and parts[0].lower() in ('bearer', 'token'):
        return parts[1]
    if len(parts) == 1 and parts[0]:
        return parts[0]
    return request.GET.get('token') or request.POST.get('token') or ''


def _is_admin(user):
    return bool(user and user.is_active and (user.is_superuser or user.is_staff or getattr(user, 'role', '') == 'ADMIN'))


# ---------------------------------------------------------------------------
# A. REGISTRATION, AUTH, PROFILE, ADDRESSES & HISTORY
# ---------------------------------------------------------------------------

@csrf_exempt
def customer_send_otp_api(request):
    """Send 6-digit OTP to customer mobile number for login or registration."""
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'POST method required'}, status=405)

    data = _get_payload(request)
    mobile = str(data.get('mobile') or data.get('phone') or data.get('phone_number') or '').strip()
    purpose = str(data.get('purpose') or 'general').strip().lower()
    if purpose not in ('login', 'signup', 'general'):
        purpose = 'general'

    if not mobile:
        return JsonResponse({'status': 'error', 'message': "Field 'mobile' is required."}, status=400)

    norm_phone = _normalize_phone(mobile)
    if len(norm_phone) != 10:
        return JsonResponse({'status': 'error', 'message': 'Please enter a valid 10-digit mobile number.'}, status=400)

    existing = _resolve_user_identifier(mobile)
    if existing:
        if not existing.is_active:
            return JsonResponse({'status': 'error', 'message': 'Account is blocked or suspended. Contact support.'}, status=403)
        if existing.role not in CUSTOMER_ROLES and not existing.is_superuser:
            return JsonResponse({'status': 'error', 'message': f'Account is registered as {existing.role}, not Customer.'}, status=403)

    if purpose == 'login' and not existing:
        return JsonResponse({'status': 'error', 'message': f"No customer account found for '{mobile}'."}, status=404)
    if purpose == 'signup' and existing:
        return JsonResponse({'status': 'error', 'message': f"Mobile number '{mobile}' is already registered."}, status=400)

    otp_rec = _generate_otp(mobile, purpose=purpose)
    return JsonResponse({
        'status': 'success',
        'message': f'OTP sent successfully to {norm_phone}',
        'mobile': norm_phone,
        'otp': otp_rec.otp,
        'purpose': purpose,
        'expires_in_minutes': 10,
    })


@csrf_exempt
@transaction.atomic
def customer_verify_otp_api(request):
    """Verify OTP and log in (or auto-register) a Customer account with Bearer token."""
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'POST method required'}, status=405)

    data = _get_payload(request)
    mobile = str(data.get('mobile') or data.get('phone') or data.get('phone_number') or '').strip()
    otp = str(data.get('otp') or data.get('otp_code') or '').strip()
    name = str(data.get('name') or '').strip()
    email = str(data.get('email') or '').strip()

    if not mobile:
        return JsonResponse({'status': 'error', 'message': "Field 'mobile' is required."}, status=400)
    norm_phone = _normalize_phone(mobile)
    if len(norm_phone) != 10:
        return JsonResponse({'status': 'error', 'message': 'Please enter a valid 10-digit mobile number.'}, status=400)
    if not otp:
        return JsonResponse({'status': 'error', 'message': "Field 'otp' is required."}, status=400)

    is_valid, msg = _verify_otp_code(mobile, otp, purpose=None, allow_already_verified=True)
    if not is_valid:
        return JsonResponse({'status': 'error', 'message': msg}, status=400)

    user = _resolve_user_identifier(mobile)
    is_new_user = False

    if user:
        if not user.is_active:
            return JsonResponse({'status': 'error', 'message': 'Account is blocked or suspended. Contact support.'}, status=403)
        if user.role not in CUSTOMER_ROLES and not user.is_superuser:
            return JsonResponse({'status': 'error', 'message': f'Access denied. Account role is {user.role}, not Customer.'}, status=403)
    else:
        if email and User.objects.filter(email__iexact=email).exists():
            return JsonResponse({'status': 'error', 'message': f"Email '{email}' is already registered."}, status=400)
        base_username = f"cust_{norm_phone}"
        username = base_username
        counter = 1
        while User.objects.filter(username__iexact=username).exists():
            username = f"{base_username}_{counter}"
            counter += 1

        display_name = name or f"Customer {norm_phone[-4:]}"
        parts = display_name.split(None, 1)
        user = User.objects.create(
            username=username,
            email=email,
            first_name=parts[0],
            last_name=parts[1] if len(parts) > 1 else '',
            role='CUSTOMER',
        )
        user.set_unusable_password()
        user.save()
        UserProfile.objects.get_or_create(user=user, defaults={'phone_number': norm_phone})
        get_or_create_customer_wallet(user)
        is_new_user = True

    token_key = _get_or_create_auth_token(user)
    wallet = get_or_create_customer_wallet(user)
    full_name = user.get_full_name() or user.first_name or user.username

    return JsonResponse({
        'status': 'success',
        'message': f"Welcome{'' if is_new_user else ' back'}, {full_name}!",
        'is_new_user': is_new_user,
        'token': token_key,
        'token_type': 'Bearer',
        'user': {
            'user_id': user.id,
            'user_code': f'USR{user.id:03d}',
            'name': full_name,
            'username': user.username,
            'email': user.email or '',
            'mobile': get_customer_phone(user, norm_phone),
            'role': user.role,
            'wallet_balance': float(wallet.balance),
        },
    })


@csrf_exempt
def customer_logout_api(request):
    """Revoke current customer Bearer token and deactivate supplied device token if given."""
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'POST method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    token_key = _extract_bearer_key(request)
    if token_key:
        AuthToken.objects.filter(key=token_key, user=user).delete()

    data = _get_payload(request)
    device_token = str(data.get('device_token') or '').strip()
    if device_token:
        CustomerDeviceToken.objects.filter(user=user, token=device_token).update(is_active=False)

    return JsonResponse({'status': 'success', 'message': 'Logged out successfully.'})


@csrf_exempt
def customer_profile_api(request):
    """GET or update Customer profile, avatar, and account counters."""
    if request.method not in ('GET', 'POST', 'PUT', 'PATCH'):
        return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    profile, _ = UserProfile.objects.get_or_create(user=user)

    if request.method in ('POST', 'PUT', 'PATCH'):
        data = _get_payload(request)
        if 'name' in data and 'first_name' not in data:
            full = str(data.get('name', '')).strip()
            if full:
                parts = full.split(None, 1)
                user.first_name = parts[0]
                if len(parts) > 1 and 'last_name' not in data:
                    user.last_name = parts[1]
        if 'first_name' in data:
            user.first_name = str(data.get('first_name', '')).strip()
        if 'last_name' in data:
            user.last_name = str(data.get('last_name', '')).strip()
        if 'email' in data:
            email = str(data.get('email') or '').strip()
            if email and User.objects.filter(email__iexact=email).exclude(id=user.id).exists():
                return JsonResponse({'status': 'error', 'message': f"Email '{email}' is already registered."}, status=400)
            user.email = email
        user.save(update_fields=['first_name', 'last_name', 'email'])

        if 'phone_number' in data or 'mobile' in data or 'phone' in data:
            raw_phone = str(data.get('phone_number') or data.get('mobile') or data.get('phone') or '').strip()
            if raw_phone:
                norm = _normalize_phone(raw_phone)
                if len(norm) != 10:
                    return JsonResponse({'status': 'error', 'message': 'Please enter a valid 10-digit mobile number.'}, status=400)
                if UserProfile.objects.filter(Q(phone_number=raw_phone) | Q(phone_number=norm)).exclude(user=user).exists():
                    return JsonResponse({'status': 'error', 'message': 'Phone number is already linked to another account.'}, status=400)
                profile.phone_number = norm
        if 'city' in data:
            profile.city = str(data.get('city', '')).strip()
        if 'state' in data:
            profile.state = str(data.get('state', '')).strip()
        if 'profile_image' in request.FILES:
            profile.profile_image = request.FILES['profile_image']
        profile.save()

    wallet = get_or_create_customer_wallet(user)
    default_addr = CustomerAddress.objects.filter(user=user, is_default=True).first() or CustomerAddress.objects.filter(user=user).first()

    return JsonResponse({
        'status': 'success',
        'profile': {
            'user_id': user.id,
            'user_code': f'USR{user.id:03d}',
            'name': user.get_full_name() or user.first_name or user.username,
            'first_name': user.first_name,
            'last_name': user.last_name,
            'email': user.email or '',
            'phone_number': profile.phone_number or '',
            'city': profile.city or '',
            'state': profile.state or '',
            'role': user.role,
            'profile_image': abs_media_url(request, profile.profile_image),
            'wallet_balance': float(wallet.balance),
            'addresses_count': CustomerAddress.objects.filter(user=user).count(),
            'orders_count': ProductOrder.objects.filter(customer=user).count(),
            'bookings_count': ServiceBooking.objects.filter(customer=user).count(),
            'unread_notifications': CustomerNotification.objects.filter(user=user, is_read=False).count(),
            'default_address': serialize_address(default_addr) if default_addr else None,
        },
    })


@csrf_exempt
def customer_addresses_api(request):
    """GET all customer addresses or POST a new saved address."""
    if request.method not in ('GET', 'POST'):
        return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    if request.method == 'GET':
        addrs = CustomerAddress.objects.filter(user=user)
        return JsonResponse({'status': 'success', 'addresses': [serialize_address(a) for a in addrs]})

    data = _get_payload(request)
    for req in ('title', 'address_line_1', 'city', 'state', 'pincode'):
        if not str(data.get(req, '')).strip():
            return JsonResponse({'status': 'error', 'message': f'{req} is required'}, status=400)

    lat, lat_err = parse_decimal_coord(data.get('latitude'), 'latitude')
    if lat_err:
        return JsonResponse({'status': 'error', 'message': lat_err}, status=400)
    lng, lng_err = parse_decimal_coord(data.get('longitude'), 'longitude')
    if lng_err:
        return JsonResponse({'status': 'error', 'message': lng_err}, status=400)

    has_existing = CustomerAddress.objects.filter(user=user).exists()
    is_default = (str(data.get('is_default', 'false')).strip().lower() in ('true', '1', 'yes')) or (not has_existing)
    if is_default:
        CustomerAddress.objects.filter(user=user).update(is_default=False)

    addr = CustomerAddress.objects.create(
        user=user,
        title=str(data['title']).strip(),
        address_line_1=str(data['address_line_1']).strip(),
        address_line_2=str(data.get('address_line_2', '') or '').strip(),
        city=str(data['city']).strip(),
        state=str(data['state']).strip(),
        pincode=str(data['pincode']).strip(),
        latitude=lat,
        longitude=lng,
        is_default=is_default,
    )
    return JsonResponse({
        'status': 'success',
        'message': 'Address added',
        'address_id': addr.id,
        'address': serialize_address(addr),
    }, status=201)


@csrf_exempt
def customer_address_detail_api(request, address_id):
    """GET, update (POST/PUT/PATCH), or delete (DELETE) a saved customer address."""
    if request.method not in ('GET', 'POST', 'PUT', 'PATCH', 'DELETE'):
        return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    addr = CustomerAddress.objects.filter(id=address_id, user=user).first()
    if not addr:
        return JsonResponse({'status': 'error', 'message': 'Address not found'}, status=404)

    if request.method == 'GET':
        return JsonResponse({'status': 'success', 'address': serialize_address(addr)})

    if request.method == 'DELETE':
        was_default = addr.is_default
        addr.delete()
        if was_default:
            promote_default_address(user)
        return JsonResponse({'status': 'success', 'message': 'Address deleted'})

    data = _get_payload(request)
    for req_field in ('title', 'address_line_1', 'city', 'state', 'pincode'):
        if req_field in data:
            val = str(data[req_field] or '').strip()
            if not val:
                return JsonResponse({'status': 'error', 'message': f'{req_field} cannot be blank'}, status=400)
            setattr(addr, req_field, val)

    if 'address_line_2' in data:
        addr.address_line_2 = str(data['address_line_2'] or '').strip()

    if 'latitude' in data:
        lat, lat_err = parse_decimal_coord(data['latitude'], 'latitude')
        if lat_err:
            return JsonResponse({'status': 'error', 'message': lat_err}, status=400)
        addr.latitude = lat
    if 'longitude' in data:
        lng, lng_err = parse_decimal_coord(data['longitude'], 'longitude')
        if lng_err:
            return JsonResponse({'status': 'error', 'message': lng_err}, status=400)
        addr.longitude = lng

    if 'is_default' in data:
        is_default = str(data['is_default']).strip().lower() in ('true', '1', 'yes')
        if is_default and not addr.is_default:
            CustomerAddress.objects.filter(user=user).update(is_default=False)
        addr.is_default = is_default

    addr.save()
    return JsonResponse({'status': 'success', 'message': 'Address updated', 'address': serialize_address(addr)})


@csrf_exempt
def customer_address_set_default_api(request, address_id):
    """Promote an address to be the customer's default address."""
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'POST method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    addr = CustomerAddress.objects.filter(id=address_id, user=user).first()
    if not addr:
        return JsonResponse({'status': 'error', 'message': 'Address not found'}, status=404)

    CustomerAddress.objects.filter(user=user).update(is_default=False)
    addr.is_default = True
    addr.save(update_fields=['is_default'])
    return JsonResponse({'status': 'success', 'message': 'Default address updated.', 'address': serialize_address(addr)})


def customer_history_api(request):
    """Unified Order & Home Service Booking History strictly following the Customer App flowchart."""
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    rec_type = (request.GET.get('type') or 'all').strip().lower()
    status_filter = (request.GET.get('status') or '').strip().lower()

    entries = []
    if rec_type in ('all', 'order', 'orders'):
        o_qs = ProductOrder.objects.filter(customer=user).prefetch_related('items')
        if status_filter:
            o_qs = o_qs.filter(order_status__iexact=status_filter)
        for o in o_qs:
            items = list(o.items.all())
            first_it = items[0] if items else None
            entries.append({
                'record_type': 'order',
                'id': o.id,
                'reference': o.order_number,
                'title': first_it.product_title if first_it else o.order_number,
                'item_count': len(items),
                'image': first_it.product_image if first_it and first_it.product_image else '',
                'status': o.order_status,
                'status_display': o.get_order_status_display(),
                'payment_method': o.payment_method,
                'payment_status': o.payment_status,
                'total_amount': float(o.total_amount),
                'created_at': o.created_at.strftime('%Y-%m-%d %H:%M'),
                '_sort_dt': o.created_at,
            })

    if rec_type in ('all', 'booking', 'bookings', 'service', 'services'):
        b_qs = ServiceBooking.objects.filter(customer=user).select_related('quick_service')
        if status_filter:
            b_qs = b_qs.filter(status__iexact=status_filter)
        for b in b_qs:
            entries.append({
                'record_type': 'booking',
                'id': b.id,
                'reference': b.booking_number,
                'title': b.package_name or (b.quick_service.title if b.quick_service else 'Home Service'),
                'item_count': 1,
                'image': abs_media_url(request, b.quick_service.image, b.quick_service.image_url) if b.quick_service else '',
                'status': b.status,
                'status_display': b.get_status_display(),
                'payment_method': b.payment_method or 'COD',
                'payment_status': b.payment_status or 'pending',
                'total_amount': float(b.total_amount),
                'scheduled_date': b.scheduled_date.strftime('%Y-%m-%d') if b.scheduled_date else '',
                'time_slot': b.time_slot or '',
                'created_at': b.created_at.strftime('%Y-%m-%d %H:%M'),
                '_sort_dt': b.created_at,
            })

    entries.sort(key=lambda item: item['_sort_dt'], reverse=True)
    for e in entries:
        e.pop('_sort_dt', None)

    page_items, page_meta = paginate_items(entries, request, default_page_size=20)
    return JsonResponse({
        'status': 'success',
        'type': rec_type,
        'pagination': page_meta,
        'history': page_items,
    })


# ---------------------------------------------------------------------------
# D1. PUSH NOTIFICATIONS
# ---------------------------------------------------------------------------

@csrf_exempt
def customer_register_device_api(request):
    """Register or update customer push notification device token (Android FCM / iOS APNs)."""
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'POST method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    data = _get_payload(request)
    token = str(data.get('token') or data.get('fcm_token') or data.get('device_token') or '').strip()
    platform = str(data.get('platform') or 'android').strip().lower()
    device_id = str(data.get('device_id') or '').strip()

    if not token:
        return JsonResponse({'status': 'error', 'message': "Field 'token' is required."}, status=400)
    if platform not in ('android', 'ios', 'web'):
        platform = 'android'

    obj, _ = CustomerDeviceToken.objects.update_or_create(
        user=user,
        token=token,
        defaults={'platform': platform, 'device_id': device_id, 'is_active': True},
    )
    return JsonResponse({
        'status': 'success',
        'message': 'Device registered for push notifications.',
        'device': {'id': obj.id, 'platform': obj.platform, 'is_active': obj.is_active},
    })


def customer_notifications_api(request):
    """List customer notifications with unread count and pagination."""
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    qs = CustomerNotification.objects.filter(user=user).order_by('-created_at')
    if str(request.GET.get('unread_only', '')).lower() == 'true':
        qs = qs.filter(is_read=False)

    notif_type = (request.GET.get('type') or '').strip().lower()
    if notif_type:
        qs = qs.filter(notification_type=notif_type)

    unread_count = CustomerNotification.objects.filter(user=user, is_read=False).count()
    page_qs, page_meta = paginate_items(qs, request, default_page_size=25)

    items = [
        {
            'id': n.id,
            'title': n.title,
            'message': n.message,
            'type': n.notification_type,
            'reference_id': n.reference_id or '',
            'data': n.data or {},
            'is_read': n.is_read,
            'created_at': n.created_at.strftime('%Y-%m-%d %H:%M'),
        }
        for n in page_qs
    ]
    return JsonResponse({
        'status': 'success',
        'unread_count': unread_count,
        'pagination': page_meta,
        'notifications': items,
    })


@csrf_exempt
def customer_notifications_read_api(request):
    """Mark one notification (`notification_id`) or all notifications (`mark_all=true`) as read."""
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'POST method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    data = _get_payload(request)
    mark_all = str(data.get('mark_all', '')).lower() == 'true'
    notif_id = data.get('notification_id')

    if mark_all:
        updated = CustomerNotification.objects.filter(user=user, is_read=False).update(is_read=True)
    elif notif_id:
        updated = CustomerNotification.objects.filter(id=notif_id, user=user).update(is_read=True)
        if not updated and not CustomerNotification.objects.filter(id=notif_id, user=user).exists():
            return JsonResponse({'status': 'error', 'message': 'Notification not found'}, status=404)
    else:
        return JsonResponse({'status': 'error', 'message': 'Provide notification_id or mark_all=true.'}, status=400)

    unread_count = CustomerNotification.objects.filter(user=user, is_read=False).count()
    return JsonResponse({
        'status': 'success',
        'updated': updated,
        'unread_count': unread_count,
    })


# ---------------------------------------------------------------------------
# D2. OFFERS & PROMOTIONAL BANNERS
# ---------------------------------------------------------------------------

def customer_banners_offers_api(request):
    """Fetch active promotional banners, promotional coupons, and featured product deals."""
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required'}, status=405)

    now = timezone.now()
    banner_type = (request.GET.get('banner_type') or request.GET.get('type') or '').strip().lower()

    banners_qs = PromotionalBanner.objects.filter(
        is_active=True
    ).filter(
        Q(valid_from__isnull=True) | Q(valid_from__lte=now)
    ).filter(
        Q(valid_until__isnull=True) | Q(valid_until__gte=now)
    ).select_related('coupon')
    if banner_type in ('ecommerce', 'service', 'general'):
        banners_qs = banners_qs.filter(Q(banner_type=banner_type) | Q(banner_type='general'))

    banners = []
    for b in banners_qs:
        banners.append({
            'id': b.id,
            'title': b.title,
            'subtitle': b.subtitle or '',
            'badge_text': b.badge_text or '',
            'banner_type': b.banner_type,
            'image': abs_media_url(request, b.image, b.image_url),
            'target_type': b.target_type,
            'target_id': b.target_id,
            'coupon_code': b.coupon.code if b.coupon else None,
            'valid_until': b.valid_until.strftime('%Y-%m-%d %H:%M') if b.valid_until else None,
        })

    coupons_qs = Coupon.objects.filter(
        is_active=True
    ).filter(
        Q(valid_from__isnull=True) | Q(valid_from__lte=now)
    ).filter(
        Q(valid_until__isnull=True) | Q(valid_until__gte=now)
    )
    offers = [
        {
            'code': c.code,
            'description': c.description or '',
            'discount_type': c.discount_type,
            'discount_value': float(c.discount_value),
            'min_order_amount': float(c.min_order_amount),
            'max_discount_amount': float(c.max_discount_amount) if c.max_discount_amount else None,
            'valid_until': c.valid_until.strftime('%Y-%m-%d %H:%M') if c.valid_until else 'No expiry',
        }
        for c in coupons_qs
        if c.usage_count < c.usage_limit
    ]

    featured_deals = [
        {
            'id': p.id,
            'title': p.title,
            'sale_price': float(p.sale_price),
            'mrp_price': float(p.mrp_price),
            'discount_percent': p.discount_percent,
            'image': abs_media_url(request, p.image, p.image_url),
        }
        for p in Product.objects.filter(status='active', is_featured=True)[:8]
    ]

    return JsonResponse({
        'status': 'success',
        'banners': banners,
        'offers': offers,
        'featured_deals': featured_deals,
    })


# ---------------------------------------------------------------------------
# D3. BASIC WALLET
# ---------------------------------------------------------------------------

def customer_wallet_api(request):
    """Get Customer Basic Wallet balance and recent transactions."""
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    wallet = get_or_create_customer_wallet(user)
    recent_txns = wallet.transactions.all()[:10]
    return JsonResponse({
        'status': 'success',
        'wallet': {
            'balance': float(wallet.balance),
            'total_credited': float(wallet.total_credited),
            'total_spent': float(wallet.total_spent),
            'updated_at': wallet.updated_at.strftime('%Y-%m-%d %H:%M'),
        },
        'recent_transactions': [
            {
                'id': t.id,
                'amount': float(t.amount),
                'transaction_type': t.transaction_type,
                'source': t.source,
                'reference_id': t.reference_id or '',
                'description': t.description,
                'created_at': t.created_at.strftime('%Y-%m-%d %H:%M'),
            }
            for t in recent_txns
        ],
    })


def customer_wallet_transactions_api(request):
    """Paginated Customer Wallet transaction history."""
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    wallet = get_or_create_customer_wallet(user)
    qs = CustomerWalletTransaction.objects.filter(wallet=wallet)
    txn_type = (request.GET.get('type') or '').strip().lower()
    if txn_type in ('credit', 'debit', 'refund'):
        qs = qs.filter(transaction_type=txn_type)

    page_qs, page_meta = paginate_items(qs, request, default_page_size=25)
    txns = [
        {
            'id': t.id,
            'amount': float(t.amount),
            'transaction_type': t.transaction_type,
            'source': t.source,
            'reference_id': t.reference_id or '',
            'description': t.description,
            'created_at': t.created_at.strftime('%Y-%m-%d %H:%M'),
        }
        for t in page_qs
    ]
    return JsonResponse({
        'status': 'success',
        'balance': float(wallet.balance),
        'pagination': page_meta,
        'transactions': txns,
    })


@csrf_exempt
def customer_wallet_add_money_api(request):
    """Add balance to Customer Basic Wallet."""
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'POST method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    data = _get_payload(request)
    try:
        amount = Decimal(str(data.get('amount', '0'))).quantize(Decimal('0.01'))
    except Exception:
        return JsonResponse({'status': 'error', 'message': 'Valid numeric amount is required.'}, status=400)

    if amount <= Decimal('0.00') or amount > Decimal('100000.00'):
        return JsonResponse({'status': 'error', 'message': 'Top-up amount must be between ₹1 and ₹100,000.'}, status=400)

    ref_id = str(data.get('reference_id') or data.get('transaction_id') or '').strip()
    wallet, txn = credit_customer_wallet(
        user=user,
        amount=amount,
        source='topup',
        reference_id=ref_id,
        description=f"Added ₹{amount:.2f} to wallet" + (f" (Ref: {ref_id})" if ref_id else ''),
        txn_type='credit',
    )
    return JsonResponse({
        'status': 'success',
        'message': f'₹{amount:.2f} added to your wallet.',
        'balance': float(wallet.balance),
        'transaction': {
            'id': txn.id,
            'amount': float(txn.amount),
            'transaction_type': txn.transaction_type,
            'source': txn.source,
            'reference_id': txn.reference_id or '',
            'created_at': txn.created_at.strftime('%Y-%m-%d %H:%M'),
        },
    }, status=201)


# ---------------------------------------------------------------------------
# D4 & D5. CUSTOMER SUPPORT + FEEDBACK & COMPLAINTS
# ---------------------------------------------------------------------------

def _serialize_support_ticket(ticket, request=None, include_messages=False):
    out = {
        'id': ticket.id,
        'ticket_number': ticket.ticket_number,
        'ticket_type': ticket.ticket_type,
        'category': ticket.category,
        'order_id': ticket.order_id,
        'order_number': ticket.order.order_number if ticket.order else None,
        'booking_id': ticket.booking_id,
        'booking_number': ticket.booking.booking_number if ticket.booking else None,
        'subject': ticket.subject,
        'message': ticket.message,
        'rating': ticket.rating,
        'attachment': abs_media_url(request, ticket.attachment) if ticket.attachment else '',
        'status': ticket.status,
        'status_display': ticket.get_status_display(),
        'admin_response': ticket.admin_response or '',
        'resolved_at': ticket.resolved_at.strftime('%Y-%m-%d %H:%M') if ticket.resolved_at else None,
        'created_at': ticket.created_at.strftime('%Y-%m-%d %H:%M'),
        'updated_at': ticket.updated_at.strftime('%Y-%m-%d %H:%M'),
    }
    if include_messages:
        out['messages'] = [
            {
                'id': m.id,
                'sender_id': m.sender_id,
                'sender_name': m.sender.get_full_name() or m.sender.username,
                'sender_role': m.sender.role,
                'message': m.message,
                'attachment': abs_media_url(request, m.attachment) if m.attachment else '',
                'created_at': m.created_at.strftime('%Y-%m-%d %H:%M'),
            }
            for m in ticket.messages.select_related('sender').all()
        ]
    return out


def _create_support_or_feedback(request, user, forced_type=None):
    data = _get_payload(request)
    t_type = forced_type or str(data.get('ticket_type') or 'support').strip().lower()
    if t_type not in ('support', 'complaint', 'feedback'):
        return JsonResponse({'status': 'error', 'message': "ticket_type must be 'support', 'complaint', or 'feedback'."}, status=400)

    category = str(data.get('category') or ('app' if t_type == 'feedback' else 'other')).strip().lower()
    if category not in ('order', 'service', 'payment', 'delivery', 'refund', 'app', 'other'):
        category = 'other'

    subject = str(data.get('subject') or '').strip()
    message = str(data.get('message') or data.get('description') or '').strip()
    if not subject:
        return JsonResponse({'status': 'error', 'message': "Field 'subject' is required."}, status=400)
    if not message:
        return JsonResponse({'status': 'error', 'message': "Field 'message' is required."}, status=400)

    order_obj = None
    if data.get('order_id'):
        order_obj = ProductOrder.objects.filter(id=data['order_id'], customer=user).first()
        if not order_obj:
            return JsonResponse({'status': 'error', 'message': 'Referenced order not found.'}, status=404)

    booking_obj = None
    if data.get('booking_id'):
        booking_obj = ServiceBooking.objects.filter(id=data['booking_id'], customer=user).first()
        if not booking_obj:
            return JsonResponse({'status': 'error', 'message': 'Referenced service booking not found.'}, status=404)

    rating = None
    if data.get('rating') is not None and str(data.get('rating')).strip() != '':
        try:
            rating = int(data['rating'])
        except (ValueError, TypeError):
            return JsonResponse({'status': 'error', 'message': 'Rating must be an integer between 1 and 5.'}, status=400)
        if rating < 1 or rating > 5:
            return JsonResponse({'status': 'error', 'message': 'Rating must be between 1 and 5.'}, status=400)

    ticket = SupportFeedbackTicket(
        customer=user,
        ticket_type=t_type,
        category=category,
        order=order_obj,
        booking=booking_obj,
        subject=subject,
        message=message,
        rating=rating,
    )
    if 'attachment' in request.FILES:
        ticket.attachment = request.FILES['attachment']
    ticket.save()

    notify_customer(
        user=user,
        title=f"Ticket Received: {ticket.ticket_number}",
        message=f"We received your {ticket.get_ticket_type_display().lower()} regarding '{ticket.subject}'.",
        notification_type='support',
        reference_id=ticket.ticket_number,
        data={'ticket_number': ticket.ticket_number, 'ticket_type': ticket.ticket_type},
    )

    return JsonResponse({
        'status': 'success',
        'message': f'{ticket.get_ticket_type_display()} submitted successfully.',
        'ticket': _serialize_support_ticket(ticket, request=request),
    }, status=201)


def customer_support_info_api(request):
    """Return customer support contact information and FAQs."""
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required'}, status=405)

    settings_obj = GlobalSettings.objects.first()
    branding = SiteBranding.objects.first()
    email = (branding.contact_email if branding and branding.contact_email else None) or (settings_obj.contact_email if settings_obj else 'support@sindhiga.com')
    phone = (branding.support_phone if branding and branding.support_phone else None) or (settings_obj.support_phone if settings_obj else '+91 98765 43210')

    return JsonResponse({
        'status': 'success',
        'support': {
            'contact_email': email,
            'support_phone': phone,
            'working_hours': '9:00 AM - 9:00 PM IST (Mon-Sun)',
            'ticket_categories': ['order', 'service', 'payment', 'delivery', 'refund', 'app', 'other'],
            'faqs': [
                {'q': 'When can I cancel an e-commerce order?', 'a': 'Orders can be cancelled before packing/dispatch (in PENDING or CONFIRMED status). Prepaid amounts are refunded directly to your wallet.'},
                {'q': 'How do I request a return?', 'a': 'Open a DELIVERED order and submit a return request with your reason. Refunds are processed after return pickup.'},
                {'q': 'How do I reschedule or cancel a service booking?', 'a': 'Bookings can be cancelled before the service provider starts heading to your address.'},
                {'q': 'How does the wallet work?', 'a': 'You can top up your wallet balance and use it at checkout for products or home service bookings; refunds for cancelled prepaid orders/bookings are credited back here.'},
            ],
        },
    })


@csrf_exempt
def customer_support_tickets_api(request):
    """GET customer support tickets or POST a new support ticket."""
    if request.method not in ('GET', 'POST'):
        return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    if request.method == 'POST':
        return _create_support_or_feedback(request, user, forced_type='support')

    qs = SupportFeedbackTicket.objects.filter(customer=user, ticket_type='support').select_related('order', 'booking')
    status_filter = (request.GET.get('status') or '').strip().lower()
    if status_filter:
        qs = qs.filter(status=status_filter)

    page_qs, page_meta = paginate_items(qs, request, default_page_size=20)
    return JsonResponse({
        'status': 'success',
        'pagination': page_meta,
        'tickets': [_serialize_support_ticket(t, request=request) for t in page_qs],
    })


def customer_support_ticket_detail_api(request, ticket_number):
    """GET detail and conversation thread for a customer support/feedback/complaint ticket."""
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    ticket = SupportFeedbackTicket.objects.filter(
        ticket_number__iexact=str(ticket_number).strip(),
        customer=user,
    ).select_related('order', 'booking').first()
    if not ticket:
        return JsonResponse({'status': 'error', 'message': 'Ticket not found'}, status=404)

    return JsonResponse({
        'status': 'success',
        'ticket': _serialize_support_ticket(ticket, request=request, include_messages=True),
    })


@csrf_exempt
def customer_support_ticket_reply_api(request, ticket_number):
    """POST a reply message on customer's own support/complaint ticket."""
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'POST method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    ticket = SupportFeedbackTicket.objects.filter(
        ticket_number__iexact=str(ticket_number).strip(),
        customer=user,
    ).first()
    if not ticket:
        return JsonResponse({'status': 'error', 'message': 'Ticket not found'}, status=404)

    data = _get_payload(request)
    msg_text = str(data.get('message') or '').strip()
    if not msg_text and 'attachment' not in request.FILES:
        return JsonResponse({'status': 'error', 'message': "Field 'message' or attachment is required."}, status=400)

    msg = SupportTicketMessage(ticket=ticket, sender=user, message=msg_text or 'Attachment added')
    if 'attachment' in request.FILES:
        msg.attachment = request.FILES['attachment']
    msg.save()

    if ticket.status == 'closed':
        ticket.status = 'in_progress'
        ticket.save(update_fields=['status'])

    return JsonResponse({
        'status': 'success',
        'message': 'Reply added successfully.',
        'reply_id': msg.id,
        'ticket_status': ticket.status,
    }, status=201)


@csrf_exempt
def customer_feedback_api(request):
    """POST customer feedback or complaint, or GET customer's feedback & complaints list."""
    if request.method not in ('GET', 'POST'):
        return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    if request.method == 'POST':
        data = _get_payload(request)
        req_type = str(data.get('ticket_type') or data.get('type') or 'feedback').strip().lower()
        if req_type not in ('feedback', 'complaint'):
            req_type = 'feedback'
        return _create_support_or_feedback(request, user, forced_type=req_type)

    qs = SupportFeedbackTicket.objects.filter(
        customer=user,
        ticket_type__in=['feedback', 'complaint'],
    ).select_related('order', 'booking')
    req_type = (request.GET.get('type') or '').strip().lower()
    if req_type in ('feedback', 'complaint'):
        qs = qs.filter(ticket_type=req_type)

    page_qs, page_meta = paginate_items(qs, request, default_page_size=20)
    return JsonResponse({
        'status': 'success',
        'pagination': page_meta,
        'items': [_serialize_support_ticket(t, request=request) for t in page_qs],
    })


# ---------------------------------------------------------------------------
# ADMIN MANAGEMENT LINKAGE FOR FEEDBACK & COMPLAINTS (Flowchart B <-> D)
# ---------------------------------------------------------------------------

def admin_support_feedback_list_api(request):
    """Admin view of customer support tickets, complaints, and feedback."""
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required'}, status=405)
    user = _auth_user(request)
    if not _is_admin(user):
        return JsonResponse({'status': 'error', 'message': 'Admin privileges required'}, status=403)

    qs = SupportFeedbackTicket.objects.all().select_related('customer', 'order', 'booking')
    t_type = (request.GET.get('ticket_type') or '').strip().lower()
    if t_type in ('support', 'complaint', 'feedback'):
        qs = qs.filter(ticket_type=t_type)
    status_filter = (request.GET.get('status') or '').strip().lower()
    if status_filter:
        qs = qs.filter(status=status_filter)
    cust_id = request.GET.get('customer_id')
    if cust_id:
        qs = qs.filter(customer_id=cust_id)

    page_qs, page_meta = paginate_items(qs, request, default_page_size=25)
    tickets = []
    for t in page_qs:
        row = _serialize_support_ticket(t, request=request)
        row['customer_id'] = t.customer_id
        row['customer_name'] = t.customer.get_full_name() or t.customer.username
        tickets.append(row)

    return JsonResponse({'status': 'success', 'pagination': page_meta, 'tickets': tickets})


@csrf_exempt
def admin_support_feedback_respond_api(request, ticket_number):
    """Admin updates ticket status/response and notifies customer."""
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'POST method required'}, status=405)
    user = _auth_user(request)
    if not _is_admin(user):
        return JsonResponse({'status': 'error', 'message': 'Admin privileges required'}, status=403)

    ticket = SupportFeedbackTicket.objects.filter(ticket_number__iexact=str(ticket_number).strip()).select_related('customer').first()
    if not ticket:
        return JsonResponse({'status': 'error', 'message': 'Ticket not found'}, status=404)

    data = _get_payload(request)
    new_status = str(data.get('status') or ticket.status).strip().lower()
    if new_status not in ('open', 'in_progress', 'resolved', 'closed'):
        return JsonResponse({'status': 'error', 'message': 'Invalid ticket status.'}, status=400)

    admin_response = str(data.get('admin_response') or data.get('message') or '').strip()
    ticket.status = new_status
    if admin_response:
        ticket.admin_response = admin_response
        SupportTicketMessage.objects.create(ticket=ticket, sender=user, message=admin_response)
    if new_status in ('resolved', 'closed'):
        ticket.resolved_by = user
        ticket.resolved_at = timezone.now()
    ticket.save()

    notify_customer(
        user=ticket.customer,
        title=f"Support Update: {ticket.ticket_number}",
        message=admin_response or f"Your ticket status is now {ticket.get_status_display()}.",
        notification_type='support',
        reference_id=ticket.ticket_number,
        data={'ticket_number': ticket.ticket_number, 'status': ticket.status},
    )

    return JsonResponse({
        'status': 'success',
        'message': 'Ticket updated and customer notified.',
        'ticket': _serialize_support_ticket(ticket, request=request, include_messages=True),
    })
