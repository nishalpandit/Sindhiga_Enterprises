import json
from decimal import Decimal
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.utils import timezone
from django.db import transaction
from django.db.models import Q

from .models import (
    CustomUser, AuthToken, Category, VendorProfile, VendorKYC,
    ServiceBooking, VendorWallet, WalletTransaction
)
from .sindhiga_ecommerce_views import _auth_user, _get_payload
from .seller_services import parse_vendor_modes, partner_modes_list
from .customer_services import (
    MAX_SERVICE_RADIUS_KM,
    PROVIDER_ROLES,
    abs_media_url,
    get_customer_phone,
    is_provider_kyc_verified,
    notify_customer,
    parse_geo_pair,
    resolve_provider_coords,
)
from .live_tracking import (
    apply_booking_status_tracking,
    broadcast_booking_tracking,
    build_booking_map_tracking,
    update_booking_live_location,
)


def _get_provider_profile(request):
    """Authenticates user and ensures they have a Service Provider role & VendorProfile."""
    user = _auth_user(request)
    if not user:
        return None, JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)
    if user.role not in PROVIDER_ROLES and not user.is_superuser:
        return None, JsonResponse({'status': 'error', 'message': 'Access denied. Service Provider account required.'}, status=403)

    profile, _ = VendorProfile.objects.get_or_create(user=user)
    return profile, None


# SERVICE PROVIDER PROFILE & AVAILABILITY APIS

@csrf_exempt
def provider_profile_api(request):
    """View and update service provider profile details and KYC status."""
    profile, err_resp = _get_provider_profile(request)
    if err_resp:
        return err_resp

    if request.method == 'POST':
        data = _get_payload(request)
        if 'business_name' in data or 'company_name' in data:
            profile.company_name = data.get('business_name') or data.get('company_name')
        if 'contact_phone' in data or 'mobile' in data:
            profile.mobile = data.get('contact_phone') or data.get('mobile')
        if 'experience_years' in data or 'experience' in data:
            try:
                profile.experience = int(data.get('experience_years') or data.get('experience'))
            except Exception:
                pass
        if 'bio' in data or 'about' in data:
            profile.about = data.get('bio') or data.get('about')
        if 'city' in data:
            profile.city = data['city']
        if 'latitude' in data or 'longitude' in data or 'lat' in data or 'lng' in data:
            raw_lat = data.get('latitude') if 'latitude' in data else data.get('lat')
            raw_lng = data.get('longitude') if 'longitude' in data else data.get('lng')
            lat_f, lng_f, geo_err = parse_geo_pair(raw_lat, raw_lng)
            if geo_err:
                return JsonResponse({'status': 'error', 'message': geo_err}, status=400)
            profile.latitude = Decimal(str(round(lat_f, 6))) if lat_f is not None else None
            profile.longitude = Decimal(str(round(lng_f, 6))) if lng_f is not None else None

        if any(k in data for k in ('is_service_provider', 'is_ecom_vendor', 'partner_mode', 'vendor_mode', 'account_mode', 'role_option')):
            is_sp, is_ev, mode_err = parse_vendor_modes(data, default_service=profile.is_service_provider, default_ecom=profile.is_ecom_vendor)
            if mode_err:
                return JsonResponse({'status': 'error', 'message': mode_err}, status=400)
            profile.is_service_provider = is_sp
            profile.is_ecom_vendor = is_ev

        uploaded_image = request.FILES.get('image') or request.FILES.get('profile_image')
        if uploaded_image:
            profile.image = uploaded_image

        profile.save()
        if uploaded_image and profile.image:
            VendorProfile.objects.filter(pk=profile.pk).update(profile_image=profile.image.name)
            profile.profile_image.name = profile.image.name

        img_field = profile.image or profile.profile_image
        img_url = abs_media_url(request, img_field) if img_field else None
        return JsonResponse({
            'status': 'success',
            'message': 'Provider profile updated successfully',
            'image': img_url,
            'latitude': float(profile.latitude) if profile.latitude is not None else None,
            'longitude': float(profile.longitude) if profile.longitude is not None else None,
            'service_radius_km': MAX_SERVICE_RADIUS_KM,
            'is_service_provider': profile.is_service_provider,
            'is_ecom_vendor': profile.is_ecom_vendor,
            'partner_modes': partner_modes_list(profile),
        })

    # GET profile
    u = profile.user
    kyc = VendorKYC.objects.filter(vendor=u).first()
    kyc_status = kyc.status if kyc else 'not_submitted'
    img_field = profile.image or profile.profile_image
    img_url = abs_media_url(request, img_field) if img_field else None

    return JsonResponse({
        'status': 'success',
        'provider': {
            'id': profile.id,
            'name': u.get_full_name() or u.username,
            'business_name': profile.company_name or '',
            'email': u.email,
            'phone': profile.mobile or getattr(u, 'phone_number', ''),
            'city': profile.city or 'Ranchi',
            'latitude': float(profile.latitude) if profile.latitude is not None else None,
            'longitude': float(profile.longitude) if profile.longitude is not None else None,
            'service_radius_km': MAX_SERVICE_RADIUS_KM,
            'experience_years': profile.experience,
            'bio': profile.about or '',
            'image': img_url,
            'profile_image': img_url,
            'is_verified': kyc_status == 'approved',
            'is_available': profile.is_online,
            'is_service_provider': profile.is_service_provider,
            'is_ecom_vendor': profile.is_ecom_vendor,
            'partner_modes': partner_modes_list(profile),
            'kyc_status': kyc_status,
            'rating': float(profile.rating) if profile.rating else 4.8,
            'role': u.role,
        }
    })


