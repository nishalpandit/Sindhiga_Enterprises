import secrets
from datetime import date, datetime
from decimal import Decimal
from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.utils import timezone
from django.db import transaction
from django.db.models import Avg, Count, Q

from .models import (
    CustomerAddress,
    Category,
    Coupon,
    QuickService,
    ServiceBooking,
    ServiceTimeSlot,
    ServiceReview,
)
from .sindhiga_ecommerce_views import _auth_user, _get_payload
from .gst_invoice import (
    build_booking_gst_invoice,
    compact_gst_summary,
    render_gst_invoice_html,
)
from .live_tracking import build_booking_map_tracking
from .customer_services import (
    MAX_SERVICE_RADIUS_KM,
    abs_media_url,
    check_location_serviceability,
    check_pincode_serviceability,
    credit_customer_wallet,
    debit_customer_wallet,
    distance_within_radius,
    effective_service_radius,
    find_nearby_available_providers,
    format_address_text,
    notify_customer,
    paginate_items,
    parse_geo_pair,
    resolve_service_coords,
)


def _serialize_service_item(srv, request=None, distance_km=None):
    agg = ServiceReview.objects.filter(
        Q(quick_service=srv) | Q(vendor=srv.vendor),
        status='published',
    ).aggregate(avg=Avg('rating'), cnt=Count('id'))
    vp = getattr(srv.vendor, 'vendor_profile', None) if srv.vendor_id else None
    rating = round(float(agg['avg']), 1) if agg['avg'] else (float(vp.rating) if vp and vp.rating else 4.8)
    main_img = abs_media_url(request, srv.image, srv.image_url)
    gallery_imgs = [main_img] if main_img else []
    for gi in srv.gallery_images.all():
        if gi.image:
            g_url = abs_media_url(request, gi.image)
            if g_url and g_url not in gallery_imgs:
                gallery_imgs.append(g_url)
    svc_lat, svc_lng = resolve_service_coords(srv, allow_text_fallback=False)
    out = {
        'id': srv.id,
        'title': srv.title,
        'description': srv.description or '',
        'category_id': srv.category_id,
        'category_name': srv.category.name if srv.category else 'General',
        'subcategory_id': srv.subcategory_id,
        'subcategory_name': srv.subcategory.name if srv.subcategory else '',
        'price': float(srv.base_price) if srv.base_price else 0.0,
        'base_price': float(srv.base_price) if srv.base_price else 0.0,
        'duration': srv.duration or '45 mins',
        'brand_name': srv.brand_name or '',
        'locality': srv.locality or '',
        'latitude': svc_lat,
        'longitude': svc_lng,
        'service_radius_km': effective_service_radius(srv),
        'tags': srv.tags or '',
        'service_packages': srv.service_packages or [],
        'inclusions': srv.inclusions or [],
        'exclusions': srv.exclusions or [],
        'delivery_mode': srv.delivery_mode,
        'image': main_img,
        'images': gallery_imgs,
        'rating': rating,
        'reviews_count': agg['cnt'] or 0,
    }
    if distance_km is not None:
        out['distance_km'] = distance_km
    return out


def _parse_slot_start_time(slot_label, slot_obj=None):
    raw = slot_obj.start_time if slot_obj else (slot_label.split('-')[0].strip() if '-' in str(slot_label) else str(slot_label).strip())
    for fmt in ('%I:%M %p', '%H:%M', '%H:%M:%S'):
        try:
            return datetime.strptime(raw.strip(), fmt).time()
        except ValueError:
            continue
    return None


def _serialize_booking_detail(booking, request=None):
    provider_info = None
    if booking.vendor:
        vp = getattr(booking.vendor, 'vendor_profile', None)
        vp_img = (vp.image or vp.profile_image) if vp else None
        photo_url = abs_media_url(request, vp_img) if vp_img else None
        provider_info = {
            'id': booking.vendor_id,
            'name': (vp.company_name if vp and vp.company_name else None) or booking.vendor.get_full_name() or booking.vendor.username,
            'phone': vp.mobile if vp and vp.mobile else '',
            'image': photo_url,
            'photo': photo_url,
            'rating': float(vp.rating) if vp and vp.rating else 4.8,
            'experience': f"{vp.experience} years" if vp and vp.experience else 'Certified Expert',
        }

    status_weights = {
        'pending': 1,
        'assigned': 2,
        'accepted': 3,
        'heading': 4,
        'in_progress': 5,
        'completed': 6,
    }
    cur_w = status_weights.get(booking.status, 0)

    timeline = [
        {'step': 'Booking Placed', 'code': 'pending', 'done': cur_w >= 1 or booking.status in ('cancelled', 'rejected')},
        {'step': 'Provider Assigned', 'code': 'assigned', 'done': cur_w >= 2},
        {'step': 'Provider Accepted', 'code': 'accepted', 'done': cur_w >= 3},
        {'step': 'On The Way', 'code': 'heading', 'done': cur_w >= 4},
        {'step': 'Work In Progress', 'code': 'in_progress', 'done': cur_w >= 5},
        {'step': 'Completed', 'code': 'completed', 'done': cur_w >= 6},
    ]
    if booking.status == 'cancelled':
        timeline.append({'step': 'Cancelled', 'code': 'cancelled', 'done': True})
    elif booking.status == 'rejected':
        timeline.append({'step': 'Provider Rejected (Reassigning)', 'code': 'rejected', 'done': True})

    review_obj = getattr(booking, 'review', None)
    review_data = None
    if review_obj:
        review_data = {
            'id': review_obj.id,
            'rating': review_obj.rating,
            'title': review_obj.review_title or '',
            'comment': review_obj.comment or '',
            'created_at': review_obj.created_at.strftime('%Y-%m-%d %H:%M'),
        }

    booking_invoice = build_booking_gst_invoice(booking)
    map_tracking = build_booking_map_tracking(booking, request=request)
    return {
        'booking_id': booking.id,
        'booking_number': booking.booking_number,
        'service_id': booking.quick_service_id,
        'service_title': booking.package_name or (booking.quick_service.title if booking.quick_service else 'Home Service'),
        'service_image': abs_media_url(request, booking.quick_service.image, booking.quick_service.image_url) if booking.quick_service else '',
        'booking_date': booking.scheduled_date.strftime('%Y-%m-%d') if booking.scheduled_date else '',
        'time_slot': booking.time_slot or (booking.scheduled_time.strftime('%I:%M %p') if booking.scheduled_time else 'Standard Slot'),
        'status': booking.status,
        'status_display': booking.get_status_display(),
        'total_amount': float(booking.total_amount),
        'additional_charges': float(booking.additional_charges or 0),
        'additional_notes': booking.additional_notes or '',
        'customer_notes': booking.customer_notes or '',
        'rejection_reason': booking.rejection_reason or '',
        'otp_code': booking.otp_code,
        'payment_method': booking.payment_method or 'COD',
        'payment_status': booking.payment_status or 'pending',
        'transaction_reference': booking.transaction_reference or '',
        'service_location': booking.service_address,
        'provider': provider_info,
        'timeline': timeline,
        'review': review_data,
        'map_tracking': map_tracking,
        'gst_summary': compact_gst_summary(booking_invoice),
        'invoice_available': True,
        'can_cancel': booking.status in ('pending', 'assigned', 'accepted'),
        'can_review': booking.status == 'completed' and review_obj is None and booking.vendor_id is not None,
        'can_confirm_payment': (booking.payment_method or '').upper() == 'ONLINE' and (booking.payment_status or '').lower() != 'paid' and booking.status != 'cancelled',
        'completed_at': booking.completed_at.strftime('%Y-%m-%d %H:%M') if booking.completed_at else None,
        'created_at': booking.created_at.strftime('%Y-%m-%d %H:%M'),
    }


# TIME SLOTS, CATALOG & PRICING

def service_time_slots_api(request):
    """List available service booking time slots, optionally checked against a date."""
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required'}, status=405)

    req_date = None
    raw_date = (request.GET.get('date') or '').strip()
    if raw_date:
        try:
            req_date = date.fromisoformat(raw_date)
        except ValueError:
            return JsonResponse({'status': 'error', 'message': 'date must use YYYY-MM-DD format.'}, status=400)

    now = timezone.localtime(timezone.now()) if timezone.is_aware(timezone.now()) else timezone.now()
    today = now.date()
    now_time = now.time().replace(tzinfo=None)

    from datetime import time as dt_time
    from .time_slots import format_slot_time, normalize_label_times

    slots = list(ServiceTimeSlot.objects.filter(is_active=True).order_by('order', 'id'))
    slots.sort(key=lambda s: (s.order, _parse_slot_start_time(s.label, s) or dt_time.max, s.id))
    result = []
    for s in slots:
        start_t = _parse_slot_start_time(s.label, s)
        is_past = False
        if req_date:
            is_past = req_date < today or (req_date == today and start_t is not None and start_t <= now_time)
        result.append({
            'id': s.id,
            'start_time': format_slot_time(s.start_time),
            'end_time': format_slot_time(s.end_time),
            'label': normalize_label_times(s.label),
            'is_past': is_past,
            'available': not is_past,
        })
    return JsonResponse({'status': 'success', 'date': raw_date or None, 'time_slots': result})