@csrf_exempt
def provider_toggle_availability_api(request):
    """Toggle online availability for receiving new service bookings."""
    if request.method not in ('POST', 'PUT', 'PATCH'):
        return JsonResponse({'status': 'error', 'message': 'POST method required'}, status=405)
    profile, err_resp = _get_provider_profile(request)
    if err_resp:
        return err_resp

    data = _get_payload(request)
    if 'is_available' in data or 'is_online' in data:
        val = data.get('is_available') if 'is_available' in data else data.get('is_online')
        profile.is_online = val if isinstance(val, bool) else str(val).strip().lower() in ('true', '1', 'yes', 'on')
    else:
        profile.is_online = not profile.is_online

    profile.save(update_fields=['is_online'])
    return JsonResponse({
        'status': 'success',
        'is_available': profile.is_online,
        'is_online': profile.is_online,
        'message': f"Status set to {'ONLINE & AVAILABLE' if profile.is_online else 'OFFLINE'}"
    })


# SERVICE BOOKINGS FEED & ACTIONS APIS

def _provider_bookings_queryset(user, include_nearby_unassigned=False):
    """Return bookings assigned to this provider plus eligible unassigned pending bookings."""
    if not is_provider_kyc_verified(user):
        # Unverified providers cannot receive new unassigned/pending bookings
        return ServiceBooking.objects.filter(vendor=user).exclude(status__in=['pending', 'assigned'])
    q = Q(vendor=user) | Q(vendor__isnull=True, quick_service__vendor=user, status='pending')
    if include_nearby_unassigned:
        vp = getattr(user, 'vendor_profile', None)
        if vp and vp.is_online and vp.is_service_provider:
            p_lat, p_lng = resolve_provider_coords(user, allow_text_fallback=True)
            if p_lat is not None and p_lng is not None:
                from .views import haversine_distance_km
                nearby_ids = []
                for b in ServiceBooking.objects.filter(vendor__isnull=True, status='pending').only(
                    'id', 'customer_latitude', 'customer_longitude'
                ):
                    if b.customer_latitude is not None and b.customer_longitude is not None:
                        dist = haversine_distance_km(p_lat, p_lng, float(b.customer_latitude), float(b.customer_longitude))
                        if dist is not None and dist <= MAX_SERVICE_RADIUS_KM:
                            nearby_ids.append(b.id)
                if nearby_ids:
                    q |= Q(id__in=nearby_ids)
    return ServiceBooking.objects.filter(q)