def service_catalog_api(request):
    """List active home service categories, subcategories, and category/subcategory offerings."""
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required'}, status=405)

    user_lat, user_lng, geo_err = parse_geo_pair(
        request.GET.get('lat') or request.GET.get('latitude'),
        request.GET.get('lng') or request.GET.get('longitude'),
    )
    if geo_err:
        return JsonResponse({'status': 'error', 'message': geo_err}, status=400)

    req_radius = request.GET.get('radius')
    has_user_coords = user_lat is not None and user_lng is not None

    def filter_and_serialize(srv):
        if not has_user_coords:
            return _serialize_service_item(srv, request=request)
        svc_lat, svc_lng = resolve_service_coords(srv, allow_text_fallback=True)
        if svc_lat is None or svc_lng is None:
            return None
        max_km = effective_service_radius(srv, requested_radius=req_radius)
        ok, dist = distance_within_radius(user_lat, user_lng, svc_lat, svc_lng, max_radius_km=max_km)
        if not ok:
            return None
        return _serialize_service_item(srv, request=request, distance_km=dist)

    categories = Category.objects.filter(
        status='active',
        service_type__in=['quick_service', 'both'],
    ).order_by('name')

    cat_list = []
    for cat in categories:
        subs = cat.subcategories.filter(status='active').order_by('name')
        sub_list = []
        sub_service_ids = set()
        for s in subs:
            services_qs = QuickService.objects.filter(
                subcategory=s, status='active', approval_status='approved'
            ).select_related('category', 'subcategory', 'vendor', 'vendor__vendor_profile', 'location')
            srv_list = []
            for srv in services_qs:
                sub_service_ids.add(srv.id)
                item = filter_and_serialize(srv)
                if item is not None:
                    srv_list.append(item)
            sub_list.append({
                'id': s.id,
                'name': s.name,
                'services': srv_list,
            })

        direct_qs = QuickService.objects.filter(
            category=cat, status='active', approval_status='approved'
        ).exclude(id__in=sub_service_ids).select_related('category', 'subcategory', 'vendor', 'vendor__vendor_profile', 'location')
        direct_services = []
        for srv in direct_qs:
            item = filter_and_serialize(srv)
            if item is not None:
                direct_services.append(item)

        total_services = sum(len(sub['services']) for sub in sub_list) + len(direct_services)
        cat_list.append({
            'id': cat.id,
            'name': cat.name,
            'icon': cat.icon_class or 'fa-screwdriver-wrench',
            'icon_color': cat.icon_color,
            'image': abs_media_url(request, cat.image) or None,
            'services_count': total_services,
            'subcategories': sub_list,
            'services': direct_services,
        })
    availability, _ = check_location_serviceability(
        lat=user_lat,
        lng=user_lng,
        city=request.GET.get('city') or '',
        state=request.GET.get('state') or '',
        location_text=request.GET.get('location') or '',
        radius_km=req_radius,
    )
    return JsonResponse({
        'status': 'success',
        'radius_km': min(float(req_radius or MAX_SERVICE_RADIUS_KM), MAX_SERVICE_RADIUS_KM) if has_user_coords else None,
        'serviceable': availability['serviceable'] if availability else False,
        'availability_status': availability['availability_status'] if availability else 'location_required',
        'availability_label': availability['availability_label'] if availability else 'Select your location',
        'availability': availability,
        'catalog': cat_list,
    })


def service_location_availability_api(request):
    """Check whether home-service providers are available within 10 km / pincode or coming soon."""
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required'}, status=405)

    pincode = (request.GET.get('pincode') or '').strip()
    if pincode:
        pin_check = check_pincode_serviceability(pincode, service_type='services')
        if not pin_check['serviceable']:
            return JsonResponse({
                'status': 'success',
                **pin_check,
                'available_services_count': 0,
                'available_providers_count': 0,
            })

    service_id = request.GET.get('service_id')
    category_id = request.GET.get('category_id')
    if service_id is not None and str(service_id).strip() and not str(service_id).strip().isdigit():
        return JsonResponse({'status': 'error', 'message': 'service_id must be numeric.'}, status=400)
    if category_id is not None and str(category_id).strip() and not str(category_id).strip().isdigit():
        return JsonResponse({'status': 'error', 'message': 'category_id must be numeric.'}, status=400)

    availability, geo_err = check_location_serviceability(
        lat=request.GET.get('lat') or request.GET.get('latitude'),
        lng=request.GET.get('lng') or request.GET.get('longitude'),
        city=request.GET.get('city') or '',
        state=request.GET.get('state') or '',
        location_text=request.GET.get('location') or '',
        radius_km=request.GET.get('radius'),
        service_id=int(service_id) if service_id and str(service_id).strip().isdigit() else None,
        category_id=int(category_id) if category_id and str(category_id).strip().isdigit() else None,
    )
    if geo_err:
        return JsonResponse({'status': 'error', 'message': geo_err}, status=400)

    if pincode:
        availability['pincode'] = pincode
    return JsonResponse({'status': 'success', **availability})


@csrf_exempt
def pincode_check_api(request):
    """Public check whether a pincode is serviceable for products and/or services, or Coming Soon."""
    if request.method not in ('GET', 'POST'):
        return JsonResponse({'status': 'error', 'message': 'GET or POST method required'}, status=405)
    data = request.GET if request.method == 'GET' else _get_payload(request)
    pincode = (data.get('pincode') or '').strip()
    if not pincode:
        return JsonResponse({'status': 'error', 'message': 'pincode is required.'}, status=400)
    service_type = (data.get('type') or data.get('service_type') or 'both').strip().lower()
    result = check_pincode_serviceability(pincode, service_type=service_type)
    return JsonResponse({'status': 'success', **result})