def provider_bookings_list_api(request):
    """
    List bookings assigned to this provider (and eligible unassigned pending requests).
    Query param: 'tab' = 'pending' | 'active' | 'completed' | 'all'
    """
    profile, err_resp = _get_provider_profile(request)
    if err_resp:
        return err_resp

    user = profile.user
    kyc_ok = is_provider_kyc_verified(user)
    tab = (request.GET.get('tab') or 'all').strip().lower()
    if tab == 'pending' and not kyc_ok:
        return JsonResponse({
            'status': 'success',
            'tab': tab,
            'kyc_verified': False,
            'message': 'Complete KYC verification to receive bookings.',
            'count': 0,
            'bookings': [],
        })

    qs = _provider_bookings_queryset(user, include_nearby_unassigned=True).select_related(
        'customer', 'customer__user_profile', 'quick_service'
    )

    if tab == 'pending':
        qs = qs.filter(status__in=['assigned', 'pending'])
    elif tab == 'active':
        qs = qs.filter(vendor=user, status__in=['accepted', 'heading', 'in_progress'])
    elif tab == 'completed':
        qs = qs.filter(vendor=user, status='completed')

    bookings = []
    for b in qs.order_by('-scheduled_date', '-created_at'):
        service_name = b.package_name or (b.quick_service.title if b.quick_service else 'Home Service')
        slot_label = b.time_slot or 'Standard Slot'
        bookings.append({
            'booking_id': b.id,
            'booking_number': b.booking_number,
            'service_name': service_name,
            'customer_name': b.customer.get_full_name() or b.customer.username,
            'customer_phone': get_customer_phone(b.customer),
            'service_location': b.service_address or '',
            'booking_date': b.scheduled_date.strftime('%Y-%m-%d') if b.scheduled_date else '',
            'time_slot': slot_label,
            'status': b.status,
            'status_display': b.get_status_display(),
            'total_amount': float(b.total_amount),
            'payment_mode': b.payment_method or 'Cash After Service',
            'payment_status': b.payment_status or 'Pending',
            'map_tracking': build_booking_map_tracking(b, request=request),
            'created_at': b.created_at.strftime('%Y-%m-%d %H:%M')
        })

    return JsonResponse({
        'status': 'success',
        'tab': tab,
        'kyc_verified': kyc_ok,
        'count': len(bookings),
        'bookings': bookings
    })


@csrf_exempt
@transaction.atomic
def provider_respond_booking_api(request, booking_id):
    """Service provider accepts or rejects an assigned or pending service booking."""
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'POST method required'}, status=405)
    profile, err_resp = _get_provider_profile(request)
    if err_resp:
        return err_resp

    data = _get_payload(request)
    action = data.get('action', '').lower()

    if action == 'accept' and not is_provider_kyc_verified(profile.user):
        return JsonResponse(
            {'status': 'error', 'message': 'KYC verification is required before accepting bookings.'},
            status=403,
        )

    booking = _provider_bookings_queryset(profile.user, include_nearby_unassigned=True).select_for_update().filter(id=booking_id).first()
    if not booking:
        return JsonResponse({'status': 'error', 'message': 'Assigned booking not found'}, status=404)

    if action == 'accept':
        if booking.vendor_id and booking.vendor_id != profile.user.id:
            return JsonResponse({'status': 'error', 'message': 'Booking has already been accepted by another provider.'}, status=409)
        booking.vendor = profile.user
        booking.status = 'accepted'
        booking.save(update_fields=['vendor', 'status'])
        notify_customer(
            booking.customer,
            f"Booking Accepted: {booking.booking_number}",
            f"Your service provider has accepted booking {booking.booking_number}.",
            notification_type='booking',
            reference_id=booking.booking_number,
            data={'booking_id': booking.id, 'status': 'accepted'},
        )
        return JsonResponse({'status': 'success', 'message': 'Booking accepted. Customer has been notified.'})

    elif action == 'reject':
        reason = data.get('reason', 'Provider unavailable')
        booking.status = 'rejected'
        booking.rejection_reason = reason
        booking.vendor = None  # Release back to admin for reassignment
        booking.save(update_fields=['status', 'rejection_reason', 'vendor'])
        return JsonResponse({'status': 'success', 'message': 'Booking declined and released for reassignment.'})

    return JsonResponse({'status': 'error', 'message': "Invalid action. Use 'accept' or 'reject'."}, status=400)


@csrf_exempt
def provider_update_job_status_api(request, booking_id):
    """
    Update real-time job execution status:
    - 'heading': On the way to customer location (auto-triggers live map tracking)
    - 'in_progress': Started performing the service (stops live en-route map tracking)
    """
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'POST method required'}, status=405)
    profile, err_resp = _get_provider_profile(request)
    if err_resp:
        return err_resp

    try:
        booking = ServiceBooking.objects.get(id=booking_id, vendor=profile.user)
    except ServiceBooking.DoesNotExist:
        return JsonResponse({'status': 'error', 'message': 'Booking not found'}, status=404)

    data = _get_payload(request)
    new_status = data.get('status', '').lower()

    if new_status not in ['heading', 'in_progress']:
        return JsonResponse({'status': 'error', 'message': "Status must be 'heading' or 'in_progress'. Use verify-complete to finish."}, status=400)

    geo_err = apply_booking_status_tracking(booking, new_status, data=data)
    if geo_err:
        return JsonResponse({'status': 'error', 'message': geo_err}, status=400)

    map_tracking = build_booking_map_tracking(booking, request=request)
    notify_customer(
        booking.customer,
        f"Service Update: {booking.booking_number}",
        "Your service provider is on the way." if new_status == 'heading' else "Your service has started.",
        notification_type='booking',
        reference_id=booking.booking_number,
        data={
            'booking_id': booking.id,
            'status': new_status,
            'tracking_active': map_tracking['tracking_active'],
            'auto_triggered': map_tracking['auto_triggered'],
        },
    )

    status_messages = {
        'heading': 'Status updated: You are on the way to the customer location. Live map tracking started.',
        'in_progress': 'Status updated: Service work started.'
    }

    return JsonResponse({
        'status': 'success',
        'message': status_messages.get(new_status, 'Status updated'),
        'booking_status': booking.status,
        'map_tracking': map_tracking,
    })