def nearby_providers_api(request):
    """Fetch nearby KYC-verified, online service providers within 10 km."""
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required'}, status=405)

    pincode = (request.GET.get('pincode') or '').strip()
    if pincode:
        pin_check = check_pincode_serviceability(pincode, service_type='services')
        if not pin_check['serviceable']:
            return JsonResponse({
                'status': 'success',
                **pin_check,
                'count': 0,
                'providers': [],
            })

    lat, lng, geo_err = parse_geo_pair(
        request.GET.get('lat') or request.GET.get('latitude'),
        request.GET.get('lng') or request.GET.get('longitude'),
    )
    if geo_err:
        return JsonResponse({'status': 'error', 'message': geo_err}, status=400)
    if lat is None or lng is None:
        return JsonResponse({'status': 'error', 'message': 'lat and lng are required.'}, status=400)

    service = None
    sid = (request.GET.get('service_id') or '').strip()
    if sid.isdigit():
        service = QuickService.objects.filter(pk=int(sid), status='active', approval_status='approved').first()
    cid = (request.GET.get('category_id') or '').strip()
    category_id = int(cid) if cid.isdigit() else None
    providers = find_nearby_available_providers(
        lat,
        lng,
        service=service,
        category_id=category_id,
        max_radius_km=request.GET.get('radius') or MAX_SERVICE_RADIUS_KM,
    )
    if not providers:
        return JsonResponse({
            'status': 'success',
            'serviceable': False,
            'coming_soon': True,
            'availability_status': 'coming_soon',
            'availability_label': 'Coming Soon',
            'message': 'Coming Soon! No KYC-verified service providers are available within 10 km right now.',
            'count': 0,
            'providers': [],
        })
    return JsonResponse({
        'status': 'success',
        'serviceable': True,
        'coming_soon': False,
        'availability_status': 'available',
        'availability_label': 'Available',
        'count': len(providers),
        'providers': providers,
    })


def service_pricing_api(request, service_id):
    """Return upfront pricing, packages, inclusions/exclusions, and optional coupon discount estimate."""
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required'}, status=405)

    service = QuickService.objects.filter(
        id=service_id,
        status='active',
        approval_status='approved',
    ).filter(
        Q(category__isnull=True) | Q(category__service_type__in=['quick_service', 'both'])
    ).select_related('category', 'subcategory').first()
    if not service:
        return JsonResponse({'status': 'error', 'message': 'Home service not found.'}, status=404)

    packages = service.service_packages or []
    selected_pkg_name = (request.GET.get('package_name') or '').strip()
    pkg_idx = request.GET.get('package_index')

    base_amount = Decimal(str(service.base_price or '0.00'))
    chosen_package = None
    if selected_pkg_name and isinstance(packages, list):
        for pkg in packages:
            if isinstance(pkg, dict) and str(pkg.get('name', '')).strip().lower() == selected_pkg_name.lower():
                chosen_package = pkg
                break
    elif pkg_idx is not None and str(pkg_idx).isdigit() and isinstance(packages, list):
        idx = int(pkg_idx)
        if 0 <= idx < len(packages) and isinstance(packages[idx], dict):
            chosen_package = packages[idx]

    if chosen_package and chosen_package.get('price') is not None:
        try:
            base_amount = Decimal(str(chosen_package['price']))
        except Exception:
            pass

    coupon_code = (request.GET.get('coupon_code') or '').strip().upper()
    discount_amount = Decimal('0.00')
    coupon_error = None
    if coupon_code:
        coupon = Coupon.objects.filter(code__iexact=coupon_code).first()
        if not coupon:
            coupon_error = 'Invalid coupon code.'
        else:
            valid, reason = coupon.is_valid_for_amount(base_amount)
            if valid:
                discount_amount = Decimal(str(coupon.calculate_discount(base_amount)))
            else:
                coupon_error = reason

    final_amount = max(Decimal('0.00'), base_amount - discount_amount)
    availability = None
    if any(request.GET.get(k) for k in ('lat', 'latitude', 'lng', 'longitude', 'city', 'location')):
        availability, geo_err = check_location_serviceability(
            lat=request.GET.get('lat') or request.GET.get('latitude'),
            lng=request.GET.get('lng') or request.GET.get('longitude'),
            city=request.GET.get('city') or '',
            state=request.GET.get('state') or '',
            location_text=request.GET.get('location') or '',
            radius_km=request.GET.get('radius'),
            service=service,
        )
        if geo_err:
            return JsonResponse({'status': 'error', 'message': geo_err}, status=400)

    pricing_payload = {
        'service_id': service.id,
        'title': service.title,
        'category_name': service.category.name if service.category else 'General',
        'duration': service.duration or '45 mins',
        'base_price': float(service.base_price or 0),
        'selected_package': chosen_package,
        'packages': packages,
        'inclusions': service.inclusions or [],
        'exclusions': service.exclusions or [],
        'subtotal': float(base_amount),
        'coupon_code': coupon_code if coupon_code and not coupon_error else None,
        'discount_amount': float(discount_amount),
        'coupon_error': coupon_error,
        'final_amount': float(final_amount),
        'payment_methods': ['COD', 'ONLINE', 'WALLET'],
    }
    if availability is not None:
        pricing_payload['availability'] = availability

    return JsonResponse({'status': 'success', 'pricing': pricing_payload})


# SERVICE BOOKING, TRACKING & CANCELLATION APIS