@csrf_exempt
def provider_update_booking_location_api(request, booking_id):
    """Update live GPS coordinates for a booking while provider is 'heading' (On The Way)."""
    if request.method not in ('POST', 'PUT', 'PATCH'):
        return JsonResponse({'status': 'error', 'message': 'POST method required'}, status=405)
    profile, err_resp = _get_provider_profile(request)
    if err_resp:
        return err_resp

    booking = ServiceBooking.objects.filter(id=booking_id, vendor=profile.user).select_related(
        'customer', 'vendor', 'vendor__vendor_profile'
    ).first()
    if not booking:
        return JsonResponse({'status': 'error', 'message': 'Booking not found'}, status=404)

    data = _get_payload(request)
    raw_lat = data.get('latitude') if 'latitude' in data else data.get('lat')
    raw_lng = data.get('longitude') if 'longitude' in data else data.get('lng')
    tracking, err_msg = update_booking_live_location(booking, raw_lat, raw_lng, data.get('heading'))
    if err_msg:
        code = 409 if booking.status != 'heading' else 400
        return JsonResponse({'status': 'error', 'message': err_msg, 'booking_status': booking.status}, status=code)

    return JsonResponse({
        'status': 'success',
        'message': 'Live location updated',
        'booking_id': booking.id,
        'booking_status': booking.status,
        'map_tracking': tracking,
    })


@csrf_exempt
@transaction.atomic
def provider_complete_service_api(request, booking_id):
    """
    Verify customer OTP and complete the service booking.
    Credits provider earnings to VendorWallet.
    """
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'POST method required'}, status=405)
    profile, err_resp = _get_provider_profile(request)
    if err_resp:
        return err_resp

    try:
        booking = ServiceBooking.objects.get(id=booking_id, vendor=profile.user)
    except ServiceBooking.DoesNotExist:
        return JsonResponse({'status': 'error', 'message': 'Booking not found'}, status=404)

    data = _get_payload(request)
    otp = str(data.get('otp', '')).strip()

    if booking.otp_code and otp != booking.otp_code:
        return JsonResponse({'status': 'error', 'message': 'Invalid OTP entered. Please ask the customer for the verification OTP.'}, status=400)

    booking.status = 'completed'
    booking.payment_status = 'PAID'
    booking.completed_at = timezone.now()
    booking.save(update_fields=['status', 'payment_status', 'completed_at'])
    broadcast_booking_tracking(booking)
    notify_customer(
        booking.customer,
        f"Service Completed: {booking.booking_number}",
        f"Your service {booking.booking_number} is completed. Please leave a rating & review!",
        notification_type='booking',
        reference_id=booking.booking_number,
        data={'booking_id': booking.id, 'status': 'completed'},
    )

    # Calculate provider payout (80% of booking amount, 20% platform commission)
    total_val = booking.total_amount or Decimal('500.00')
    provider_payout = total_val * Decimal('0.80')

    wallet, _ = VendorWallet.objects.get_or_create(vendor=profile.user)
    current_bal = Decimal(str(wallet.available_balance or '0.00'))
    current_earned = Decimal(str(wallet.total_earned or '0.00'))
    wallet.available_balance = current_bal + provider_payout
    wallet.total_earned = current_earned + provider_payout
    wallet.save(update_fields=['available_balance', 'total_earned'])

    WalletTransaction.objects.create(
        wallet=wallet,
        transaction_type='credit',
        amount=provider_payout,
        description=f"Earnings for Service Booking {booking.booking_number}",
        related_quick_service=booking.quick_service
    )

    return JsonResponse({
        'status': 'success',
        'message': f'Service marked as Completed! ₹{provider_payout:.2f} credited to your wallet.',
        'payout_credited': float(provider_payout),
        'wallet_balance': float(wallet.available_balance)
    })


# PROVIDER EARNINGS & WALLET SUMMARY

def provider_earnings_api(request):
    """View provider wallet balance, recent credit transactions, and job metrics."""
    profile, err_resp = _get_provider_profile(request)
    if err_resp:
        return err_resp

    wallet, _ = VendorWallet.objects.get_or_create(vendor=profile.user)
    txns = WalletTransaction.objects.filter(wallet=wallet).order_by('-created_at')[:20]

    txn_list = []
    for t in txns:
        txn_list.append({
            'id': t.id,
            'amount': float(t.amount),
            'type': t.transaction_type,
            'description': t.description,
            'created_at': t.created_at.strftime('%Y-%m-%d %H:%M')
        })

    completed_count = ServiceBooking.objects.filter(vendor=profile.user, status='completed').count()

    return JsonResponse({
        'status': 'success',
        'summary': {
            'wallet_balance': float(wallet.available_balance),
            'total_earned': float(wallet.total_earned),
            'completed_bookings': completed_count,
            'rating': float(profile.rating) if profile.rating else 4.8
        },
        'transactions': txn_list
    })


def provider_categories_api(request):
    """List active home service categories for provider service category selection."""
    cats_qs = Category.objects.filter(
        status='active',
        service_type__in=['quick_service', 'both'],
    ).order_by('name')
    categories = [
        {
            'id': c.id,
            'name': c.name,
            'image': abs_media_url(request, c.image) or None,
        }
        for c in cats_qs
    ]
    return JsonResponse({'status': 'success', 'categories': categories})


@csrf_exempt
def provider_documents_api(request):
    """View or submit provider KYC / verification documents."""
    profile, err_resp = _get_provider_profile(request)
    if err_resp:
        return err_resp

    user = profile.user
    kyc = VendorKYC.objects.filter(vendor=user).first()

    if request.method == 'POST':
        data = _get_payload(request)
        id_type = (data.get('id_type') or 'aadhaar').strip().lower()
        id_number = (data.get('id_number') or '').strip()
        if not id_number:
            return JsonResponse({'status': 'error', 'message': 'id_number is required'}, status=400)

        if not kyc:
            kyc = VendorKYC(vendor=user, id_type=id_type, id_number=id_number)
        else:
            kyc.id_type = id_type
            kyc.id_number = id_number
            kyc.status = 'pending'

        if request.FILES.get('id_document_front'):
            kyc.id_document_front = request.FILES['id_document_front']
        if request.FILES.get('id_document_back'):
            kyc.id_document_back = request.FILES['id_document_back']
        if request.FILES.get('business_license'):
            kyc.business_license = request.FILES['business_license']
        if request.FILES.get('gst_certificate'):
            kyc.gst_certificate = request.FILES['gst_certificate']
        kyc.save()

        return JsonResponse({
            'status': 'success',
            'message': 'Documents submitted for verification',
            'kyc_status': kyc.status
        })

    if not kyc:
        return JsonResponse({'status': 'success', 'kyc_status': 'not_submitted', 'document': None})

    return JsonResponse({
        'status': 'success',
        'kyc_status': kyc.status,
        'document': {
            'id_type': kyc.id_type,
            'id_number': kyc.id_number,
            'id_document_front': kyc.id_document_front.url if kyc.id_document_front else None,
            'id_document_back': kyc.id_document_back.url if kyc.id_document_back else None,
            'status': kyc.status,
        }
    })


def provider_booking_detail_api(request, booking_id):
    """View customer details, service address, and booking info for an assigned or pending booking."""
    profile, err_resp = _get_provider_profile(request)
    if err_resp:
        return err_resp

    b = _provider_bookings_queryset(profile.user).filter(id=booking_id).select_related(
        'customer', 'customer__user_profile', 'quick_service'
    ).first()
    if not b:
        return JsonResponse({'status': 'error', 'message': 'Booking not found'}, status=404)

    return JsonResponse({
        'status': 'success',
        'booking': {
            'booking_id': b.id,
            'booking_number': b.booking_number,
            'service_name': b.package_name or (b.quick_service.title if b.quick_service else 'Home Service'),
            'customer_name': b.customer.get_full_name() or b.customer.username,
            'customer_phone': get_customer_phone(b.customer),
            'service_location': b.service_address or '',
            'booking_date': b.scheduled_date.strftime('%Y-%m-%d') if b.scheduled_date else '',
            'time_slot': b.time_slot or '',
            'status': b.status,
            'status_display': b.get_status_display(),
            'total_amount': float(b.total_amount),
            'payment_mode': b.payment_method or 'COD',
            'payment_status': b.payment_status or 'pending',
            'customer_notes': b.customer_notes or '',
            'map_tracking': build_booking_map_tracking(b, request=request),
        }
    })