@csrf_exempt
@transaction.atomic
def book_service_with_slot_api(request):
    """
    Creates a new home service booking with validated date, time slot, address, pricing, and payment.
    """
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'POST method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    data = _get_payload(request)
    service_id = data.get('service_id') or data.get('quick_service_id')
    if not service_id:
        return JsonResponse({'status': 'error', 'message': 'service_id is required.'}, status=400)

    service = QuickService.objects.filter(
        id=service_id,
        status='active',
        approval_status='approved',
    ).filter(
        Q(category__isnull=True) | Q(category__service_type__in=['quick_service', 'both'])
    ).first()
    if not service:
        return JsonResponse({'status': 'error', 'message': 'Selected service not found or unavailable.'}, status=404)

    booking_date_str = str(data.get('booking_date', '')).strip()
    if not booking_date_str:
        return JsonResponse({'status': 'error', 'message': 'booking_date (YYYY-MM-DD) is required.'}, status=400)
    try:
        booking_date = date.fromisoformat(booking_date_str)
    except ValueError:
        return JsonResponse({'status': 'error', 'message': 'booking_date must use YYYY-MM-DD format.'}, status=400)

    now = timezone.localtime(timezone.now()) if timezone.is_aware(timezone.now()) else timezone.now()
    today = now.date()
    if booking_date < today:
        return JsonResponse({'status': 'error', 'message': 'Cannot book a service in the past.'}, status=400)

    time_slot_id = data.get('time_slot_id')
    slot_obj = None
    slot_label = str(data.get('time_slot', '')).strip()

    if time_slot_id:
        slot_obj = ServiceTimeSlot.objects.filter(id=time_slot_id, is_active=True).first()
        if not slot_obj:
            return JsonResponse({'status': 'error', 'message': 'Selected time slot is not available.'}, status=400)
        slot_label = slot_obj.label
    elif not slot_label:
        return JsonResponse({'status': 'error', 'message': 'time_slot_id or time_slot is required.'}, status=400)

    parsed_start = _parse_slot_start_time(slot_label, slot_obj)
    if booking_date == today and parsed_start is not None and parsed_start <= now.time().replace(tzinfo=None):
        return JsonResponse({'status': 'error', 'message': 'Selected time slot has already passed for today.'}, status=400)

    address_id = data.get('address_id')
    address_obj = None
    if address_id:
        address_obj = CustomerAddress.objects.filter(id=address_id, user=user).first()
        if not address_obj:
            return JsonResponse({'status': 'error', 'message': 'Selected service address not found.'}, status=404)
    else:
        address_obj = CustomerAddress.objects.filter(user=user, is_default=True).first() or CustomerAddress.objects.filter(user=user).first()

    if address_obj:
        addr_text = format_address_text(address_obj)
        booking_pincode = str(data.get('pincode') or address_obj.pincode or '').strip()
    else:
        addr_text = str(data.get('address') or data.get('service_address') or '').strip()
        if not addr_text:
            return JsonResponse({'status': 'error', 'message': 'Please add or select a service address.'}, status=400)
        booking_pincode = str(data.get('pincode') or '').strip()

    pin_check = check_pincode_serviceability(booking_pincode, service_type='services')
    if not pin_check['serviceable']:
        return JsonResponse({
            'status': 'error',
            **pin_check,
        }, status=400)

    raw_lat = data.get('latitude') if 'latitude' in data else data.get('lat')
    raw_lng = data.get('longitude') if 'longitude' in data else data.get('lng')
    cust_lat, cust_lng, geo_err = parse_geo_pair(raw_lat, raw_lng)
    if geo_err:
        return JsonResponse({'status': 'error', 'message': geo_err}, status=400)
    if cust_lat is None and address_obj and address_obj.latitude is not None and address_obj.longitude is not None:
        cust_lat, cust_lng = float(address_obj.latitude), float(address_obj.longitude)

    svc_lat, svc_lng = resolve_service_coords(service, allow_text_fallback=False)
    if cust_lat is not None and cust_lng is not None and svc_lat is not None and svc_lng is not None:
        allowed_km = effective_service_radius(service)
        ok, dist = distance_within_radius(cust_lat, cust_lng, svc_lat, svc_lng, max_radius_km=allowed_km)
        if not ok:
            return JsonResponse({
                'status': 'error',
                'serviceable': False,
                'availability_status': 'coming_soon',
                'message': f"This service is only available within {allowed_km:.0f} km (selected location is {dist} km away). Coming soon to your area.",
            }, status=400)

    # Package / base pricing resolution
    total_amount = Decimal(str(getattr(service, 'base_price', None) or '299.00'))
    package_name = service.title
    req_pkg = str(data.get('package_name', '')).strip()
    if req_pkg and isinstance(service.service_packages, list):
        for pkg in service.service_packages:
            if isinstance(pkg, dict) and str(pkg.get('name', '')).strip().lower() == req_pkg.lower():
                package_name = f"{service.title} - {pkg.get('name')}"
                if pkg.get('price') is not None:
                    total_amount = Decimal(str(pkg['price']))
                break

    subtotal_amount = total_amount
    coupon_code = str(data.get('coupon_code', '')).strip().upper()
    discount_amount = Decimal('0.00')
    applied_coupon_code = None
    if coupon_code:
        coupon = Coupon.objects.select_for_update().filter(code__iexact=coupon_code).first()
        if not coupon:
            return JsonResponse({'status': 'error', 'message': 'Invalid coupon code.'}, status=400)
        valid, reason = coupon.is_valid_for_amount(subtotal_amount)
        if not valid:
            return JsonResponse({'status': 'error', 'message': reason}, status=400)
        discount_amount = Decimal(str(coupon.calculate_discount(subtotal_amount)))
        total_amount = max(Decimal('0.00'), subtotal_amount - discount_amount)
        coupon.usage_count += 1
        coupon.save(update_fields=['usage_count'])
        applied_coupon_code = coupon.code

    payment_method = str(data.get('payment_method', 'COD')).strip().upper()
    if payment_method not in ('COD', 'ONLINE', 'WALLET'):
        return JsonResponse({'status': 'error', 'message': "payment_method must be 'COD', 'ONLINE', or 'WALLET'."}, status=400)

    txn_ref = str(data.get('transaction_id') or data.get('transaction_reference') or '').strip()
    is_paid_online = payment_method == 'ONLINE' and (
        bool(txn_ref) or str(data.get('payment_verified', '')).lower() == 'true'
    )
    payment_status = 'PAID' if (is_paid_online or total_amount == Decimal('0.00')) else 'pending'

    otp_code = f"{secrets.randbelow(900000) + 100000}"

    additional_notes = f"Coupon {applied_coupon_code} (-₹{discount_amount:.2f})" if applied_coupon_code else ''

    booking = ServiceBooking.objects.create(
        customer=user,
        vendor=None,
        quick_service=service,
        package_name=package_name,
        scheduled_date=booking_date,
        scheduled_time=parsed_start,
        time_slot=slot_label,
        service_address=addr_text,
        customer_latitude=Decimal(f"{cust_lat:.6f}") if cust_lat is not None else None,
        customer_longitude=Decimal(f"{cust_lng:.6f}") if cust_lng is not None else None,
        total_amount=total_amount,
        payment_method=payment_method,
        payment_status=payment_status,
        transaction_reference=txn_ref or None,
        status='pending',
        otp_code=otp_code,
        customer_notes=str(data.get('customer_notes', '')).strip(),
        additional_notes=additional_notes,
    )

    if payment_method == 'WALLET':
        if total_amount > Decimal('0.00'):
            ok, res = debit_customer_wallet(
                user=user,
                amount=total_amount,
                source='booking_payment',
                reference_id=booking.booking_number,
                booking=booking,
                description=f"Payment for service booking {booking.booking_number}",
                notify=False,
            )
            if not ok:
                transaction.set_rollback(True)
                return JsonResponse({'status': 'error', 'message': res}, status=400)
            booking.transaction_reference = f"WALLET-{res.id}"
        else:
            booking.transaction_reference = 'WALLET-FREE'
        booking.payment_status = 'PAID'
        booking.save(update_fields=['payment_status', 'transaction_reference'])

    notify_customer(
        user=user,
        title=f"Booking Confirmed: {booking.booking_number}",
        message=f"{booking.package_name} scheduled on {booking.scheduled_date} ({booking.time_slot}).",
        notification_type='booking',
        reference_id=booking.booking_number,
        data={'booking_id': booking.id, 'booking_number': booking.booking_number, 'status': booking.status},
    )

    nearby_providers = (
        find_nearby_available_providers(cust_lat, cust_lng, service=service)
        if (cust_lat is not None and cust_lng is not None)
        else []
    )

    detail = _serialize_booking_detail(booking, request=request)
    return JsonResponse({
        'status': 'success',
        'message': 'Service booking created successfully! We will assign the nearest professional.',
        'booking_id': booking.id,
        'booking_number': booking.booking_number,
        'service_title': booking.package_name,
        'booking_date': str(booking.scheduled_date),
        'time_slot': booking.time_slot,
        'otp_code': booking.otp_code,
        'status': booking.status,
        'status_display': booking.get_status_display(),
        'payment_method': booking.payment_method,
        'payment_status': booking.payment_status,
        'subtotal': float(subtotal_amount),
        'coupon_code': applied_coupon_code,
        'discount_amount': float(discount_amount),
        'total_amount': float(booking.total_amount),
        'nearby_providers_count': len(nearby_providers),
        'nearby_providers': nearby_providers,
        'booking': detail,
    }, status=201)


@csrf_exempt
@transaction.atomic
def booking_payment_confirm_api(request, booking_id):
    """Confirm ONLINE or WALLET payment for an existing service booking."""
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'POST method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    booking = ServiceBooking.objects.select_for_update().filter(id=booking_id, customer=user).first()
    if not booking:
        return JsonResponse({'status': 'error', 'message': 'Service booking not found'}, status=404)

    if booking.status == 'cancelled':
        return JsonResponse({'status': 'error', 'message': 'Cannot pay for a cancelled booking.'}, status=400)
    if (booking.payment_status or '').upper() == 'PAID':
        return JsonResponse({
            'status': 'success',
            'message': 'Booking payment is already completed.',
            'payment_status': booking.payment_status,
        })

    data = _get_payload(request)
    method = str(data.get('payment_method') or booking.payment_method or 'ONLINE').strip().upper()
    if method == 'WALLET':
        if booking.total_amount > Decimal('0.00'):
            ok, res = debit_customer_wallet(
                user=user,
                amount=booking.total_amount,
                source='booking_payment',
                reference_id=booking.booking_number,
                booking=booking,
                description=f"Wallet payment for booking {booking.booking_number}",
            )
            if not ok:
                return JsonResponse({'status': 'error', 'message': res}, status=400)
            booking.transaction_reference = f"WALLET-{res.id}"
        else:
            booking.transaction_reference = 'WALLET-FREE'
        booking.payment_method = 'WALLET'
    else:
        txn_ref = str(data.get('transaction_id') or data.get('transaction_reference') or '').strip()
        if not txn_ref:
            return JsonResponse({'status': 'error', 'message': 'transaction_id is required to confirm online payment.'}, status=400)
        booking.payment_method = 'ONLINE'
        booking.transaction_reference = txn_ref

    booking.payment_status = 'PAID'
    booking.save(update_fields=['payment_method', 'payment_status', 'transaction_reference'])

    notify_customer(
        user=user,
        title=f"Booking Payment Confirmed: {booking.booking_number}",
        message=f"Payment of ₹{booking.total_amount:.2f} received via {booking.payment_method}.",
        notification_type='booking',
        reference_id=booking.booking_number,
        data={'booking_id': booking.id, 'payment_status': 'PAID'},
    )

    return JsonResponse({
        'status': 'success',
        'message': 'Booking payment confirmed successfully.',
        'booking': _serialize_booking_detail(booking, request=request),
    })


def customer_bookings_list_api(request):
    """List customer service bookings with status tab filtering and pagination."""
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    qs = ServiceBooking.objects.filter(customer=user).select_related('quick_service', 'vendor', 'vendor__vendor_profile', 'review')
    tab = (request.GET.get('tab') or 'all').strip().lower()
    if tab == 'pending':
        qs = qs.filter(status__in=['pending', 'assigned', 'rejected'])
    elif tab == 'active':
        qs = qs.filter(status__in=['accepted', 'heading', 'in_progress'])
    elif tab == 'completed':
        qs = qs.filter(status='completed')
    elif tab == 'cancelled':
        qs = qs.filter(status='cancelled')

    qs = qs.order_by('-scheduled_date', '-created_at')
    page_qs, page_meta = paginate_items(qs, request, default_page_size=20)

    bookings = []
    for b in page_qs:
        vp = getattr(b.vendor, 'vendor_profile', None) if b.vendor_id else None
        bookings.append({
            'booking_id': b.id,
            'booking_number': b.booking_number,
            'service_id': b.quick_service_id,
            'service_title': b.package_name or (b.quick_service.title if b.quick_service else 'Home Service'),
            'service_image': abs_media_url(request, b.quick_service.image, b.quick_service.image_url) if b.quick_service else '',
            'booking_date': b.scheduled_date.strftime('%Y-%m-%d') if b.scheduled_date else '',
            'time_slot': b.time_slot or 'Standard Slot',
            'service_location': b.service_address,
            'status': b.status,
            'status_display': b.get_status_display(),
            'payment_method': b.payment_method or 'COD',
            'payment_status': b.payment_status or 'pending',
            'total_amount': float(b.total_amount),
            'otp_code': b.otp_code,
            'provider_name': ((vp.company_name if vp and vp.company_name else None) or b.vendor.get_full_name() or b.vendor.username) if b.vendor else None,
            'can_cancel': b.status in ('pending', 'assigned', 'accepted'),
            'can_review': b.status == 'completed' and getattr(b, 'review', None) is None and b.vendor_id is not None,
            'created_at': b.created_at.strftime('%Y-%m-%d %H:%M'),
        })

    return JsonResponse({'status': 'success', 'tab': tab, 'pagination': page_meta, 'bookings': bookings})


def customer_booking_detail_api(request, booking_id):
    """Complete tracking timeline, review status, and provider details for a service booking."""
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    booking = ServiceBooking.objects.filter(id=booking_id, customer=user).select_related(
        'quick_service', 'vendor', 'vendor__vendor_profile', 'review'
    ).first()
    if not booking:
        return JsonResponse({'status': 'error', 'message': 'Service booking not found'}, status=404)

    return JsonResponse({
        'status': 'success',
        'booking': _serialize_booking_detail(booking, request=request),
    })


def customer_booking_invoice_api(request, booking_id):
    """Return customer GST tax invoice JSON (or printable HTML via ?format=html) for a service booking."""
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    booking = ServiceBooking.objects.filter(id=booking_id, customer=user).select_related(
        'quick_service', 'customer', 'customer__user_profile', 'vendor', 'vendor__vendor_profile'
    ).first()
    if not booking:
        return JsonResponse({'status': 'error', 'message': 'Service booking not found'}, status=404)

    invoice = build_booking_gst_invoice(booking)
    if (request.GET.get('format') or '').strip().lower() == 'html':
        return HttpResponse(render_gst_invoice_html(invoice), content_type='text/html; charset=utf-8')
    return JsonResponse({'status': 'success', 'invoice': invoice})


def customer_booking_track_api(request, booking_id):
    """Dedicated live service booking tracking endpoint returning timeline, OTP, and assigned provider."""
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    booking = ServiceBooking.objects.filter(id=booking_id, customer=user).select_related(
        'quick_service', 'vendor', 'vendor__vendor_profile', 'review'
    ).first()
    if not booking:
        return JsonResponse({'status': 'error', 'message': 'Service booking not found'}, status=404)

    detail = _serialize_booking_detail(booking, request=request)
    return JsonResponse({
        'status': 'success',
        'map_tracking': detail['map_tracking'],
        'tracking': {
            'booking_id': detail['booking_id'],
            'booking_number': detail['booking_number'],
            'service_title': detail['service_title'],
            'booking_date': detail['booking_date'],
            'time_slot': detail['time_slot'],
            'status': detail['status'],
            'status_display': detail['status_display'],
            'otp_code': detail['otp_code'],
            'service_location': detail['service_location'],
            'provider': detail['provider'],
            'timeline': detail['timeline'],
            'map_tracking': detail['map_tracking'],
            'can_cancel': detail['can_cancel'],
        },
    })


@csrf_exempt
@transaction.atomic
def customer_booking_cancel_api(request, booking_id):
    """Customer cancels service booking before provider is on the way, refunding paid wallet/online amounts to wallet."""
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'POST method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    booking = ServiceBooking.objects.select_for_update().filter(id=booking_id, customer=user).first()
    if not booking:
        return JsonResponse({'status': 'error', 'message': 'Service booking not found'}, status=404)

    if booking.status not in ['pending', 'assigned', 'accepted']:
        return JsonResponse({'status': 'error', 'message': f'Cannot cancel booking once in {booking.status} status.'}, status=400)

    data = _get_payload(request)
    booking.status = 'cancelled'
    booking.rejection_reason = str(data.get('reason', 'Cancelled by customer')).strip() or 'Cancelled by customer'
    update_fields = ['status', 'rejection_reason']

    refunded = False
    if (booking.payment_status or '').upper() == 'PAID' and booking.total_amount > 0:
        credit_customer_wallet(
            user=user,
            amount=booking.total_amount,
            source='booking_refund',
            reference_id=booking.booking_number,
            booking=booking,
            description=f"Refund for cancelled service booking {booking.booking_number}",
            txn_type='refund',
            notify=False,
        )
        booking.payment_status = 'refunded'
        update_fields.append('payment_status')
        refunded = True

    booking.save(update_fields=update_fields)

    notify_customer(
        user=user,
        title=f"Booking Cancelled: {booking.booking_number}",
        message=(
            f"Booking {booking.booking_number} cancelled and ₹{booking.total_amount:.2f} refunded to your wallet."
            if refunded
            else f"Booking {booking.booking_number} has been cancelled."
        ),
        notification_type='booking',
        reference_id=booking.booking_number,
        data={'booking_id': booking.id, 'refunded': refunded},
    )

    return JsonResponse({
        'status': 'success',
        'message': 'Service booking cancelled successfully.' + (' Amount refunded to wallet.' if refunded else ''),
        'refunded_to_wallet': refunded,
        'payment_status': booking.payment_status,
    })


def service_reviews_list_api(request, service_id):
    """Paginated published customer reviews and breakdown for a Home Service."""
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required'}, status=405)

    service = QuickService.objects.filter(id=service_id).first()
    if not service:
        return JsonResponse({'status': 'error', 'message': 'Service not found'}, status=404)

    qs = ServiceReview.objects.filter(quick_service=service, status='published').select_related('customer').order_by('-created_at')
    if not qs.exists() and service.vendor_id:
        qs = ServiceReview.objects.filter(vendor=service.vendor, status='published').select_related('customer').order_by('-created_at')

    agg = qs.aggregate(avg=Avg('rating'), total=Count('id'))
    breakdown = {str(i): 0 for i in range(1, 6)}
    for row in qs.values('rating').annotate(c=Count('id')):
        k = str(row['rating'])
        if k in breakdown:
            breakdown[k] = row['c']

    page_qs, page_meta = paginate_items(qs, request, default_page_size=20)
    reviews = [
        {
            'id': r.id,
            'booking_id': r.booking_id,
            'customer_name': r.customer.get_full_name() or r.customer.username,
            'rating': r.rating,
            'title': r.review_title or '',
            'comment': r.comment or '',
            'image': abs_media_url(request, r.review_image) if r.review_image else '',
            'created_at': r.created_at.strftime('%Y-%m-%d'),
        }
        for r in page_qs
    ]

    return JsonResponse({
        'status': 'success',
        'average_rating': round(float(agg['avg']), 1) if agg['avg'] else 0.0,
        'total_reviews': agg['total'] or 0,
        'breakdown': breakdown,
        'pagination': page_meta,
        'reviews': reviews,
    })
