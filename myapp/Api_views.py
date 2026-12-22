import json
import re
import random
import io
import base64
import qrcode
from datetime import timedelta
from decimal import Decimal
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth import authenticate, login
from django.contrib.auth import get_user_model
from django.utils import timezone
from django.db import transaction
from django.db.models import Q
from .models import (
    UserProfile, VendorProfile, Category, SubCategory, Location, State,
    OTPVerification, AuthToken, QuickService, VendorKYC,
    CustomerAddress, ServiceBooking, GlobalSettings, Message,
    VendorWallet, WalletTransaction, ProductOrder,
    PlatformRevenueLedger, ServiceReview, DisputeTicket, DisputeMessage,
)
from .review_services import (
    ReviewError, UNLOCKED_BOOKING_STATUSES, booking_contact_unlocked,
    mask_customer_name, submit_booking_review, vendor_review_summary,
)
from .schedule_services import (
    ScheduleValidationError,
    get_slot_availability,
    normalize_schedule,
    schedule_for_profile,
)
from .seller_services import parse_vendor_modes, partner_modes_list
from .customer_services import (
    CUSTOMER_ROLES,
    PROVIDER_ROLES,
    parse_decimal_coord,
    promote_default_address,
    serialize_address,
)
User = get_user_model()


def _roles_match(actual_role, requested_role):
    """Compare roles uniformly, treating SERVICE_PROVIDER/VENDOR and CUSTOMER/USER as equivalent aliases."""
    req = str(requested_role or '').strip().upper().replace(' ', '_')
    if not req:
        return True
    if actual_role == req:
        return True
    if req in PROVIDER_ROLES and actual_role in PROVIDER_ROLES:
        return True
    if req in CUSTOMER_ROLES and actual_role in CUSTOMER_ROLES:
        return True
    return False


# REQUEST PARSING, PHONE NORMALIZATION & IDENTIFIER HELPERS

def _parse_api_request(request):
    """
    Parses incoming request payload whether provided as:
    - application/json (raw JSON body)
    - multipart/form-data (form uploads, including PUT/PATCH)
    - application/x-www-form-urlencoded (POST/PUT/PATCH form)
    - query parameters (GET fallback)
    """
    from .customer_services import parse_request_payload
    return parse_request_payload(request, include_get_fallback=True)


def _normalize_phone(phone):
    """
    Normalizes a phone number by stripping spaces, special chars,
    and removing leading Indian country code (+91 / 91) or leading 0.
    """
    if not phone:
        return ""
    digits = re.sub(r'\D', '', str(phone))
    if len(digits) == 12 and digits.startswith('91'):
        return digits[2:]
    if len(digits) == 11 and digits.startswith('0'):
        return digits[1:]
    return digits


def _resolve_user_identifier(identifier):
    """
    Resolves a user record using either:
    1. Exact Username
    2. Email address (if contains @)
    3. Mobile phone number (from UserProfile or VendorProfile, with normalization)
    4. Auto-generated phone-based username
    """
    if not identifier:
        return None
    ident = str(identifier).strip()

    # 1. By username
    user = User.objects.filter(username__iexact=ident).first()
    if user:
        return user

    # 2. By email (only if string contains '@' and is non-empty)
    if '@' in ident:
        user = User.objects.filter(email__iexact=ident).first()
        if user:
            return user

    # 3. By mobile number (from UserProfile or VendorProfile)
    norm_phone = _normalize_phone(ident)

    # 3a. Search UserProfile
    query_u = Q(phone_number__iexact=ident)
    if norm_phone:
        query_u |= Q(phone_number__iexact=norm_phone) | Q(phone_number__endswith=norm_phone)
    u_prof = UserProfile.objects.filter(query_u).select_related('user').first()
    if u_prof and u_prof.user:
        return u_prof.user

    # 3b. Search VendorProfile
    query_v = Q(mobile__iexact=ident)
    if norm_phone:
        query_v |= Q(mobile__iexact=norm_phone) | Q(mobile__endswith=norm_phone)
    v_prof = VendorProfile.objects.filter(query_v).select_related('user').first()
    if v_prof and v_prof.user:
        return v_prof.user

    # 4. Fallback by normalized phone username
    if norm_phone and len(norm_phone) >= 10:
        user = User.objects.filter(
            Q(username__iexact=norm_phone) |
            Q(username__iexact=f"usr_{norm_phone}") |
            Q(username__iexact=f"ven_{norm_phone}") |
            Q(username__endswith=norm_phone)
        ).first()
        if user:
            return user

    return None


def _check_vendor_kyc_status(user):
    """
    Checks if a service provider user has completed KYC and is approved.
    Returns (True, None) if verified or not a service provider.
    Returns (False, message) if pending or rejected.
    """
    if user.role not in PROVIDER_ROLES:
        return True, None
    try:
        kyc = VendorKYC.objects.get(vendor=user)
        if kyc.status != 'approved':
            return False, f"Your profile is under verification by admins. Current status: {kyc.get_status_display()}. You can login once verified."
        return True, None
    except VendorKYC.DoesNotExist:
        return False, "KYC verification pending. Please complete your registration."


def _get_provider_kyc_status(user):
    """Return (kyc_status, is_verified) for a service provider without blocking authentication."""
    if user.role not in PROVIDER_ROLES:
        return None, True
    try:
        kyc = VendorKYC.objects.filter(vendor=user).first()
        kyc_status = kyc.status if kyc else 'not_submitted'
        return kyc_status, (kyc_status == 'approved')
    except Exception:
        return 'not_submitted', False

def _get_or_create_auth_token(user):
    """
    Retrieves or generates an active Bearer authentication token for the given user.
    """
    token = AuthToken.objects.filter(user=user).order_by('-created_at').first()
    if not token:
        token = AuthToken.objects.create(user=user)
    return token.key


def _get_user_from_bearer_token(request):
    """
    Extracts and validates the Bearer token from the HTTP_AUTHORIZATION header.
    Supported Header format:
        Authorization: Bearer <token>
        Authorization: Token <token>
    Fallback:
        Query or Body parameter 'token' / 'bearer_token'
        Session-authenticated user (from web portal)
    Returns: (user_or_None, error_message_or_None)
    """
    auth_header = request.META.get('HTTP_AUTHORIZATION', '')
    token_key = ''
    if auth_header:
        parts = auth_header.strip().split()
        if len(parts) == 2 and parts[0].lower() in ['bearer', 'token']:
            token_key = parts[1]
        elif len(parts) == 1:
            token_key = parts[0]
        else:
            return None, "Invalid Authorization header format. Expected 'Bearer <token>'."
    else:
        # Fallback to query param or body
        token_key = request.GET.get('token') or request.POST.get('token')
        if not token_key:
            try:
                if hasattr(request, '_body') or not request.POST:
                    body_data = json.loads(request.body.decode('utf-8'))
                    token_key = body_data.get('token') or body_data.get('bearer_token')
            except Exception:
                pass

    if token_key:
        token_obj = AuthToken.objects.filter(key=token_key).select_related('user').first()
        if not token_obj:
            return None, "Invalid or expired Bearer token."
        if not token_obj.user.is_active:
            return None, "User account is suspended or inactive."
        return token_obj.user, None

    # Fallback: Allow session-authenticated requests (e.g. from web dashboard)
    if hasattr(request, 'user') and request.user and request.user.is_authenticated:
        return request.user, None

    return None, "Authorization header with Bearer token is required."



def _generate_otp(mobile, purpose='general'):
    """
    Generates a 6-digit random OTP and stores it in OTPVerification.
    Returns the created OTPVerification instance.
    """
    norm_phone = _normalize_phone(mobile) or str(mobile).strip()
    otp_code = f"{random.randint(100000, 999999):06d}"
    expires_at = timezone.now() + timedelta(minutes=10)
    record = OTPVerification.objects.create(
        mobile=norm_phone,
        otp=otp_code,
        purpose=purpose,
        expires_at=expires_at
    )
    # Print OTP in terminal
    print("\n" + "=" * 45, flush=True)
    print(f" >>> OTP GENERATED FOR: {norm_phone} <<<", flush=True)
    print(f" >>> YOUR OTP IS: {otp_code} <<<", flush=True)
    print(f" Purpose: {purpose} | Expires in: 10 mins", flush=True)
    print("=" * 45 + "\n", flush=True)

    return record


def _verify_otp_code(mobile, otp, purpose=None, allow_already_verified=True):
    """
    Validates the provided OTP.
    Accepts master demo OTP '123456' for immediate testing / development.
    Supports both fresh unverified OTPs and recently verified active OTPs
    (for multi-step flows like Verify OTP -> Sign Up).
    Returns (success_boolean, message).
    """
    norm_phone = _normalize_phone(mobile) or str(mobile).strip()
    otp_str = str(otp).strip()

    if not otp_str:
        return False, "OTP is required."

    # Master development / demo bypass
    if otp_str == '123456':
        print(f"\n[OTP VERIFIED] Mobile: {norm_phone} | Code: 123456 (Master Bypass)\n", flush=True)
        return True, "Verified (Master/Demo OTP)"

    now = timezone.now()

    # 1. Look for unverified active OTP
    query_unverified = OTPVerification.objects.filter(
        Q(mobile=norm_phone) | Q(mobile=str(mobile).strip()),
        otp=otp_str,
        is_verified=False,
        expires_at__gte=now
    )
    if purpose:
        query_unverified = query_unverified.filter(Q(purpose=purpose) | Q(purpose='general'))

    record = query_unverified.order_by('-created_at').first()
    if record:
        record.is_verified = True
        record.save()
        print(f"\n[OTP VERIFIED] Mobile: {norm_phone} | Code: {otp_str} (Verified Successfully)\n", flush=True)
        return True, "OTP verified successfully."

    # 2. Check if this OTP was already verified within its active validity window
    # (e.g., client called /api/auth/verify-otp/ first, and is now calling /api/user/otp-signup/)
    if allow_already_verified:
        query_verified = OTPVerification.objects.filter(
            Q(mobile=norm_phone) | Q(mobile=str(mobile).strip()),
            otp=otp_str,
            is_verified=True,
            expires_at__gte=now
        )
        if purpose:
            query_verified = query_verified.filter(Q(purpose=purpose) | Q(purpose='general'))

        v_record = query_verified.order_by('-created_at').first()
        if v_record:
            print(f"\n[OTP RE-VERIFIED] Mobile: {norm_phone} | Code: {otp_str} (Previously Verified & Still Active)\n", flush=True)
            return True, "OTP verified successfully."

    # 3. Purpose fallback: Check if OTP matches with ANY purpose before failing
    fallback_query = OTPVerification.objects.filter(
        Q(mobile=norm_phone) | Q(mobile=str(mobile).strip()),
        otp=otp_str,
        expires_at__gte=now
    )
    fallback_record = fallback_query.order_by('-created_at').first()
    if fallback_record:
        fallback_record.is_verified = True
        fallback_record.save()
        print(f"\n[OTP VERIFIED] Mobile: {norm_phone} | Code: {otp_str} (Matched with purpose '{fallback_record.purpose}')\n", flush=True)
        return True, "OTP verified successfully."

    # 4. Specific check for expired OTP
    expired_record = OTPVerification.objects.filter(
        Q(mobile=norm_phone) | Q(mobile=str(mobile).strip()),
        otp=otp_str
    ).order_by('-created_at').first()
    if expired_record and expired_record.expires_at < now:
        print(f"\n[OTP FAILED] Mobile: {norm_phone} | Code: {otp_str} (Expired at {expired_record.expires_at})\n", flush=True)
        return False, "OTP has expired. Please request a new OTP."

    print(f"\n[OTP FAILED] Mobile: {norm_phone} | Code: {otp_str} (Invalid OTP)\n", flush=True)
    return False, "Invalid or expired OTP."



# 1. USER (CUSTOMER) AUTHENTICATION APIS

@csrf_exempt
@require_POST
def user_signup_api(request):
    """
    API for User / Customer Registration (Signup)
    URL: /api/user/signup/
    Method: POST
    """
    try:
        data = _parse_api_request(request)
        name = (data.get('name') or data.get('first_name') or '').strip()
        email = (data.get('email') or '').strip()
        mobile = (data.get('mobile') or data.get('contact') or data.get('phone_number') or '').strip()
        password = data.get('password', '')
        confirm_password = data.get('confirm_password')

        if not name:
            return JsonResponse({'status': 'error', 'message': "Field 'name' is required."}, status=400)
        if not mobile:
            return JsonResponse({'status': 'error', 'message': "Field 'mobile' is required."}, status=400)

        norm_phone = _normalize_phone(mobile)
        if len(norm_phone) != 10:
            return JsonResponse({'status': 'error', 'message': "Please enter a valid 10-digit mobile number."}, status=400)

        existing_user = _resolve_user_identifier(mobile)
        if existing_user:
            return JsonResponse({
                'status': 'error',
                'message': f"Mobile number '{mobile}' is already registered with an existing account. Please log in."
            }, status=400)

        if not password:
            return JsonResponse({'status': 'error', 'message': "Field 'password' is required."}, status=400)
        if confirm_password and password != confirm_password:
            return JsonResponse({'status': 'error', 'message': "Passwords do not match."}, status=400)

        if email:
            if User.objects.filter(email__iexact=email).exists():
                return JsonResponse({'status': 'error', 'message': f"Email '{email}' is already registered."}, status=400)
        else:
            email = ''

        username = (data.get('username') or '').strip()
        if not username:
            base_username = f"usr_{norm_phone}"
            username = base_username
            counter = 1
            while User.objects.filter(username__iexact=username).exists():
                username = f"{base_username}_{counter}"
                counter += 1
        elif User.objects.filter(username__iexact=username).exists():
            return JsonResponse({'status': 'error', 'message': f"Username '{username}' is already taken."}, status=400)

        user = User.objects.create(
            username=username,
            email=email,
            first_name=name,
            role='USER'
        )
        user.set_password(password)
        user.save()

        user_profile, _ = UserProfile.objects.get_or_create(user=user)
        user_profile.phone_number = mobile
        user_profile.save()

        code = f"USR{user.id:03d}"
        token_key = _get_or_create_auth_token(user)
        response_data = {
            'status': 'success',
            'message': f"User '{name}' registered successfully",
            'token': token_key,
            'token_type': 'Bearer',
            'role': user.role,
            'user': {
                'id': code,
                'user_id': user.id,
                'user_code': code,
                'name': name,
                'username': user.username,
                'email': user.email,
                'mobile': mobile or 'â€”',
                'role': user.role
            }
        }
        return JsonResponse(response_data, status=201)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@csrf_exempt
@require_POST
def user_login_api(request):
    """
    API for User / Customer Login
    URL: /api/user/login/
    Method: POST
    """
    try:
        data = _parse_api_request(request)
        identifier = (data.get('username') or data.get('email') or data.get('mobile') or data.get('contact') or '').strip()
        password = data.get('password', '')

        if not identifier or not password:
            return JsonResponse({'status': 'error', 'message': "Email/mobile and password are required."}, status=400)

        user = _resolve_user_identifier(identifier)
        if not user or not user.check_password(password):
            return JsonResponse({'status': 'error', 'message': "Invalid credentials."}, status=401)

        if not user.is_active:
            return JsonResponse({'status': 'error', 'message': "User account is suspended or inactive."}, status=403)

        if user.role not in ['USER', 'CUSTOMER'] and not user.is_superuser:
            return JsonResponse({'status': 'error', 'message': f"Access denied. Account is registered as {user.role}, not a customer user."}, status=403)

        user.backend = 'django.contrib.auth.backends.ModelBackend'
        login(request, user)

        mobile = 'â€”'
        try:
            if hasattr(user, 'user_profile') and user.user_profile.phone_number:
                mobile = user.user_profile.phone_number
        except Exception:
            pass

        full_name = user.get_full_name() or user.first_name or user.username
        code = f"USR{user.id:03d}"
        token_key = _get_or_create_auth_token(user)
        response_data = {
            'status': 'success',
            'message': f"User '{full_name}' logged in successfully",
            'token': token_key,
            'token_type': 'Bearer',
            'role': user.role,
            'user': {
                'id': code,
                'user_id': user.id,
                'user_code': code,
                'name': full_name,
                'username': user.username,
                'email': user.email or 'â€”',
                'mobile': mobile,
                'role': user.role
            }
        }
        return JsonResponse(response_data, status=200)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


# 2. VENDOR AUTHENTICATION APIS

@csrf_exempt
@require_POST
def vendor_signup_api(request):
    """
    API for Vendor Registration (Signup)
    URL: /api/vendor/signup/
    Method: POST
    """
    try:
        data = _parse_api_request(request)
        name = (data.get('name') or data.get('contact_name') or '').strip()
        company_name = (data.get('company_name') or '').strip()
        email = (data.get('email') or '').strip()
        mobile = (data.get('mobile') or data.get('contact') or data.get('phone_number') or '').strip()
        password = data.get('password', '')
        confirm_password = data.get('confirm_password')

        city = (data.get('city') or '').strip()
        state = (data.get('state') or '').strip()
        location = f"{city}, {state}" if (city and state) else (data.get('location') or city or state or 'Ranchi, Jharkhand').strip()
        address = (data.get('address') or '').strip()
        vendor_type = (data.get('vendor_type') or ('company' if company_name else 'vendor')).strip()
        
        gender = (data.get('gender') or '').strip()
        id_proof = (data.get('id_proof') or '').strip()
        about = (data.get('about') or '').strip()
        profile_image = request.FILES.get('image') or request.FILES.get('profile_image')
        
        dob_raw = (data.get('dob') or '').strip()
        if not dob_raw:
            return JsonResponse({'status': 'error', 'message': "Field 'dob' is required."}, status=400)
            
        try:
            from datetime import datetime
            if '-' in dob_raw and len(dob_raw.split('-')[0]) == 4:
                dob = datetime.strptime(dob_raw, "%Y-%m-%d").date()
            else:
                dob = datetime.strptime(dob_raw, "%d-%m-%Y").date()
        except ValueError:
            return JsonResponse({'status': 'error', 'message': "Invalid 'dob' format. Expected YYYY-MM-DD or dd-mm-yyyy."}, status=400)
        
        experience = data.get('experience', 0)
        try:
            experience = int(experience)
        except (ValueError, TypeError):
            experience = 0

        if not name:
            return JsonResponse({'status': 'error', 'message': "Field 'name' is required."}, status=400)
        if not mobile:
            return JsonResponse({'status': 'error', 'message': "Field 'mobile' is required."}, status=400)

        norm_phone = _normalize_phone(mobile)
        if len(norm_phone) != 10:
            return JsonResponse({'status': 'error', 'message': "Please enter a valid 10-digit mobile number."}, status=400)

        id_type_val = (data.get('id_type') or request.POST.get('id_type') or '').strip().lower()
        if id_type_val == 'aadhaar' and id_proof:
            clean_aadhaar = re.sub(r'\D', '', id_proof)
            if len(clean_aadhaar) != 12:
                return JsonResponse({'status': 'error', 'message': "Aadhaar number must be exactly 12 digits."}, status=400)

        existing_user = _resolve_user_identifier(mobile)
        if existing_user:
            return JsonResponse({
                'status': 'error',
                'message': f"Mobile number '{mobile}' is already registered with an existing account. Please log in."
            }, status=400)

        if not password:
            return JsonResponse({'status': 'error', 'message': "Field 'password' is required."}, status=400)
        if confirm_password and password != confirm_password:
            return JsonResponse({'status': 'error', 'message': "Passwords do not match."}, status=400)

        if email:
            if User.objects.filter(email__iexact=email).exists():
                return JsonResponse({'status': 'error', 'message': f"Email '{email}' is already registered."}, status=400)
        else:
            email = ''

        username = (data.get('username') or '').strip()
        if not username:
            base_username = f"ven_{norm_phone}"
            username = base_username
            counter = 1
            while User.objects.filter(username__iexact=username).exists():
                username = f"{base_username}_{counter}"
                counter += 1
        elif User.objects.filter(username__iexact=username).exists():
            return JsonResponse({'status': 'error', 'message': f"Username '{username}' is already taken."}, status=400)

        user = User.objects.create(
            username=username,
            email=email,
            first_name=name,
            role='SERVICE_PROVIDER'
        )
        user.set_password(password)
        user.save()

        is_sp, is_ev, mode_err = parse_vendor_modes(data, default_service=True, default_ecom=False)
        if mode_err:
            return JsonResponse({'status': 'error', 'message': mode_err}, status=400)

        vendor_profile = VendorProfile.objects.create(
            user=user,
            company_name=company_name,
            location=location,
            address=address,
            vendor_type=vendor_type,
            experience=experience,
            mobile=mobile,
            dob=dob,
            gender=gender,
            id_proof=id_proof,
            about=about,
            image=profile_image,
            is_service_provider=is_sp,
            is_ecom_vendor=is_ev,
        )
        if profile_image and vendor_profile.image:
            VendorProfile.objects.filter(pk=vendor_profile.pk).update(profile_image=vendor_profile.image.name)
            vendor_profile.profile_image.name = vendor_profile.image.name

        user_profile, _ = UserProfile.objects.get_or_create(user=user)
        if mobile:
            user_profile.phone_number = mobile
            user_profile.save()

        # Handle KYC Documents
        id_type = request.POST.get('id_type') or data.get('id_type')
        id_document_front = request.FILES.get('id_document_front')
        id_document_back = request.FILES.get('id_document_back')
        business_license = request.FILES.get('business_license')
        if id_type and id_document_front:
            VendorKYC.objects.create(
                vendor=user,
                id_type=id_type,
                id_number=id_proof or '',
                id_document_front=id_document_front,
                id_document_back=id_document_back,
                business_license=business_license,
                status='pending'
            )

        code = f"VEN{vendor_profile.id:03d}"
        display_name = company_name or name
        token_key = _get_or_create_auth_token(user)
        img_url = _build_absolute_image_url(request, vendor_profile.image or vendor_profile.profile_image)
        response_data = {
            'status': 'success',
            'message': f"Service provider '{display_name}' registered successfully. Your profile is under verification by admins.",
            'token': token_key,
            'token_type': 'Bearer',
            'role': user.role,
            'vendor': {
                'id': code,
                'vendor_id': vendor_profile.id,
                'vendor_code': code,
                'user_id': user.id,
                'name': name,
                'company_name': company_name,
                'contact': mobile or '—',
                'mobile': mobile or '—',
                'email': user.email,
                'location': location,
                'address': address or '—',
                'vendor_type': vendor_type,
                'experience': experience,
                'dob': str(vendor_profile.dob) if vendor_profile.dob else '',
                'gender': vendor_profile.gender or '',
                'id_proof': vendor_profile.id_proof or '',
                'about': vendor_profile.about or '',
                'image': img_url,
                'profile_image': img_url,
                'is_service_provider': vendor_profile.is_service_provider,
                'is_ecom_vendor': vendor_profile.is_ecom_vendor,
                'partner_modes': partner_modes_list(vendor_profile),
                'role': user.role
            }
        }
        return JsonResponse(response_data, status=201)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)



@csrf_exempt
@require_POST
def vendor_login_api(request):
    """
    API for Vendor Login
    URL: /api/vendor/login/
    Method: POST
    """
    try:
        data = _parse_api_request(request)
        identifier = (data.get('username') or data.get('email') or data.get('mobile') or data.get('contact') or '').strip()
        password = data.get('password', '')

        if not identifier or not password:
            return JsonResponse({'status': 'error', 'message': "Email/mobile and password are required."}, status=400)

        user = _resolve_user_identifier(identifier)
        if not user or not user.check_password(password):
            return JsonResponse({'status': 'error', 'message': "Invalid credentials."}, status=401)

        if not user.is_active:
            return JsonResponse({'status': 'error', 'message': "Vendor account is suspended or inactive."}, status=403)

        if user.role not in PROVIDER_ROLES and not user.is_superuser:
            return JsonResponse({'status': 'error', 'message': f"Access denied. Account is registered as {user.role}, not a service provider."}, status=403)

        kyc_status, is_verified = _get_provider_kyc_status(user)

        user.backend = 'django.contrib.auth.backends.ModelBackend'
        login(request, user)

        profile = getattr(user, 'vendor_profile', None)
        v_id = profile.id if profile else user.id
        code = f"VEN{v_id:03d}"
        company_name = (profile.company_name if profile and profile.company_name else user.get_full_name()) or user.username
        location = profile.location if profile else 'Unknown'
        address = profile.address if profile and profile.address else '—'
        vendor_type = profile.vendor_type if profile else 'vendor'
        experience = profile.experience if profile else 0

        mobile = ''
        try:
            if profile and profile.mobile:
                mobile = profile.mobile
            elif hasattr(user, 'user_profile') and user.user_profile.phone_number:
                mobile = user.user_profile.phone_number
        except Exception:
            pass

        img_field = (profile.image or profile.profile_image) if profile else None
        img_url = _build_absolute_image_url(request, img_field)
        token_key = _get_or_create_auth_token(user)
        response_data = {
            'status': 'success',
            'message': f"Service provider '{company_name}' logged in successfully",
            'token': token_key,
            'token_type': 'Bearer',
            'role': user.role,
            'kyc_status': kyc_status,
            'is_verified': is_verified,
            'vendor': {
                'id': code,
                'vendor_id': v_id,
                'vendor_code': code,
                'user_id': user.id,
                'name': user.get_full_name() or user.username,
                'company_name': company_name,
                'contact': mobile,
                'mobile': mobile,
                'email': user.email or '',
                'location': location,
                'address': address,
                'vendor_type': vendor_type,
                'experience': experience,
                'dob': str(profile.dob) if profile and profile.dob else '',
                'gender': profile.gender if profile and profile.gender else '',
                'id_proof': profile.id_proof if profile and profile.id_proof else '',
                'about': profile.about if profile and profile.about else '',
                'image': img_url,
                'profile_image': img_url,
                'kyc_status': kyc_status,
                'is_verified': is_verified,
                'role': user.role
            }
        }
        return JsonResponse(response_data, status=200)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


# 3. EXISTING MANAGEMENT APIS (Users, Categories, Nav)

@csrf_exempt
@require_POST
def add_user_api(request):
    try:
        data = _parse_api_request(request)
        name = data.get('name', '').strip()
        email = data.get('email', '').strip()
        mobile = data.get('mobile', '').strip()
        password = data.get('password', '').strip()

        if not name or not password:
            return JsonResponse({'success': False, 'error': 'Name and password are required.'})

        username = email if email else name.replace(" ", "").lower() + str(User.objects.count())

        if User.objects.filter(username=username).exists():
            import random
            username = username + str(random.randint(100, 999))

        user = User.objects.create(
            username=username,
            email=email,
            role='USER',
            first_name=name
        )
        user.set_password(password)
        
        # Tag with Area Admin's assigned state if created by an area admin
        if request.user.is_authenticated and request.user.role == 'ADMIN' and not request.user.is_superuser:
            user.assigned_state = request.user.assigned_state
        user.save()

        UserProfile.objects.create(user=user, phone_number=mobile)

        user_data = {
            'id': f'USR-{user.id:04d}',
            'name': name,
            'email': email or 'â€”',
            'mobile': mobile or 'â€”',
            'location': user.assigned_state or 'Unknown',
            'quickServices': 0,
            'status': 'active',
            'registered': user.date_joined.strftime('%Y-%m-%d')
        }

        return JsonResponse({'success': True, 'user': user_data})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})


def user_nav_data_api(request):
    if request.user.is_authenticated:
        u = request.user
        name = u.get_full_name() or u.username
        initials = (u.first_name[:1].upper() + u.last_name[:1].upper()) if u.first_name else u.username[:2].upper()
        
        user_city = None
        user_state = None
        u_prof = getattr(u, 'user_profile', None)
        if u_prof and u_prof.city:
            user_city = u_prof.city.strip()
            user_state = u_prof.state.strip() if u_prof.state else None
        if not user_city:
            user_city = request.session.get('user_city') or request.COOKIES.get('sugu_user_city')
            user_state = request.session.get('user_state') or request.COOKIES.get('sugu_user_state')
        if not user_city and getattr(u, 'assigned_city', None):
            user_city = u.assigned_city.strip()
            user_state = u.assigned_state.strip() if u.assigned_state else None
        if not user_city and hasattr(u, 'vendor_profile') and u.vendor_profile and u.vendor_profile.location:
            parts = u.vendor_profile.location.split(',')
            user_city = parts[0].strip()
            if len(parts) > 1:
                user_state = parts[1].strip()

        if not user_city:
            user_city = "Ranchi"
            user_state = "Jharkhand"

        active_cities = {c.lower().strip() for c in Location.objects.filter(status='active').values_list('city', flat=True) if c}
        is_service_available = user_city.lower().strip() in active_cities

        return JsonResponse({
            'name': name,
            'initials': initials,
            'city': user_city,
            'state': user_state,
            'is_service_available': is_service_available,
        })
    return JsonResponse({'name': 'Guest', 'initials': 'GU', 'is_service_available': True})


@csrf_exempt
@require_POST
def add_category_api(request):
    if not (request.user.is_authenticated and request.user.is_superuser):
        return JsonResponse({'success': False, 'error': 'Permission Denied: Category management is restricted to Super Admin.'}, status=403)
    try:
        data = _parse_api_request(request)
        name = data.get('name', '').strip()
        service_type = data.get('service_type', 'both')
        status = data.get('status', 'active')

        if not name:
            return JsonResponse({'success': False, 'error': 'Name is required.'})

        image = request.FILES.get('image')
        cat = Category.objects.create(
            name=name,
            service_type=service_type,
            status=status,
            image=image
        )

        cat_img = _build_absolute_image_url(request, cat.image, cat.image_url)
        cat_data = {
            'id': cat.id,
            'name': cat.name,
            'service_type': cat.service_type,
            'status': cat.status,
            'icon_class': cat.icon_class,
            'icon_color': cat.icon_color,
            'image': cat_img,
            'image_url': cat_img,
            'created_at': cat.created_at.strftime('%Y-%m-%d')
        }

        return JsonResponse({'success': True, 'category': cat_data})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})


@csrf_exempt
@require_POST
def update_category_api(request):
    if not (request.user.is_authenticated and request.user.is_superuser):
        return JsonResponse({'success': False, 'error': 'Permission Denied: Category management is restricted to Super Admin.'}, status=403)
    try:
        data = _parse_api_request(request)
        cat_id = data.get('id')
        name = data.get('name', '').strip()
        service_type = data.get('service_type', 'both')
        status = data.get('status', 'active')

        if not cat_id or not name:
            return JsonResponse({'success': False, 'error': 'ID and Name are required.'})

        cat = Category.objects.get(id=cat_id)
        cat.name = name
        cat.service_type = service_type
        cat.status = status
        if 'image' in request.FILES:
            cat.image = request.FILES['image']
        elif data.get('clear_image') or request.POST.get('clear_image') == '1':
            cat.image = None
        cat.save()

        cat_img = _build_absolute_image_url(request, cat.image, cat.image_url)
        cat_data = {
            'id': cat.id,
            'name': cat.name,
            'service_type': cat.service_type,
            'status': cat.status,
            'icon_class': cat.icon_class,
            'icon_color': cat.icon_color,
            'image': cat_img,
            'image_url': cat_img,
            'created_at': cat.created_at.strftime('%Y-%m-%d')
        }

        return JsonResponse({'success': True, 'category': cat_data})
    except Category.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Category not found.'})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})


@csrf_exempt
@require_POST
def delete_category_api(request):
    if not (request.user.is_authenticated and request.user.is_superuser):
        return JsonResponse({'success': False, 'error': 'Permission Denied: Category management is restricted to Super Admin.'}, status=403)
    try:
        data = _parse_api_request(request)
        cat_id = data.get('id')

        if not cat_id:
            return JsonResponse({'success': False, 'error': 'ID is required.'})

        cat = Category.objects.get(id=cat_id)
        cat.delete()

        return JsonResponse({'success': True})
    except Category.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Category not found.'})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})


# 4. UNIFIED AUTH & OTP APIS

@csrf_exempt
@require_POST
def unified_login_api(request):
    """
    API for Unified Login (Email / Mobile + Password)
    URL: /api/auth/login/
    Method: POST
    Params: username or mobile or email (required), password (required)
    """
    try:
        data = _parse_api_request(request)
        identifier = (data.get('username') or data.get('email') or data.get('mobile') or data.get('contact') or '').strip()
        password = data.get('password', '')

        if not identifier or not password:
            return JsonResponse({'status': 'error', 'message': "Email/mobile and password are required."}, status=400)

        # Enforce exactly 10 digits if login identifier is a mobile number
        if identifier and '@' not in identifier and re.match(r'^\+?[0-9\s\-]+$', identifier):
            norm = _normalize_phone(identifier)
            if len(norm) != 10:
                return JsonResponse({'status': 'error', 'message': "Mobile number must be exactly 10 digits."}, status=400)

        user = _resolve_user_identifier(identifier)
        if not user or not user.check_password(password):
            return JsonResponse({'status': 'error', 'message': "Invalid credentials."}, status=401)

        if not user.is_active:
            return JsonResponse({'status': 'error', 'message': "Account is suspended or inactive."}, status=403)

        kyc_status, is_verified = _get_provider_kyc_status(user)

        user.backend = 'django.contrib.auth.backends.ModelBackend'
        login(request, user)

        role = user.role
        redirect_url = '/admin-dashboard' if (role == 'ADMIN' or user.is_superuser) else ('/vendor/dashboard' if role in PROVIDER_ROLES else '/')
        full_name = user.get_full_name() or user.first_name or user.username
        code = f"VEN{user.vendor_profile.id:03d}" if hasattr(user, 'vendor_profile') else f"USR{user.id:03d}"
        token_key = _get_or_create_auth_token(user)

        resp = {
            'status': 'success',
            'message': f"Welcome back, {full_name}!",
            'role': role,
            'token': token_key,
            'token_type': 'Bearer',
            'is_verified': is_verified,
            'user': {
                'id': code,
                'user_id': user.id,
                'name': full_name,
                'username': user.username,
                'email': user.email or 'â€”',
                'role': role
            }
        }
        if kyc_status is not None:
            resp['kyc_status'] = kyc_status
        return JsonResponse(resp, status=200)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@csrf_exempt
@require_POST
def unified_otp_login_api(request):
    """
    API for Unified OTP Login (Mobile + OTP)
    URL: /api/auth/otp-login/
    Method: POST
    Params: mobile (required), otp (required)
    """
    try:
        data = _parse_api_request(request)
        mobile = (data.get('mobile') or data.get('contact') or data.get('phone') or data.get('phone_number') or '').strip()
        otp = (data.get('otp') or data.get('otp_code') or data.get('code') or '').strip()

        if not mobile:
            return JsonResponse({'status': 'error', 'message': "Field 'mobile' is required."}, status=400)
        norm_phone = _normalize_phone(mobile)
        if len(norm_phone) != 10:
            return JsonResponse({'status': 'error', 'message': "Please enter a valid 10-digit mobile number."}, status=400)
        if not otp:
            return JsonResponse({'status': 'error', 'message': "Field 'otp' is required."}, status=400)

        # 1. Verify OTP (allows active OTP regardless of purpose tag or master demo 123456)
        is_valid, msg = _verify_otp_code(mobile, otp, purpose=None, allow_already_verified=True)
        if not is_valid:
            return JsonResponse({'status': 'error', 'message': msg}, status=400)

        # 2. Find user by mobile or auto-provision if new
        user = _resolve_user_identifier(mobile)
        norm_phone = _normalize_phone(mobile) or str(mobile).strip()
        if not user:
            req_role = (data.get('role') or 'CUSTOMER').strip().upper().replace(' ', '_')
            if req_role in PROVIDER_ROLES:
                base_username = f"ven_{norm_phone}"
                uname = base_username
                c = 1
                while User.objects.filter(username=uname).exists():
                    uname = f"{base_username}_{c}"
                    c += 1
                email = f"{uname}@sugu.local"
                user = User.objects.create_user(
                    username=uname,
                    email=email,
                    first_name=f"Partner {norm_phone[-4:]}",
                    role='SERVICE_PROVIDER'
                )
                user.set_unusable_password()
                user.save()
                is_sp, is_ev, mode_err = parse_vendor_modes(data, default_service=True, default_ecom=False)
                if mode_err:
                    return JsonResponse({'status': 'error', 'message': mode_err}, status=400)
                VendorProfile.objects.create(
                    user=user,
                    company_name=f"Partner {norm_phone[-4:]}",
                    location="Local",
                    vendor_type="vendor",
                    mobile=mobile,
                    is_service_provider=is_sp,
                    is_ecom_vendor=is_ev,
                )
                UserProfile.objects.get_or_create(user=user, defaults={'phone_number': mobile})
            elif req_role in ['DELIVERY_PARTNER', 'DELIVERY', 'RIDER']:
                base_username = f"del_{norm_phone}"
                uname = base_username
                c = 1
                while User.objects.filter(username=uname).exists():
                    uname = f"{base_username}_{c}"
                    c += 1
                email = f"{uname}@elecmart.local"
                user = User.objects.create_user(
                    username=uname,
                    email=email,
                    first_name=f"Rider {norm_phone[-4:]}",
                    role='DELIVERY_PARTNER'
                )
                user.set_unusable_password()
                user.save()
                from .models import DeliveryPartnerProfile
                DeliveryPartnerProfile.objects.get_or_create(user=user)
            else:
                base_username = f"usr_{norm_phone}"
                uname = base_username
                c = 1
                while User.objects.filter(username=uname).exists():
                    uname = f"{base_username}_{c}"
                    c += 1
                email = f"{uname}@sugu.local"
                user = User.objects.create_user(
                    username=uname,
                    email=email,
                    first_name=f"Customer {norm_phone[-4:]}",
                    role='USER'
                )
                user.set_unusable_password()
                user.save()
                UserProfile.objects.create(
                    user=user,
                    phone_number=mobile
                )

        if data.get('role') and not user.is_superuser and not _roles_match(user.role, data.get('role')):
            return JsonResponse({
                'status': 'error',
                'message': f"Access denied. Account is registered as {user.role}, not {data.get('role')}."
            }, status=403)

        if not user.is_active:
            return JsonResponse({'status': 'error', 'message': "Account is suspended or inactive."}, status=403)

        kyc_status, is_verified = _get_provider_kyc_status(user)

        # Invalidate the OTP so it cannot be reused
        OTPVerification.objects.filter(
            Q(mobile=norm_phone) | Q(mobile=str(mobile).strip()),
            otp=otp
        ).update(is_verified=True, expires_at=timezone.now())

        user.backend = 'django.contrib.auth.backends.ModelBackend'
        login(request, user)

        role = user.role
        redirect_url = '/admin-dashboard' if (role == 'ADMIN' or user.is_superuser) else ('/vendor/dashboard' if role in PROVIDER_ROLES else '/')
        full_name = user.get_full_name() or user.first_name or user.username
        vp = getattr(user, 'vendor_profile', None)
        code = f"VEN{vp.id:03d}" if vp else f"USR{user.id:03d}"
        token_key = _get_or_create_auth_token(user)

        user_payload = {
            'id': code,
            'user_id': user.id,
            'name': full_name,
            'username': user.username,
            'email': user.email or '',
            'mobile': mobile,
            'role': role,
        }
        if vp is not None or role in PROVIDER_ROLES:
            user_payload.update({
                'vendor_id': vp.id if vp else None,
                'vendor_code': (vp.vendor_code or code) if vp else code,
                'company_name': (vp.company_name or '') if vp else '',
                'is_service_provider': bool(getattr(vp, 'is_service_provider', True)) if vp else True,
                'is_ecom_vendor': bool(getattr(vp, 'is_ecom_vendor', False)) if vp else False,
                'partner_modes': partner_modes_list(vp),
            })

        resp = {
            'status': 'success',
            'message': f"Welcome back, {full_name}!",
            'role': role,
            'token': token_key,
            'token_type': 'Bearer',
            'is_verified': is_verified,
            'user': user_payload,
        }
        if kyc_status is not None:
            resp['kyc_status'] = kyc_status
        return JsonResponse(resp, status=200)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@csrf_exempt
def check_phone_api(request):
    """
    API to Check if a Phone Number is Already Registered or Not
    URL: /api/auth/check-phone/
    Method: POST or GET
    Params: mobile (required), role (optional: 'CUSTOMER', 'SERVICE_PROVIDER', 'DELIVERY_PARTNER')
    """
    try:
        data = _parse_api_request(request)
        mobile = (
            data.get('mobile') or 
            data.get('phone') or 
            data.get('phone_number') or 
            data.get('contact') or ''
        ).strip()
        role = (data.get('role') or '').strip().upper()

        if not mobile:
            return JsonResponse({'status': 'error', 'message': "Field 'mobile' or 'phone' is required."}, status=400)

        norm_phone = _normalize_phone(mobile)
        if len(norm_phone) != 10:
            return JsonResponse({'status': 'error', 'message': "Please enter a valid 10-digit mobile number."}, status=400)

        # Search UserProfile by normalized or exact phone number
        query = Q(phone_number__iexact=mobile)
        if norm_phone:
            query |= Q(phone_number__iexact=norm_phone) | Q(phone_number__endswith=norm_phone)

        u_prof = UserProfile.objects.filter(query).select_related('user').first()
        user = u_prof.user if (u_prof and u_prof.user) else None

        if not user:
            # Check VendorProfile by mobile
            query_v = Q(mobile__iexact=mobile)
            if norm_phone:
                query_v |= Q(mobile__iexact=norm_phone) | Q(mobile__endswith=norm_phone)
            v_prof = VendorProfile.objects.filter(query_v).select_related('user').first()
            if v_prof and v_prof.user:
                user = v_prof.user

        if not user:
            # Fallback check in CustomUser if username matches phone
            user = User.objects.filter(
                Q(username__iexact=mobile) |
                Q(username__iexact=f"usr_{norm_phone}") |
                Q(username__iexact=f"ven_{norm_phone}")
            ).first()

        if user:
            code = f"VEN{user.vendor_profile.id:03d}" if hasattr(user, 'vendor_profile') else f"USR{user.id:03d}"
            full_name = user.get_full_name() or user.first_name or user.username

            res = {
                'status': 'success',
                'is_registered': True,
                'mobile': mobile,
                'message': f"Phone number '{mobile}' is already registered.",
                'user': {
                    'user_id': user.id,
                    'user_code': code,
                    'name': full_name,
                    'role': user.role,
                    'email': user.email or ''
                }
            }
            if role:
                matched = user.is_superuser or _roles_match(user.role, role)
                res['matches_role'] = matched
                if not matched:
                    res['message'] = f"Phone number '{mobile}' is registered as a {user.role}, not {role}."
            return JsonResponse(res, status=200)
        else:
            return JsonResponse({
                'status': 'success',
                'is_registered': False,
                'mobile': mobile,
                'message': f"Phone number '{mobile}' is not registered."
            }, status=200)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@csrf_exempt
@require_POST
def send_otp_api(request):
    """
    API for Sending OTP to Mobile Number
    URL: /api/auth/send-otp/
    Method: POST
    Params: mobile (required), purpose (optional: 'login', 'signup', 'general', default: 'general'), role (optional: 'CUSTOMER', 'SERVICE_PROVIDER', 'DELIVERY_PARTNER')
    """
    try:
        data = _parse_api_request(request)
        mobile = (data.get('mobile') or data.get('contact') or data.get('phone_number') or '').strip()
        purpose = (data.get('purpose') or 'general').strip().lower()
        role = (data.get('role') or '').strip().upper()

        if not mobile:
            return JsonResponse({'status': 'error', 'message': "Field 'mobile' is required."}, status=400)

        norm_phone = _normalize_phone(mobile)
        if len(norm_phone) != 10:
            return JsonResponse({'status': 'error', 'message': "Please enter a valid 10-digit mobile number."}, status=400)

        existing_user = _resolve_user_identifier(mobile)

        if purpose == 'login':
            if not existing_user:
                return JsonResponse({
                    'status': 'error',
                    'message': f"No registered account found with mobile number '{mobile}'. Please sign up first."
                }, status=404)
            if not existing_user.is_active:
                return JsonResponse({
                    'status': 'error',
                    'message': "Account is suspended or blocked. Contact support."
                }, status=403)
            if role:
                role_match = existing_user.is_superuser or _roles_match(existing_user.role, role)
                if not role_match:
                    return JsonResponse({
                        'status': 'error',
                        'message': f"Account is registered as {existing_user.role}, not {role}."
                    }, status=403)

        elif purpose == 'signup':
            if existing_user:
                return JsonResponse({
                    'status': 'error',
                    'message': f"Mobile number '{mobile}' is already registered with an existing account. Please log in."
                }, status=400)

        otp_record = _generate_otp(mobile, purpose=purpose)

        return JsonResponse({
            'status': 'success',
            'message': f"OTP sent successfully to {mobile}",
            'mobile': mobile,
            'otp': otp_record.otp,
            'purpose': purpose,
            'expires_in_minutes': 10
        }, status=200)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@csrf_exempt
@require_POST
def verify_otp_api(request):
    """
    API for Verifying OTP
    URL: /api/auth/verify-otp/
    Method: POST
    Params: mobile (required), otp (required), purpose (optional)
    """
    try:
        data = _parse_api_request(request)
        mobile = (data.get('mobile') or data.get('contact') or data.get('phone') or data.get('phone_number') or '').strip()
        otp = (data.get('otp') or data.get('otp_code') or data.get('code') or '').strip()
        purpose = data.get('purpose')

        if not mobile:
            return JsonResponse({'status': 'error', 'message': "Field 'mobile' is required."}, status=400)
        if not otp:
            return JsonResponse({'status': 'error', 'message': "Field 'otp' is required."}, status=400)

        is_valid, msg = _verify_otp_code(mobile, otp, purpose=purpose, allow_already_verified=True)
        if not is_valid:
            return JsonResponse({'status': 'error', 'message': msg}, status=400)

        user = _resolve_user_identifier(mobile)
        
        response_data = {
            'status': 'success',
            'message': msg,
            'mobile': mobile,
            'is_verified': True
        }
        
        if user:
            if not user.is_active:
                return JsonResponse({'status': 'error', 'message': "User account is suspended or inactive."}, status=403)
            token_key = _get_or_create_auth_token(user)
            full_name = user.get_full_name() or user.first_name or user.username
            code = f"USR{user.id:03d}" if user.role in ['USER', 'CUSTOMER'] else f"VND{user.id:03d}"
            
            response_data['token'] = token_key
            response_data['token_type'] = 'Bearer'
            response_data['user'] = {
                'id': code,
                'user_id': user.id,
                'user_code': code,
                'name': full_name,
                'username': user.username,
                'email': user.email or 'â€”',
                'mobile': mobile,
                'role': user.role
            }

        return JsonResponse(response_data, status=200)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


# 5. USER OTP SIGNUP & LOGIN APIS

@csrf_exempt
@require_POST
def user_otp_signup_api(request):
    """
    API for User / Customer Registration with OTP
    URL: /api/user/otp-signup/
    Method: POST
    Params: name (required), mobile (required), otp (required), email (optional), password (optional)
    """
    try:
        data = _parse_api_request(request)
        name = (data.get('name') or data.get('first_name') or data.get('full_name') or '').strip()
        mobile = (data.get('mobile') or data.get('contact') or data.get('phone') or data.get('phone_number') or '').strip()
        otp = (data.get('otp') or data.get('otp_code') or data.get('code') or '').strip()
        email = (data.get('email') or '').strip()
        password = data.get('password', '')

        if not name:
            return JsonResponse({'status': 'error', 'message': "Field 'name' is required."}, status=400)
        if not mobile:
            return JsonResponse({'status': 'error', 'message': "Field 'mobile' is required."}, status=400)
        if not otp:
            return JsonResponse({'status': 'error', 'message': "Field 'otp' is required."}, status=400)

        norm_phone = _normalize_phone(mobile)
        if len(norm_phone) != 10:
            return JsonResponse({'status': 'error', 'message': "Please enter a valid 10-digit mobile number."}, status=400)

        # 1. Verify OTP (allows already-verified active OTPs from multi-step verify -> signup flows)
        is_valid, msg = _verify_otp_code(mobile, otp, purpose='signup', allow_already_verified=True)
        if not is_valid:
            return JsonResponse({'status': 'error', 'message': msg}, status=400)

        # 2. Check if mobile already registered
        existing_user = _resolve_user_identifier(mobile)
        if existing_user:
            return JsonResponse({
                'status': 'error',
                'message': f"Mobile number '{mobile}' is already registered with an existing account. Please log in."
            }, status=400)

        # 3. Check / handle optional email
        if email:
            if User.objects.filter(email__iexact=email).exists():
                return JsonResponse({'status': 'error', 'message': f"Email '{email}' is already registered."}, status=400)
        else:
            email = ''

        # 4. Generate unique username
        username = (data.get('username') or '').strip()
        if not username:
            base_username = f"usr_{norm_phone}"
            username = base_username
            counter = 1
            while User.objects.filter(username__iexact=username).exists():
                username = f"{base_username}_{counter}"
                counter += 1
        elif User.objects.filter(username__iexact=username).exists():
            return JsonResponse({'status': 'error', 'message': f"Username '{username}' is already taken."}, status=400)

        user = User.objects.create(
            username=username,
            email=email,
            first_name=name,
            role='USER'
        )
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save()

        user_profile, _ = UserProfile.objects.get_or_create(user=user)
        user_profile.phone_number = mobile
        user_profile.save()

        # Invalidate / consume the used OTP so it cannot be reused
        OTPVerification.objects.filter(
            Q(mobile=norm_phone) | Q(mobile=str(mobile).strip()),
            otp=otp
        ).update(is_verified=True, expires_at=timezone.now())

        # Session login
        user.backend = 'django.contrib.auth.backends.ModelBackend'
        login(request, user)

        code = f"USR{user.id:03d}"
        token_key = _get_or_create_auth_token(user)
        response_data = {
            'status': 'success',
            'message': f"User '{name}' registered and logged in successfully via OTP",
            'token': token_key,
            'token_type': 'Bearer',
            'user': {
                'id': code,
                'user_id': user.id,
                'user_code': code,
                'name': name,
                'username': user.username,
                'email': user.email,
                'mobile': mobile,
                'role': 'USER'
            }
        }
        return JsonResponse(response_data, status=201)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@csrf_exempt
@require_POST
def user_otp_login_api(request):
    """
    API for User / Customer Login with OTP
    URL: /api/user/otp-login/
    Method: POST
    Params: mobile (required), otp (required)
    """
    try:
        data = _parse_api_request(request)
        mobile = (data.get('mobile') or data.get('contact') or data.get('phone') or data.get('phone_number') or '').strip()
        otp = (data.get('otp') or data.get('otp_code') or data.get('code') or '').strip()

        if not mobile:
            return JsonResponse({'status': 'error', 'message': "Field 'mobile' is required."}, status=400)
        if not otp:
            return JsonResponse({'status': 'error', 'message': "Field 'otp' is required."}, status=400)

        # 1. Verify OTP (allows already verified active OTP)
        is_valid, msg = _verify_otp_code(mobile, otp, purpose='login', allow_already_verified=True)
        if not is_valid:
            return JsonResponse({'status': 'error', 'message': msg}, status=400)

        # 2. Find user by mobile
        user = _resolve_user_identifier(mobile)
        if not user:
            return JsonResponse({
                'status': 'error',
                'message': f"No account found with mobile number '{mobile}'. Please sign up first."
            }, status=404)

        if not user.is_active:
            return JsonResponse({'status': 'error', 'message': "User account is suspended or inactive."}, status=403)

        if user.role not in ['USER', 'CUSTOMER'] and not user.is_superuser:
            return JsonResponse({
                'status': 'error',
                'message': f"Access denied. Account is registered as {user.role}, not a customer user."
            }, status=403)

        # Invalidate the OTP so it cannot be reused
        norm_phone = _normalize_phone(mobile)
        OTPVerification.objects.filter(
            Q(mobile=norm_phone) | Q(mobile=str(mobile).strip()),
            otp=otp
        ).update(is_verified=True, expires_at=timezone.now())

        user.backend = 'django.contrib.auth.backends.ModelBackend'
        login(request, user)

        full_name = user.get_full_name() or user.first_name or user.username
        code = f"USR{user.id:03d}"
        token_key = _get_or_create_auth_token(user)
        response_data = {
            'status': 'success',
            'message': f"User '{full_name}' logged in successfully via OTP",
            'token': token_key,
            'token_type': 'Bearer',
            'user': {
                'id': code,
                'user_id': user.id,
                'user_code': code,
                'name': full_name,
                'username': user.username,
                'email': user.email or 'â€”',
                'mobile': mobile,
                'role': user.role
            }
        }
        return JsonResponse(response_data, status=200)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


# 6. VENDOR OTP SIGNUP & LOGIN APIS

@csrf_exempt
@require_POST
def vendor_otp_signup_api(request):
    """
    API for Service Provider Registration with OTP
    URL: /api/vendor/otp-signup/
    Method: POST
    Params: name (required), mobile (required), otp (required), dob (required), company_name (optional), location (optional)
    """
    try:
        data = _parse_api_request(request)
        name = (data.get('name') or data.get('contact_name') or data.get('first_name') or data.get('full_name') or '').strip()
        company_name = (data.get('company_name') or name).strip()
        mobile = (data.get('mobile') or data.get('contact') or data.get('phone') or data.get('phone_number') or '').strip()
        otp = (data.get('otp') or data.get('otp_code') or data.get('code') or '').strip()
        email = (data.get('email') or '').strip()
        password = data.get('password', '')

        city = (data.get('city') or '').strip()
        state = (data.get('state') or '').strip()
        location = f"{city}, {state}" if (city and state) else (data.get('location') or city or state or 'Ranchi, Jharkhand').strip()
        address = (data.get('address') or '').strip()
        vendor_type = (data.get('vendor_type') or ('company' if company_name else 'vendor')).strip()
        gender = (data.get('gender') or '').strip()
        id_proof = (data.get('id_proof') or '').strip()
        about = (data.get('about') or '').strip()
        profile_image = request.FILES.get('image') or request.FILES.get('profile_image')

        dob_raw = (data.get('dob') or '').strip()
        if not dob_raw:
            return JsonResponse({'status': 'error', 'message': "Field 'dob' is required."}, status=400)
            
        try:
            from datetime import datetime
            dob = datetime.strptime(dob_raw, "%d-%m-%Y").date()
        except ValueError:
            return JsonResponse({'status': 'error', 'message': "Invalid 'dob' format. Expected dd-mm-yyyy."}, status=400)

        experience = data.get('experience', 0)
        try:
            experience = int(experience)
        except (ValueError, TypeError):
            experience = 0

        if not name:
            return JsonResponse({'status': 'error', 'message': "Field 'name' is required."}, status=400)
        if not mobile:
            return JsonResponse({'status': 'error', 'message': "Field 'mobile' is required."}, status=400)
        if not otp:
            return JsonResponse({'status': 'error', 'message': "Field 'otp' is required."}, status=400)

        norm_phone = _normalize_phone(mobile)
        if len(norm_phone) != 10:
            return JsonResponse({'status': 'error', 'message': "Please enter a valid 10-digit mobile number."}, status=400)

        # 1. Verify OTP (allows already verified active OTP)
        is_valid, msg = _verify_otp_code(mobile, otp, purpose='signup', allow_already_verified=True)
        if not is_valid:
            return JsonResponse({'status': 'error', 'message': msg}, status=400)

        # 2. Check if mobile already registered
        existing_user = _resolve_user_identifier(mobile)
        if existing_user:
            return JsonResponse({
                'status': 'error',
                'message': f"Mobile number '{mobile}' is already registered with an existing account. Please log in."
            }, status=400)

        # 3. Check / handle optional email
        if email:
            if User.objects.filter(email__iexact=email).exists():
                return JsonResponse({'status': 'error', 'message': f"Email '{email}' is already registered."}, status=400)
        else:
            email = ''

        # 4. Generate unique username
        username = (data.get('username') or '').strip()
        if not username:
            base_username = f"ven_{norm_phone}"
            username = base_username
            counter = 1
            while User.objects.filter(username__iexact=username).exists():
                username = f"{base_username}_{counter}"
                counter += 1
        elif User.objects.filter(username__iexact=username).exists():
            return JsonResponse({'status': 'error', 'message': f"Username '{username}' is already taken."}, status=400)

        user = User.objects.create(
            username=username,
            email=email,
            first_name=name,
            role='SERVICE_PROVIDER'
        )
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save()

        is_sp, is_ev, mode_err = parse_vendor_modes(data, default_service=True, default_ecom=False)
        if mode_err:
            return JsonResponse({'status': 'error', 'message': mode_err}, status=400)

        vendor_profile = VendorProfile.objects.create(
            user=user,
            company_name=company_name,
            location=location,
            address=address,
            vendor_type=vendor_type,
            experience=experience,
            mobile=mobile,
            dob=dob,
            gender=gender,
            id_proof=id_proof,
            about=about,
            image=profile_image,
            is_service_provider=is_sp,
            is_ecom_vendor=is_ev,
        )
        if profile_image and vendor_profile.image:
            VendorProfile.objects.filter(pk=vendor_profile.pk).update(profile_image=vendor_profile.image.name)
            vendor_profile.profile_image.name = vendor_profile.image.name

        user_profile, _ = UserProfile.objects.get_or_create(user=user)
        user_profile.phone_number = mobile
        user_profile.save()

        # Handle KYC Documents
        id_type = request.POST.get('id_type') or data.get('id_type')
        id_document_front = request.FILES.get('id_document_front')
        id_document_back = request.FILES.get('id_document_back')
        business_license = request.FILES.get('business_license')
        if id_type and id_document_front:
            VendorKYC.objects.create(
                vendor=user,
                id_type=id_type,
                id_number=id_proof or '',
                id_document_front=id_document_front,
                id_document_back=id_document_back,
                business_license=business_license,
                status='pending'
            )

        # Invalidate / consume the used OTP so it cannot be reused
        OTPVerification.objects.filter(
            Q(mobile=norm_phone) | Q(mobile=str(mobile).strip()),
            otp=otp
        ).update(is_verified=True, expires_at=timezone.now())

        code = f"VEN{vendor_profile.id:03d}"
        display_name = company_name or name
        token_key = _get_or_create_auth_token(user)
        img_url = _build_absolute_image_url(request, vendor_profile.image or vendor_profile.profile_image)
        response_data = {
            'status': 'success',
            'message': f"Service provider '{display_name}' registered successfully. Your profile is under verification by admins.",
            'token': token_key,
            'token_type': 'Bearer',
            'role': user.role,
            'vendor': {
                'id': code,
                'vendor_id': vendor_profile.id,
                'vendor_code': code,
                'user_id': user.id,
                'name': name,
                'company_name': company_name,
                'contact': mobile,
                'mobile': mobile,
                'email': user.email,
                'location': location,
                'address': address or '—',
                'vendor_type': vendor_type,
                'experience': experience,
                'dob': str(vendor_profile.dob) if vendor_profile.dob else '',
                'gender': vendor_profile.gender or '',
                'id_proof': vendor_profile.id_proof or '',
                'about': vendor_profile.about or '',
                'image': img_url,
                'profile_image': img_url,
                'is_service_provider': vendor_profile.is_service_provider,
                'is_ecom_vendor': vendor_profile.is_ecom_vendor,
                'partner_modes': partner_modes_list(vendor_profile),
                'role': user.role
            }
        }
        return JsonResponse(response_data, status=201)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@csrf_exempt
@require_POST
def vendor_otp_login_api(request):
    """
    API for Vendor Login with OTP
    URL: /api/vendor/otp-login/
    Method: POST
    Params: mobile (required), otp (required)
    """
    try:
        data = _parse_api_request(request)
        mobile = (data.get('mobile') or data.get('contact') or data.get('phone') or data.get('phone_number') or '').strip()
        otp = (data.get('otp') or data.get('otp_code') or data.get('code') or '').strip()

        if not mobile:
            return JsonResponse({'status': 'error', 'message': "Field 'mobile' is required."}, status=400)
        if not otp:
            return JsonResponse({'status': 'error', 'message': "Field 'otp' is required."}, status=400)

        # 1. Verify OTP (allows already verified active OTP)
        is_valid, msg = _verify_otp_code(mobile, otp, purpose='login', allow_already_verified=True)
        if not is_valid:
            return JsonResponse({'status': 'error', 'message': msg}, status=400)

        # 2. Find user by mobile
        user = _resolve_user_identifier(mobile)
        if not user:
            return JsonResponse({
                'status': 'error',
                'message': f"No vendor account found with mobile number '{mobile}'. Please sign up first."
            }, status=404)

        if not user.is_active:
            return JsonResponse({'status': 'error', 'message': "Vendor account is suspended or inactive."}, status=403)

        if user.role not in PROVIDER_ROLES and not user.is_superuser:
            return JsonResponse({
                'status': 'error',
                'message': f"Access denied. Account is registered as {user.role}, not a service provider."
            }, status=403)

        kyc_status, is_verified = _get_provider_kyc_status(user)

        # Invalidate the OTP so it cannot be reused
        norm_phone = _normalize_phone(mobile)
        OTPVerification.objects.filter(
            Q(mobile=norm_phone) | Q(mobile=str(mobile).strip()),
            otp=otp
        ).update(is_verified=True, expires_at=timezone.now())

        user.backend = 'django.contrib.auth.backends.ModelBackend'
        login(request, user)

        vendor_data = _serialize_vendor_profile_data(user, request)
        company_name = vendor_data.get('company_name') or vendor_data.get('name') or user.username
        token_key = _get_or_create_auth_token(user)

        response_data = {
            'status': 'success',
            'message': f"Vendor '{company_name}' logged in successfully via OTP",
            'token': token_key,
            'token_type': 'Bearer',
            'role': user.role,
            'kyc_status': kyc_status,
            'is_verified': is_verified,
            'vendor': vendor_data
        }
        return JsonResponse(response_data, status=200)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)






@csrf_exempt
@require_POST
def user_post_quick_service_api(request):
    """
    Deprecated / Invalid Operation:
    Customers cannot create service listings.
    Browse available Home Services via GET /api/services/catalog/ and book via POST /api/services/book-with-slot/.
    """
    return JsonResponse({
        'status': 'error',
        'message': "Customers cannot create service listings. Browse services via GET /api/services/catalog/ and book via POST /api/services/book-with-slot/."
    }, status=400)


# SERVICE LISTING & IMAGE DATA APIS (for Flutter app)

def _build_absolute_image_url(request, image_field=None, image_url_str=None):
    """
    Builds a full absolute URL for an image field or a raw image_url string.
    Returns empty string if no image is available.
    """
    if image_field and hasattr(image_field, 'url') and image_field.name:
        return request.build_absolute_uri(image_field.url)
    if image_url_str:
        if image_url_str.startswith('http'):
            return image_url_str
        return request.build_absolute_uri(image_url_str)
    return ''


def _serialize_quick_service(request, qs, vendor_profile=None, reviews_avg=None, reviews_count=None):
    """
    Serializes a QuickService instance into a dictionary with full image URLs.
    """
    from django.db.models import Avg, Count

    vendor = qs.vendor
    if vendor_profile is None:
        vendor_profile = getattr(vendor, 'vendor_profile', None)

    # Image: prefer uploaded image, then image_url field
    service_image = _build_absolute_image_url(request, qs.image, qs.image_url)
    gallery_imgs = []
    if service_image:
        gallery_imgs.append(service_image)
    for gi in qs.gallery_images.all():
        if gi.image:
            g_url = _build_absolute_image_url(request, gi.image)
            if g_url and g_url not in gallery_imgs:
                gallery_imgs.append(g_url)

    # Vendor profile image
    vendor_image = ''
    if vendor_profile:
        vp_img = vendor_profile.image or vendor_profile.profile_image
        if vp_img:
            vendor_image = _build_absolute_image_url(request, vp_img)

    # Rating from VendorProfile (pre-computed aggregate)
    rating = float(vendor_profile.rating) if vendor_profile and vendor_profile.rating else 0.0

    # Reviews count (lazy fetch if not pre-computed)
    if reviews_count is None:
        from .models import ServiceReview
        reviews_count = ServiceReview.objects.filter(vendor=vendor, status='published').count()

    # Location text
    location_text = ''
    if qs.locality:
        location_text = qs.locality
    elif qs.location:
        location_text = f"{qs.location.city}, {qs.location.state}"
    elif vendor_profile:
        location_text = vendor_profile.location or ''

    # Vendor display name
    vendor_name = (vendor_profile.company_name if vendor_profile and vendor_profile.company_name else None) or vendor.get_full_name() or vendor.username

    return {
        'id': qs.id,
        'title': qs.title,
        'description': qs.description or '',
        'category': qs.category.name if qs.category else 'General',
        'category_id': qs.category.id if qs.category else None,
        'subcategory': qs.subcategory.name if getattr(qs, 'subcategory', None) else (qs.tags or ''),
        'subcategory_id': qs.subcategory.id if getattr(qs, 'subcategory', None) else None,
        'gender': getattr(qs, 'gender', 'all') or 'all',
        'delivery_mode': getattr(qs, 'delivery_mode', 'both') or 'both',
        'duration': getattr(qs, 'duration', '') or '45 mins',
        'brand_name': getattr(qs, 'brand_name', '') or '',
        'is_mono_pack': bool(getattr(qs, 'is_mono_pack', False)),
        'parlour_name': getattr(qs, 'parlour_name', '') or '',
        'base_price': float(qs.base_price),
        'service_packages': qs.service_packages or [],
        'image': service_image,
        'images': gallery_imgs,
        'inclusions': qs.inclusions or [],
        'exclusions': qs.exclusions or [],
        'tags': qs.tags or '',
        'status': qs.status,
        'location': location_text,
        'latitude': float(qs.latitude) if qs.latitude else None,
        'longitude': float(qs.longitude) if qs.longitude else None,
        'locality': qs.locality or '',
        'service_radius_km': qs.service_radius_km,
        'vendor': {
            'id': vendor.id,
            'name': vendor_name,
            'image': vendor_image,
            'profile_image': vendor_image,
            'rating': rating,
            'reviews_count': reviews_count,
            'experience': vendor_profile.experience if vendor_profile else 0,
            'location': vendor_profile.location if vendor_profile else '',
            'vendor_type': vendor_profile.vendor_type if vendor_profile else 'vendor',
            'about': vendor_profile.about if vendor_profile and vendor_profile.about else '',
            'is_online': vendor_profile.is_online if vendor_profile else True,
        },
        'created_at': qs.created_at.strftime("%Y-%m-%d %H:%M:%S"),
        'is_available': qs.status == 'active' and (vendor_profile.is_online if vendor_profile else True),
    }


@csrf_exempt
def services_nearby_api(request):
    """
    API to browse and search active QuickServices.
    URL: /api/services/nearby/ or /api/services/ or /api/quick-services/
    Method: GET

    Query Parameters:
        category_id    - Filter by Category ID (int, optional)
        category       - Filter by Category name (string, partial match, optional)
        subcategory_id - Filter by SubCategory ID (int, optional)
        subcategory    - Filter by SubCategory name or tag (string, optional, alias: 'sub')
        search / q     - Search keyword matching title, description, tags, category, subcategory (optional)
        lat            - User latitude for distance calculation (float, optional)
        lng            - User longitude for distance calculation (float, optional)
        radius         - Max distance radius in km (float, default: 50)
        status         - Service status filter: 'active' (default), 'all', 'paused'
        sort           - Sort by: 'distance' (default if lat/lng), 'newest', 'price_asc', 'price_desc'
        page           - Page number (int, default: 1)
        page_size      - Items per page (int, default: 20, max: 50)
    """
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

    try:
        from django.db.models import Avg, Count
        from .models import ServiceReview
        import math

        data = _parse_api_request(request)
        lat = data.get('lat') or request.GET.get('lat')
        lng = data.get('lng') or request.GET.get('lng')
        city = (data.get('city') or request.GET.get('city') or '').strip()
        state = (data.get('state') or request.GET.get('state') or '').strip()
        location_param = (data.get('location') or request.GET.get('location') or '').strip()

        # Infer location only when coordinates or location string are explicitly supplied by client.
        # Avoid hiding admin-catalog Home Services that have no city/geo coordinates.
        from .customer_services import (
            MAX_SERVICE_RADIUS_KM,
            check_location_serviceability,
            effective_service_radius,
            parse_geo_pair,
            resolve_service_coords,
        )
        try:
            radius = min(max(0.5, float(data.get('radius') or request.GET.get('radius') or MAX_SERVICE_RADIUS_KM)), MAX_SERVICE_RADIUS_KM)
        except (ValueError, TypeError):
            radius = MAX_SERVICE_RADIUS_KM

        from .views import resolve_coordinates_for_location, haversine_distance_km
        if (not lat or not lng) and location_param:
            coords = resolve_coordinates_for_location(location_param, default_coords=None)
            if coords:
                lat, lng = coords[0], coords[1]

        user_lat, user_lng, geo_err = parse_geo_pair(lat, lng)
        if geo_err:
            return JsonResponse({'status': 'error', 'message': geo_err}, status=400)

        category = (data.get('category') or request.GET.get('category') or '').strip()
        category_id = data.get('category_id') or request.GET.get('category_id')
        subcategory = (data.get('subcategory') or data.get('sub') or request.GET.get('subcategory') or request.GET.get('sub') or '').strip()
        subcategory_id = data.get('subcategory_id') or request.GET.get('subcategory_id')
        search = (data.get('search') or data.get('q') or request.GET.get('search') or request.GET.get('q') or '').strip()
        status = (data.get('status') or request.GET.get('status') or 'active').strip()
        sort_by = (data.get('sort') or request.GET.get('sort') or '').strip().lower()
        page = int(data.get('page') or request.GET.get('page', 1))
        page_size = min(int(data.get('page_size') or request.GET.get('page_size', 20)), 50)

        qs = QuickService.objects.filter(
            Q(category__isnull=True) | Q(category__service_type__in=['quick_service', 'both'])
        ).select_related(
            'vendor', 'vendor__vendor_profile', 'category', 'subcategory', 'location'
        )

        # Status filter (default: active + admin approved)
        if status and status.lower() != 'all':
            qs = qs.filter(status=status)
            if status.lower() == 'active':
                qs = qs.filter(approval_status='approved')
        else:
            qs = qs.filter(approval_status='approved')

        # City filter (exclude other cities unless city='all')
        if city and city.lower() != 'all':
            qs = qs.filter(
                Q(location__city__iexact=city) |
                Q(locality__icontains=city) |
                Q(vendor__vendor_profile__location__icontains=city) |
                Q(vendor__assigned_city__iexact=city)
            )

        # State filter
        if state and state.lower() != 'all':
            qs = qs.filter(
                Q(location__state__iexact=state) |
                Q(vendor__assigned_state__iexact=state) |
                Q(vendor__vendor_profile__location__icontains=state)
            )

        # Category filter
        if category_id:
            qs = qs.filter(category_id=category_id)
        elif category:
            qs = qs.filter(category__name__icontains=category)

        # SubCategory filter
        if subcategory_id:
            qs = qs.filter(subcategory_id=subcategory_id)
        elif subcategory and subcategory.lower() != 'all':
            qs = qs.filter(
                Q(subcategory__name__icontains=subcategory) |
                Q(tags__icontains=subcategory)
            )

        # Gender / Target Audience filter (women, men, all)
        gender_param = (data.get('gender') or request.GET.get('gender') or '').strip().lower()
        if gender_param and gender_param != 'all':
            qs = qs.filter(Q(gender=gender_param) | Q(gender='all') | Q(gender__isnull=True))

        # Delivery Mode filter (home, parlour, both)
        delivery_mode_param = (data.get('delivery_mode') or request.GET.get('delivery_mode') or '').strip().lower()
        if delivery_mode_param and delivery_mode_param != 'all':
            qs = qs.filter(Q(delivery_mode=delivery_mode_param) | Q(delivery_mode='both') | Q(delivery_mode__isnull=True))

        # Keyword search
        if search:
            qs = qs.filter(
                Q(title__icontains=search) |
                Q(description__icontains=search) |
                Q(tags__icontains=search) |
                Q(category__name__icontains=search) |
                Q(subcategory__name__icontains=search)
            )

        # Sort order before distance calculation
        if sort_by == 'price_asc':
            all_services = list(qs.order_by('base_price'))
        elif sort_by == 'price_desc':
            all_services = list(qs.order_by('-base_price'))
        else:
            all_services = list(qs.order_by('-created_at'))

        # Geo-distance calculation & filtering (strictly under 10km only)
        results_with_distance = []

        for svc in all_services:
            dist = None
            svc_lat, svc_lng = resolve_service_coords(svc, allow_text_fallback=True)

            if user_lat is not None and user_lng is not None:
                if svc_lat is not None and svc_lng is not None:
                    dist = haversine_distance_km(user_lat, user_lng, svc_lat, svc_lng)
                    allowed_radius = effective_service_radius(svc, requested_radius=radius)
                    if dist is None or dist > allowed_radius:
                        continue
                else:
                    # Cannot verify within 10km, exclude
                    continue

            results_with_distance.append((svc, dist))

        # Sort: by distance if user coords provided and not explicitly sorting by price
        if user_lat is not None and user_lng is not None and not sort_by:
            results_with_distance.sort(key=lambda x: x[1] if x[1] is not None else float('inf'))

        total = len(results_with_distance)
        start = (page - 1) * page_size
        end = start + page_size
        page_results = results_with_distance[start:end]

        # Serialize
        services_data = []
        for svc, dist in page_results:
            data = _serialize_quick_service(request, svc)
            if dist is not None:
                data['distance_km'] = round(dist, 1)
            services_data.append(data)

        availability, _ = check_location_serviceability(
            lat=user_lat,
            lng=user_lng,
            city=city,
            state=state,
            location_text=location_param,
            radius_km=radius,
            category_id=int(category_id) if category_id and str(category_id).isdigit() else None,
        )
        return JsonResponse({
            'status': 'success',
            'total': total,
            'page': page,
            'page_size': page_size,
            'has_more': end < total,
            'city': city or None,
            'state': state or None,
            'radius_km': radius if (user_lat is not None and user_lng is not None) else None,
            'serviceable': availability['serviceable'] if availability else False,
            'availability_status': availability['availability_status'] if availability else 'location_required',
            'availability_label': availability['availability_label'] if availability else 'Select your location',
            'availability_message': availability['message'] if availability else '',
            'availability': availability,
            'services': services_data,
        }, status=200)

    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@csrf_exempt
def service_detail_api(request, service_id):
    """
    API to get a single QuickService detail with images, vendor info, reviews.
    URL: /api/services/<service_id>/
    Method: GET
    """
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

    try:
        from .models import ServiceReview

        svc = QuickService.objects.select_related(
            'vendor', 'vendor__vendor_profile', 'category', 'location'
        ).filter(id=service_id, status='active', approval_status='approved').first()

        if not svc:
            return JsonResponse({'status': 'error', 'message': 'Service not found.'}, status=404)

        data = _serialize_quick_service(request, svc)

        # Attach recent reviews with images
        reviews = ServiceReview.objects.filter(
            quick_service=svc, status='published'
        ).select_related('customer').order_by('-created_at')[:10]

        reviews_data = []
        for r in reviews:
            reviews_data.append({
                'id': r.id,
                'customer_name': r.customer.get_full_name() or r.customer.username,
                'rating': r.rating,
                'title': r.review_title or '',
                'comment': r.comment,
                'image': _build_absolute_image_url(request, r.review_image),
                'created_at': r.created_at.strftime("%Y-%m-%d"),
            })

        # Also include reviews for the vendor across all services
        vendor_reviews = ServiceReview.objects.filter(
            vendor=svc.vendor, status='published'
        ).select_related('customer').order_by('-created_at')[:10]

        vendor_reviews_data = []
        for r in vendor_reviews:
            vendor_reviews_data.append({
                'id': r.id,
                'customer_name': r.customer.get_full_name() or r.customer.username,
                'rating': r.rating,
                'title': r.review_title or '',
                'comment': r.comment,
                'image': _build_absolute_image_url(request, r.review_image),
                'created_at': r.created_at.strftime("%Y-%m-%d"),
            })

        data['service_reviews'] = reviews_data
        data['vendor_reviews'] = vendor_reviews_data
        if any(request.GET.get(k) for k in ('lat', 'latitude', 'lng', 'longitude', 'city', 'location')):
            from .customer_services import check_location_serviceability
            avail, geo_err = check_location_serviceability(
                lat=request.GET.get('lat') or request.GET.get('latitude'),
                lng=request.GET.get('lng') or request.GET.get('longitude'),
                city=request.GET.get('city') or '',
                state=request.GET.get('state') or '',
                location_text=request.GET.get('location') or '',
                radius_km=request.GET.get('radius'),
                service=svc,
            )
            if geo_err:
                return JsonResponse({'status': 'error', 'message': geo_err}, status=400)
            data['availability'] = avail
            data['serviceable'] = avail['serviceable']
            data['availability_status'] = avail['availability_status']

        return JsonResponse({'status': 'success', 'service': data}, status=200)

    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@csrf_exempt
def vendor_public_profile_api(request, vendor_id):
    """
    API to get a vendor's public profile with image, rating, services.
    URL: /api/vendors/<vendor_id>/profile/
    Method: GET
    """
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

    try:
        from .models import ServiceReview
        from django.db.models import Avg, Count

        vendor = User.objects.filter(id=vendor_id, role__in=PROVIDER_ROLES).first()
        if not vendor:
            return JsonResponse({'status': 'error', 'message': 'Vendor not found.'}, status=404)

        profile = getattr(vendor, 'vendor_profile', None)
        kyc = getattr(vendor, 'kyc_document', None)

        vp_img = (profile.image or profile.profile_image) if profile else None
        vendor_image = _build_absolute_image_url(request, vp_img)

        review_stats = ServiceReview.objects.filter(
            vendor=vendor, status='published'
        ).aggregate(avg_rating=Avg('rating'), total_reviews=Count('id'))

        # Vendor's active services
        services = QuickService.objects.filter(
            vendor=vendor, status='active'
        ).select_related('category', 'location')

        services_data = [_serialize_quick_service(request, s, vendor_profile=profile) for s in services]

        return JsonResponse({
            'status': 'success',
            'vendor': {
                'id': vendor.id,
                'name': (profile.company_name if profile and profile.company_name else None) or vendor.get_full_name() or vendor.username,
                'image': vendor_image,
                'profile_image': vendor_image,
                'location': profile.location if profile else '',
                'address': profile.address if profile and profile.address else '',
                'experience': profile.experience if profile else 0,
                'about': profile.about if profile and profile.about else '',
                'vendor_type': profile.vendor_type if profile else 'vendor',
                'rating': float(profile.rating) if profile else 0.0,
                'reviews_count': review_stats['total_reviews'] or 0,
                'avg_rating': round(review_stats['avg_rating'], 1) if review_stats['avg_rating'] else 0.0,
                'is_kyc_verified': kyc.status == 'approved' if kyc else False,
                'registered_date': profile.registered_date.strftime("%Y-%m-%d") if profile else '',
                'services': services_data,
            }
        }, status=200)

    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@csrf_exempt
def categories_with_services_api(request):
    """
    API to fetch active categories along with a count of active services in each.
    URL: /api/categories/with-services/
    Method: GET
    """
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

    try:
        from django.db.models import Count

        categories = Category.objects.filter(
            status='active', service_type__in=['quick_service', 'both']
        ).annotate(
            services_count=Count('quickservice', filter=Q(quickservice__status='active'))
        ).order_by('-services_count', 'name')

        cat_data = []
        for cat in categories:
            img = _build_absolute_image_url(request, cat.image, cat.image_url)
            cat_data.append({
                'id': cat.id,
                'name': cat.name,
                'service_type': cat.service_type,
                'status': cat.status,
                'services_count': cat.services_count,
                'icon_class': cat.icon_class,
                'icon_color': cat.icon_color,
                'image': img,
                'image_url': img,
            })

        return JsonResponse({'status': 'success', 'categories': cat_data}, status=200)

    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@csrf_exempt
def get_categories_api(request):
    '''
    API to fetch all active categories.
    URL: /api/categories/
    Method: GET
    '''
    if request.method == 'GET':
        categories = Category.objects.filter(
            status='active',
            service_type__in=['quick_service', 'both'],
        ).order_by('name')
        cat_data = []
        for c in categories:
            img = _build_absolute_image_url(request, c.image, c.image_url)
            cat_data.append({
                'id': c.id,
                'name': c.name,
                'service_type': c.service_type,
                'status': c.status,
                'icon_class': c.icon_class,
                'icon_color': c.icon_color,
                'image': img,
                'image_url': img,
            })
        return JsonResponse({'status': 'success', 'categories': cat_data}, status=200)
    return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)


@csrf_exempt
def get_subcategories_api(request, category_id):
    """
    API to fetch active subcategories for a given category.
    URL: /api/categories/<category_id>/subcategories/
    Method: GET
    Returns: { status, category: {id, name, image, image_url, icon_class, icon_color, service_type}, subcategories: [{id, name, status, services_count}] }
    """
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

    try:
        from django.db.models import Count
        category = Category.objects.filter(id=category_id, status='active').first()
        if not category:
            return JsonResponse({'status': 'error', 'message': 'Category not found'}, status=404)

        subcat_qs = SubCategory.objects.filter(category=category, status='active')
        gender_filter = request.GET.get('gender', '').strip().lower()
        if gender_filter in ['women', 'men']:
            subcat_qs = subcat_qs.filter(gender=gender_filter)
        subcategories = subcat_qs.annotate(
            services_count=Count('quick_services', filter=Q(quick_services__status='active'))
        ).order_by('name')

        subcat_data = []
        for s in subcategories:
            subcat_data.append({
                'id': s.id,
                'name': s.name,
                'gender': s.gender or 'all',
                'status': s.status,
                'services_count': s.services_count,
            })

        cat_img = _build_absolute_image_url(request, category.image, category.image_url)
        return JsonResponse({
            'status': 'success',
            'category': {
                'id': category.id,
                'name': category.name,
                'service_type': category.service_type,
                'status': category.status,
                'icon_class': category.icon_class,
                'icon_color': category.icon_color,
                'image': cat_img,
                'image_url': cat_img,
            },
            'subcategories': subcat_data,
        }, status=200)

    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@csrf_exempt
def get_all_subcategories_api(request):
    """
    API to fetch all active categories with their subcategories nested.
    URL: /api/categories/subcategories/
    Method: GET
    """
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

    try:
        from django.db.models import Count
        categories = Category.objects.filter(status='active').prefetch_related('subcategories').order_by('name')
        data = []
        for cat in categories:
            subs = cat.subcategories.filter(status='active').annotate(
                services_count=Count('quick_services', filter=Q(quick_services__status='active'))
            ).order_by('name')
            cat_img = _build_absolute_image_url(request, cat.image, cat.image_url)
            data.append({
                'id': cat.id,
                'name': cat.name,
                'service_type': cat.service_type,
                'status': cat.status,
                'icon_class': cat.icon_class,
                'icon_color': cat.icon_color,
                'image': cat_img,
                'image_url': cat_img,
                'subcategories': [{'id': s.id, 'name': s.name, 'services_count': s.services_count} for s in subs],
            })

        return JsonResponse({'status': 'success', 'categories': data}, status=200)

    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)

@csrf_exempt
def get_locations_api(request):
    '''
    API to fetch all active locations (states and cities).
    URL: /api/locations/
    Method: GET
    '''
    if request.method == 'GET':
        locations = Location.objects.filter(status='active').values('id', 'state', 'city')
        return JsonResponse({'status': 'success', 'locations': list(locations)}, status=200)
    return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)



@csrf_exempt
def get_states_api(request):
    '''
    API to fetch all distinct active states.
    URL: /api/states/
    Method: GET
    '''
    if request.method == 'GET':
        states = list(Location.objects.filter(status='active').values('state').distinct())
        return JsonResponse({'status': 'success', 'states': list(states)}, status=200)
    return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

@csrf_exempt
def get_cities_api(request):
    '''
    API to fetch cities, optionally filtered by state.
    URL: /api/cities/?state=Gujarat
    Method: GET
    '''
    if request.method == 'GET':
        state = request.GET.get('state')
        qs = Location.objects.filter(status='active')
        if state:
            qs = qs.filter(state__iexact=state)
        cities = list(qs.values('id', 'city', 'state'))
        return JsonResponse({'status': 'success', 'cities': list(cities)}, status=200)
    return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

@csrf_exempt
def get_vendor_types_api(request):
    '''
    API to fetch all vendor types for dropdown.
    URL: /api/vendor-types/
    Method: GET
    '''
    if request.method == 'GET':
        types = [
            {'id': 'vendor', 'name': 'Vendor'},
            {'id': 'company', 'name': 'Company Vendor'}
        ]
        return JsonResponse({'status': 'success', 'vendor_types': types}, status=200)
    return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)


def _authenticate_api_user(request):
    user, _ = _get_user_from_bearer_token(request)
    return user

@csrf_exempt
def add_customer_address_api(request):
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

    user = _authenticate_api_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Unauthorized'}, status=401)

    data = _parse_api_request(request)

    required = ['title', 'address_line_1', 'city', 'state', 'pincode']
    for req in required:
        if not str(data.get(req, '')).strip():
            return JsonResponse({'status': 'error', 'message': f'{req} is required'}, status=400)

    lat, lat_err = parse_decimal_coord(data.get('latitude'), 'latitude')
    if lat_err:
        return JsonResponse({'status': 'error', 'message': lat_err}, status=400)
    lng, lng_err = parse_decimal_coord(data.get('longitude'), 'longitude')
    if lng_err:
        return JsonResponse({'status': 'error', 'message': lng_err}, status=400)

    has_existing = CustomerAddress.objects.filter(user=user).exists()
    is_default = (str(data.get('is_default', 'false')).lower() == 'true') or (not has_existing)

    if is_default:
        CustomerAddress.objects.filter(user=user).update(is_default=False)

    address = CustomerAddress.objects.create(
        user=user,
        title=str(data['title']).strip(),
        address_line_1=str(data['address_line_1']).strip(),
        address_line_2=str(data.get('address_line_2', '') or '').strip(),
        city=str(data['city']).strip(),
        state=str(data['state']).strip(),
        pincode=str(data['pincode']).strip(),
        latitude=lat,
        longitude=lng,
        is_default=is_default
    )

    return JsonResponse({
        'status': 'success',
        'message': 'Address added',
        'address_id': address.id,
        'address': serialize_address(address),
    }, status=201)

@csrf_exempt
def get_customer_addresses_api(request):
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

    user = _authenticate_api_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Unauthorized'}, status=401)

    addresses = CustomerAddress.objects.filter(user=user)
    return JsonResponse({
        'status': 'success',
        'addresses': [serialize_address(a) for a in addresses],
    })

@csrf_exempt
def delete_customer_address_api(request):
    if request.method not in ('POST', 'DELETE'):
        return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

    user = _authenticate_api_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Unauthorized'}, status=401)

    data = _parse_api_request(request)
    address_id = data.get('address_id') or request.GET.get('address_id')

    if not address_id:
        return JsonResponse({'status': 'error', 'message': 'address_id is required'}, status=400)

    addr = CustomerAddress.objects.filter(id=address_id, user=user).first()
    if not addr:
        return JsonResponse({'status': 'error', 'message': 'Address not found'}, status=404)

    was_default = addr.is_default
    addr.delete()
    if was_default:
        promote_default_address(user)
    return JsonResponse({'status': 'success', 'message': 'Address deleted'})

@csrf_exempt
def update_customer_address_api(request):
    """
    API to update an existing customer address.
    URL: /api/user/address/update/
    Method: POST/PUT/PATCH
    Headers: Authorization: Bearer <token>
    """
    if request.method not in ('POST', 'PUT', 'PATCH'):
        return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

    user = _authenticate_api_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Unauthorized'}, status=401)

    data = _parse_api_request(request)
    address_id = data.get('address_id')

    if not address_id:
        return JsonResponse({'status': 'error', 'message': 'address_id is required'}, status=400)

    addr = CustomerAddress.objects.filter(id=address_id, user=user).first()
    if not addr:
        return JsonResponse({'status': 'error', 'message': 'Address not found'}, status=404)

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

    return JsonResponse({
        'status': 'success',
        'message': 'Address updated',
        'address': serialize_address(addr),
    })

@csrf_exempt
def top_professionals_api(request):
    """
    API to fetch top-rated professionals (vendors) strictly under 10km.
    URL: /api/top-professionals/
    Method: GET
    Params:
      - lat (optional, float) - User latitude
      - lng (optional, float) - User longitude
      - location (optional, string) - User location text/city
      - category (optional, string) - Filter by vendor category
      - limit (optional, integer, default: 10, max: 50)
    """
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

    data = _parse_api_request(request)
    lat = data.get('lat') or request.GET.get('lat')
    lng = data.get('lng') or request.GET.get('lng')
    location = data.get('location') or request.GET.get('location', '').strip()
    category = data.get('category') or request.GET.get('category', '').strip()
    limit = data.get('limit') or request.GET.get('limit', 10)

    try:
        limit = min(int(limit), 50)
    except (ValueError, TypeError):
        limit = 10

    from .views import resolve_coordinates_for_location, haversine_distance_km

    # Resolve user coordinates
    user_lat = float(lat) if lat else None
    user_lng = float(lng) if lng else None
    if (user_lat is None or user_lng is None) and location:
        coords = resolve_coordinates_for_location(location, default_coords=None)
        if coords:
            user_lat, user_lng = coords[0], coords[1]

    queryset = VendorProfile.objects.filter(user__is_active=True).select_related('user').order_by('-rating', '-experience')

    if category:
        queryset = queryset.filter(user__quickservice__category__name__icontains=category).distinct()

    # Geo-distance calculation (strictly under 10km only)
    radius = 10.0
    vendors_with_distance = []

    for vp in queryset:
        v_lat = float(vp.latitude) if vp.latitude else None
        v_lon = float(vp.longitude) if vp.longitude else None

        if (v_lat is None or v_lon is None) and (vp.location or getattr(vp, 'address', None)):
            v_loc_txt = (vp.location or '') + ' ' + (getattr(vp, 'address', '') or '')
            coords = resolve_coordinates_for_location(v_loc_txt, default_coords=None)
            if coords:
                v_lat, v_lon = coords[0], coords[1]

        dist = None
        if user_lat is not None and user_lng is not None:
            if v_lat is not None and v_lon is not None:
                dist = haversine_distance_km(user_lat, user_lng, v_lat, v_lon)
                # Strictly under 10km
                if dist is None or dist > radius:
                    continue
            else:
                # Cannot determine coordinates, exclude
                continue
        elif location:
            # Fallback text match if coordinates not resolved
            loc_lower = location.lower()
            if loc_lower not in (vp.location or '').lower() and loc_lower not in (getattr(vp, 'address', '') or '').lower():
                continue

        vendors_with_distance.append((vp, dist))

    # Sort: by distance first if coordinates available, otherwise rating
    if user_lat is not None and user_lng is not None:
        vendors_with_distance.sort(key=lambda x: (x[1] if x[1] is not None else float('inf'), -(float(x[0].rating or 0))))

    top_vendors = vendors_with_distance[:limit]

    vendors_data = []
    for vp, dist in top_vendors:
        img_field = vp.image or vp.profile_image
        profile_img_url = _build_absolute_image_url(request, img_field) if img_field else ""
        
        # Get quick services for this vendor
        qs_list = QuickService.objects.filter(vendor=vp.user, status='active')
        services_data = []
        for qs in qs_list:
            services_data.append({
                'id': qs.id,
                'title': qs.title,
                'base_price': float(qs.base_price),
                'image': _build_absolute_image_url(request, qs.image, qs.image_url),
            })
            
        # Get published reviews for this vendor
        reviews_list = ServiceReview.objects.filter(vendor=vp.user, status='published').select_related('customer')[:5]
        reviews_data = []
        for r in reviews_list:
            customer_img = ""
            if hasattr(r.customer, 'user_profile') and r.customer.user_profile.profile_image:
                customer_img = _build_absolute_image_url(request, r.customer.user_profile.profile_image)
                
            reviews_data.append({
                'id': r.id,
                'rating': r.rating,
                'title': r.review_title or "",
                'comment': r.comment,
                'customer_name': r.customer.get_full_name() or r.customer.username,
                'customer_image': customer_img,
                'created_at': r.created_at.strftime("%Y-%m-%d"),
            })

        vendors_data.append({
            'vendor_profile_id': vp.id,
            'user_id': vp.user.id,
            'name': vp.user.get_full_name() or vp.company_name or vp.user.username,
            'company_name': vp.company_name or "",
            'location': vp.location or "",
            'experience_years': vp.experience,
            'rating': float(vp.rating) if vp.rating else 0.0,
            'image': profile_img_url,
            'profile_image': profile_img_url,
            'vendor_type': vp.vendor_type,
            'about': vp.about or "",
            'distance_km': round(dist, 1) if dist is not None else None,
            'distance': f"{round(dist, 1)} km" if dist is not None else "Nearby",
            'services': services_data,
            'reviews': reviews_data
        })

    return JsonResponse({
        'status': 'success',
        'count': len(vendors_data),
        'radius_km': radius if (user_lat is not None and user_lng is not None) else None,
        'professionals': vendors_data
    })

# VENDOR PROFILE & EDIT PROFILE APIS (Bearer Token Protected)

def _serialize_vendor_profile_data(user, request=None):
    """
    Serializes comprehensive vendor profile data for profile and auth APIs.
    """
    vp = getattr(user, 'vendor_profile', None)
    if not vp:
        vp, _ = VendorProfile.objects.get_or_create(user=user)

    if not vp.vendor_code:
        vp.vendor_code = f"VEN{vp.id:03d}"
        vp.save(update_fields=['vendor_code'])

    code = vp.vendor_code or f"VEN{vp.id:03d}"
    company_name = vp.company_name or user.get_full_name() or user.username
    name = user.get_full_name() or user.first_name or user.username

    mobile = vp.mobile or ''
    if not mobile:
        try:
            if hasattr(user, 'user_profile') and user.user_profile.phone_number:
                mobile = user.user_profile.phone_number
        except Exception:
            pass

    city = ''
    state = ''
    loc = vp.location or ''
    if ',' in loc:
        parts = [p.strip() for p in loc.split(',', 1)]
        city = parts[0]
        state = parts[1]
    elif loc:
        city = loc

    profile_image_url = ''
    img_field = vp.image or vp.profile_image
    if img_field:
        try:
            profile_image_url = request.build_absolute_uri(img_field.url) if request else img_field.url
        except Exception:
            profile_image_url = img_field.url

    kyc_status = 'not_submitted'
    try:
        if hasattr(user, 'kyc_document'):
            kyc_status = user.kyc_document.status
        else:
            kyc = VendorKYC.objects.filter(vendor=user).first()
            if kyc:
                kyc_status = kyc.status
    except Exception:
        pass

    return {
        'id': code,
        'vendor_id': vp.id,
        'vendor_code': code,
        'user_id': user.id,
        'name': name,
        'company_name': company_name,
        'contact': mobile,
        'mobile': mobile,
        'email': user.email or '',
        'location': vp.location or '',
        'city': city,
        'state': state,
        'address': vp.address or '',
        'vendor_type': vp.vendor_type or 'vendor',
        'experience': vp.experience or 0,
        'dob': str(vp.dob) if vp.dob else '',
        'gender': vp.gender or '',
        'id_proof': vp.id_proof or '',
        'employee_code': vp.employee_code or '',
        'employee_details': vp.employee_details or '',
        'latitude': float(vp.latitude) if vp.latitude else None,
        'longitude': float(vp.longitude) if vp.longitude else None,
        'about': vp.about or '',
        'image': profile_image_url,
        'profile_image': profile_image_url,
        'rating': float(vp.rating) if vp.rating else 0.0,
        'kyc_status': kyc_status,
        'registered_date': vp.registered_date.strftime("%Y-%m-%d %H:%M:%S") if vp.registered_date else '',
        'is_online': vp.is_online,
        'is_service_provider': vp.is_service_provider,
        'is_ecom_vendor': vp.is_ecom_vendor,
        'partner_modes': partner_modes_list(vp),
        'role': user.role
    }


def _handle_vendor_profile_update(request, user, vp):
    """
    Internal helper to process profile update data from either JSON or multipart form.
    """
    data = _parse_api_request(request)

    # 1. Update Name (User first_name & last_name / full name)
    name = (data.get('name') or data.get('full_name') or data.get('first_name') or '').strip()
    if name:
        parts = name.split(' ', 1)
        user.first_name = parts[0]
        user.last_name = parts[1] if len(parts) > 1 else ''

    # 2. Update Email
    email = (data.get('email') or '').strip()
    if email:
        if User.objects.filter(email__iexact=email).exclude(id=user.id).exists():
            return JsonResponse({'status': 'error', 'message': f"Email '{email}' is already in use by another account."}, status=400)
        user.email = email

    # 3. Mobile / Phone number and Vendor Type cannot be changed here
    # Services carry Service Categories separately from the provider profile

    # 4. Update Company Name
    company_name = (data.get('company_name') or '').strip()
    if company_name:
        vp.company_name = company_name

    # 5. Update Location, City & State
    city = (data.get('city') or '').strip()
    state = (data.get('state') or '').strip()
    location = (data.get('location') or '').strip()

    if city and state:
        vp.location = f"{city}, {state}"
    elif location:
        vp.location = location
    elif city:
        vp.location = city
    elif state:
        vp.location = state

    # 6. Update Address
    if 'address' in data:
        vp.address = (data.get('address') or '').strip()

    # 7. Coordinates & Employee Details
    if 'latitude' in data or 'longitude' in data or 'lat' in data or 'lng' in data:
        from .customer_services import parse_geo_pair
        raw_lat = data.get('latitude') if 'latitude' in data else data.get('lat')
        raw_lng = data.get('longitude') if 'longitude' in data else data.get('lng')
        lat_f, lng_f, geo_err = parse_geo_pair(raw_lat, raw_lng)
        if geo_err:
            return JsonResponse({'status': 'error', 'message': geo_err}, status=400)
        vp.latitude = Decimal(str(round(lat_f, 6))) if lat_f is not None else None
        vp.longitude = Decimal(str(round(lng_f, 6))) if lng_f is not None else None
    if 'employee_code' in data:
        vp.employee_code = (data.get('employee_code') or '').strip()
    if 'employee_details' in data:
        vp.employee_details = (data.get('employee_details') or '').strip()

    # 9. Update Experience & Partner Capability Modes
    if any(k in data for k in ('is_service_provider', 'is_ecom_vendor', 'partner_mode', 'vendor_mode', 'account_mode', 'role_option')):
        is_sp, is_ev, mode_err = parse_vendor_modes(data, default_service=vp.is_service_provider, default_ecom=vp.is_ecom_vendor)
        if mode_err:
            return JsonResponse({'status': 'error', 'message': mode_err}, status=400)
        vp.is_service_provider = is_sp
        vp.is_ecom_vendor = is_ev

    if 'experience' in data:
        try:
            vp.experience = int(data.get('experience') or 0)
        except (ValueError, TypeError):
            pass

    # 10. Update DOB (Date of Birth)
    dob_raw = (data.get('dob') or '').strip()
    if dob_raw:
        from datetime import datetime
        parsed_dob = None
        for fmt in ("%d-%m-%Y", "%Y-%m-%d", "%d/%m/%Y"):
            try:
                parsed_dob = datetime.strptime(dob_raw, fmt).date()
                break
            except ValueError:
                pass
        if parsed_dob:
            vp.dob = parsed_dob
        else:
            return JsonResponse({'status': 'error', 'message': "Invalid 'dob' format. Expected dd-mm-yyyy or yyyy-mm-dd."}, status=400)

    # 11. Update Gender
    if 'gender' in data:
        vp.gender = (data.get('gender') or '').strip()

    # 12. Update ID Proof / ID Number
    if 'id_proof' in data:
        vp.id_proof = (data.get('id_proof') or '').strip()

    # 13. Update About / Bio
    if 'about' in data:
        vp.about = (data.get('about') or '').strip()

    # 14. Update Profile Image
    profile_image = request.FILES.get('profile_image') or request.FILES.get('image')
    if profile_image:
        vp.image = profile_image

    # Save changes
    user.save()
    vp.save()
    if profile_image and vp.image:
        VendorProfile.objects.filter(pk=vp.pk).update(profile_image=vp.image.name)
        vp.profile_image.name = vp.image.name

    return JsonResponse({
        'status': 'success',
        'message': 'Vendor profile updated successfully',
        'vendor': _serialize_vendor_profile_data(user, request)
    }, status=200)


@csrf_exempt
def vendor_schedule_api(request):
    """Retrieve or replace the authenticated vendor's weekly schedule."""
    user, err = _get_user_from_bearer_token(request)
    if err:
        return JsonResponse({'status': 'error', 'message': err}, status=401)
    if user.role not in PROVIDER_ROLES and not user.is_superuser:
        return JsonResponse(
            {'status': 'error', 'message': 'Access denied. Only service providers can manage schedules.'},
            status=403,
        )

    profile, _ = VendorProfile.objects.get_or_create(user=user)
    if request.method == 'GET':
        schedule, customized = schedule_for_profile(profile)
        return JsonResponse({
            'status': 'success',
            'customized': customized,
            'using_fallback': not customized,
            'schedule': schedule,
        })

    if request.method != 'POST':
        return JsonResponse(
            {'status': 'error', 'message': 'Method not allowed. Use GET or POST.'},
            status=405,
        )

    data = _parse_api_request(request)
    payload = data.get('schedule', data) if isinstance(data, dict) else data
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except json.JSONDecodeError:
            return JsonResponse({
                'status': 'error',
                'message': 'schedule must contain a valid JSON object.',
            }, status=400)
    elif isinstance(data, dict) and 'schedule' not in data and any(
        f'{day}_active' in data or f'{day}_slots' in data
        for day in ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')
    ):
        # Postman/mobile-friendly multipart format: monday_active=true and
        # monday_slots=[{"start":"09:00",...}], plus JSON list leave fields.
        try:
            days = {}
            for day in ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'):
                active_value = str(data.get(f'{day}_active', 'false')).strip().lower()
                days[day] = {
                    'active': active_value in ('1', 'true', 'yes', 'on'),
                    'slots': json.loads(data.get(f'{day}_slots') or '[]'),
                }
            payload = {
                'slot_duration_minutes': data.get('slot_duration_minutes', 120),
                'days': days,
                'days_off': json.loads(data.get('days_off') or '[]'),
                'unavailable_slots': json.loads(data.get('unavailable_slots') or '[]'),
            }
        except (TypeError, json.JSONDecodeError):
            return JsonResponse({
                'status': 'error',
                'message': 'Slot and leave form-data fields must contain valid JSON arrays.',
            }, status=400)
    try:
        schedule = normalize_schedule(payload)
    except ScheduleValidationError as exc:
        return JsonResponse({'status': 'error', 'message': str(exc)}, status=400)

    profile.working_hours = schedule
    profile.save(update_fields=['working_hours'])
    return JsonResponse({
        'status': 'success',
        'message': 'Working hours and time slots saved successfully.',
        'customized': True,
        'using_fallback': False,
        'schedule': schedule,
    })


def vendor_available_slots_api(request, vendor_id):
    """Return capacity-aware public slots for a vendor and calendar date."""
    if request.method != 'GET':
        return JsonResponse(
            {'status': 'error', 'message': 'Method not allowed. Use GET.'},
            status=405,
        )

    requested_date = (request.GET.get('date') or '').strip()
    if not requested_date:
        return JsonResponse(
            {'status': 'error', 'message': 'date is required in YYYY-MM-DD format.'},
            status=400,
        )

    profile = VendorProfile.objects.select_related('user').filter(user_id=vendor_id).first()
    if not profile:
        # Accept a VendorProfile primary key as a compatibility fallback.
        profile = VendorProfile.objects.select_related('user').filter(pk=vendor_id).first()
    if not profile:
        return JsonResponse({'status': 'error', 'message': 'Vendor not found.'}, status=404)

    try:
        availability = get_slot_availability(profile, requested_date)
    except ScheduleValidationError as exc:
        return JsonResponse({'status': 'error', 'message': str(exc)}, status=400)

    return JsonResponse({
        'status': 'success',
        'vendor_id': profile.user_id,
        'vendor_profile_id': profile.id,
        **availability,
    })


@csrf_exempt
def vendor_profile_api(request):
    """
    API for Vendor Profile Details (GET) and Update (POST/PUT/PATCH)
    URL: /api/vendor/profile/
    Method: GET, POST, PUT, PATCH
    Header: Authorization: Bearer <token>
    """
    user, err = _get_user_from_bearer_token(request)
    if err:
        return JsonResponse({'status': 'error', 'message': err}, status=401)

    if user.role not in PROVIDER_ROLES and not user.is_superuser:
        return JsonResponse({'status': 'error', 'message': "Access denied. Only service providers can access this profile."}, status=403)

    vp, _ = VendorProfile.objects.get_or_create(user=user)

    if request.method == 'GET':
        return JsonResponse({
            'status': 'success',
            'message': 'Vendor profile fetched successfully',
            'vendor': _serialize_vendor_profile_data(user, request)
        }, status=200)

    elif request.method in ['POST', 'PUT', 'PATCH']:
        return _handle_vendor_profile_update(request, user, vp)

    return JsonResponse({'status': 'error', 'message': 'Method not allowed. Use GET to view or POST/PUT to edit.'}, status=405)


@csrf_exempt
def vendor_edit_profile_api(request):
    """
    Dedicated API for Vendor Edit Profile
    URL: /api/vendor/profile/edit/ or /api/vendor/profile/update/
    Method: POST, PUT, PATCH
    Header: Authorization: Bearer <token>
    """
    if request.method not in ['POST', 'PUT', 'PATCH']:
        return JsonResponse({'status': 'error', 'message': 'Method not allowed. Use POST or PUT to edit profile.'}, status=405)

    user, err = _get_user_from_bearer_token(request)
    if err:
        return JsonResponse({'status': 'error', 'message': err}, status=401)

    if user.role not in PROVIDER_ROLES and not user.is_superuser:
        return JsonResponse({'status': 'error', 'message': "Access denied. Only service providers can edit profile."}, status=403)

    vp, _ = VendorProfile.objects.get_or_create(user=user)
    return _handle_vendor_profile_update(request, user, vp)


@csrf_exempt
@require_POST
def vendor_toggle_online_api(request):
    """
    API for Vendor to toggle their online status.
    URL: /api/vendor/toggle-online/
    Method: POST
    Payload: {"is_online": true/false}
    """
    user, err = _get_user_from_bearer_token(request)
    if err:
        return JsonResponse({'status': 'error', 'message': err}, status=401)
        
    if user.role not in PROVIDER_ROLES and not user.is_superuser:
        return JsonResponse({'status': 'error', 'message': 'Only service providers can toggle online status.'}, status=403)
        
    data = _parse_api_request(request)
    is_online = data.get('is_online')
    if is_online is None:
        return JsonResponse({'status': 'error', 'message': 'is_online parameter is required.'}, status=400)
        
    vp, _ = VendorProfile.objects.get_or_create(user=user)
    
    # Handle both boolean and string versions of true/false
    if isinstance(is_online, str):
        is_online = is_online.lower() in ('true', '1', 'yes')
    else:
        is_online = bool(is_online)
        
    vp.is_online = is_online
    vp.save(update_fields=['is_online'])
    
    return JsonResponse({
        'status': 'success',
        'is_online': vp.is_online,
        'message': 'Status updated successfully'
    })


# 10. SERVICE PROVIDER DASHBOARD & BOOKINGS APIS (Dynamic Mobile App Integration)

from .models import QuickService, PayoutRequest, VendorKYC, VendorProfile


def _format_time_ago(dt):
    if not dt:
        return ""
    try:
        from django.utils.timesince import timesince
        ts = timesince(dt).split(',')[0].strip()
        return f"{ts} ago"
    except Exception:
        return ""


CATEGORY_IMAGE_MAP = {
    'Electrical': 'https://images.unsplash.com/photo-1621905251189-08b45d6a269e?w=600&auto=format&fit=crop&q=80',
    'Plumbing': 'https://images.unsplash.com/photo-1585704032915-c3400ca199e7?w=600&auto=format&fit=crop&q=80',
    'AC & Appliance': 'https://images.unsplash.com/photo-1585771724684-38269d6639fd?w=600&auto=format&fit=crop&q=80',
    'Cleaning': 'https://images.unsplash.com/photo-1581578731548-c64695cc6952?w=600&auto=format&fit=crop&q=80',
    'Painting': 'https://images.unsplash.com/photo-1562259949-e8e7689d7828?w=600&auto=format&fit=crop&q=80',
    'Carpentry': 'https://images.unsplash.com/photo-1504148455328-c376907d081c?w=600&auto=format&fit=crop&q=80',
    'Pest Control': 'https://images.unsplash.com/photo-1632788320490-67d739818828?w=600&auto=format&fit=crop&q=80',
    'Home Renovation': 'https://images.unsplash.com/photo-1503387762-592deb58ef4e?w=600&auto=format&fit=crop&q=80',
    'Beauty': 'https://images.unsplash.com/photo-1560066984-138dadb4c035?w=600&auto=format&fit=crop&q=80',
    'Default': 'https://images.unsplash.com/photo-1581092918056-0c4c3acd3789?w=600&auto=format&fit=crop&q=80',
}

def _resolve_category_name(category=None, title=''):
    if category and hasattr(category, 'name') and category.name:
        return category.name
    t = (title or '').lower()
    if any(k in t for k in ['beauty', 'salon', 'spa', 'facial', 'haircut', 'waxing', 'massage', 'makeup', 'parlour', 'grooming', 'pedicure', 'manicure']):
        return 'Beauty'
    if any(k in t for k in ['electr', 'wire', 'switch', 'light', 'fan', 'mcb', 'fuse', 'inverter']):
        return 'Electrical'
    if any(k in t for k in ['plumb', 'pipe', 'tap', 'leak', 'drain', 'flush', 'water tank', 'geyser', 'sink']):
        return 'Plumbing'
    if any(k in t for k in ['ac', 'air condition', 'refrigerator', 'washing machine', 'appliance', 'cooling']):
        return 'AC & Appliance'
    if any(k in t for k in ['clean', 'sofa', 'carpet', 'deep clean', 'disinfect', 'scrub']):
        return 'Cleaning'
    if any(k in t for k in ['paint', 'waterproof', 'coating', 'putty', 'sealing', 'texture']):
        return 'Painting'
    if any(k in t for k in ['carpent', 'wood', 'furniture', 'wardrobe', 'door', 'lock', 'cabinet']):
        return 'Carpentry'
    if any(k in t for k in ['pest', 'termite', 'cockroach', 'bug']):
        return 'Pest Control'
    if any(k in t for k in ['renovat', 'construct', 'tile', 'masonry', 'civil', 'interior']):
        return 'Home Renovation'
    return 'General Service'

def _get_category_or_service_image(category_name='', title='', image_field=None, image_url_str='', request=None):
    if image_field and hasattr(image_field, 'url') and image_field.name:
        try:
            return request.build_absolute_uri(image_field.url) if request else image_field.url
        except Exception:
            return image_field.url
    if image_url_str and image_url_str.strip():
        url = image_url_str.strip()
        if url.startswith('http'):
            return url
        try:
            return request.build_absolute_uri(url) if request else url
        except Exception:
            return url

    cat = category_name or _resolve_category_name(title=title)
    cat_lower = cat.lower()
    for k, v in CATEGORY_IMAGE_MAP.items():
        if k.lower() in cat_lower or cat_lower in k.lower():
            return v
    return CATEGORY_IMAGE_MAP['Default']


def _serialize_quick_service_summary(qs, vendor_user=None, request=None):
    category_name = _resolve_category_name(qs.category, qs.title)
    base_price = float(qs.base_price) if qs.base_price else 0.0
    locality = qs.locality or ""
    city = qs.location.city if qs.location else ""
    loc_display = locality or city or "Nearby"
    if locality and city and locality.lower() != city.lower():
        loc_display = f"{locality}, {city}"

    image_url = _get_category_or_service_image(
        category_name,
        title=qs.title,
        image_field=qs.image,
        image_url_str=qs.image_url,
        request=request
    )

    gallery_imgs = [image_url] if image_url else []
    for gi in qs.gallery_images.all():
        if gi.image:
            g_url = _build_absolute_image_url(request, gi.image)
            if g_url and g_url not in gallery_imgs:
                gallery_imgs.append(g_url)

    return {
        'id': qs.id,
        'service_code': f"QS{qs.id:04d}",
        'title': qs.title,
        'category': category_name,
        'description': qs.description or "",
        'budget': base_price,
        'budget_formatted': f"â‚¹{int(base_price):,}" if base_price >= 1000 else f"â‚¹{base_price:.0f}",
        'location': loc_display,
        'distance': f"{qs.service_radius_km:.1f} km",
        'time_posted': _format_time_ago(qs.created_at),
        'created_at': qs.created_at.strftime("%Y-%m-%d %H:%M:%S"),
        'urgent': True,
        'image_url': image_url,
        'images': gallery_imgs,
        'status': qs.status
    }


@csrf_exempt
def vendor_dashboard_api(request):
    """
    API for Full Vendor Dashboard (Dynamic Data Matching Web Dashboard)
    URL: /api/vendor/dashboard/
    Method: GET
    Header: Authorization: Bearer <token>
    """
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed. Use GET.'}, status=405)

    user, err = _get_user_from_bearer_token(request)
    if err:
        return JsonResponse({'status': 'error', 'message': err}, status=401)

    if user.role not in PROVIDER_ROLES and not user.is_superuser:
        return JsonResponse({'status': 'error', 'message': "Access denied. Only service providers can access this dashboard."}, status=403)

    try:
        from .wallet_services import get_or_create_wallet
        from .models import PayoutRequest, QuickService, VendorKYC, VendorProfile
        from django.db.models import Sum

        vp = getattr(user, 'vendor_profile', None)
        if not vp:
            vp, _ = VendorProfile.objects.get_or_create(user=user)

        wallet = get_or_create_wallet(user)
        kyc = VendorKYC.objects.filter(vendor=user).first()
        kyc_status = kyc.status if kyc else 'not_submitted'
        pending_payouts_sum = PayoutRequest.objects.filter(vendor=user, status='pending').aggregate(total=Sum('amount'))['total'] or 0

        active_qs_qs = QuickService.objects.filter(
            vendor=user,
            status__in=['active', 'paused'],
        ).select_related('category', 'location').order_by('-created_at')
        qs_list = [_serialize_quick_service_summary(q, vendor_user=user, request=request) for q in active_qs_qs[:12]]

        vendor_data = _serialize_vendor_profile_data(user, request)

        my_services_count = QuickService.objects.filter(vendor=user).count()
        vendor_bookings_qs = ServiceBooking.objects.filter(vendor=user).select_related('customer', 'quick_service').order_by('-created_at')
        pending_bookings_count = vendor_bookings_qs.filter(status__in=['pending', 'assigned']).count()
        active_bookings_count = vendor_bookings_qs.filter(status__in=['accepted', 'heading', 'in_progress']).count()
        completed_bookings_count = vendor_bookings_qs.filter(status='completed').count()
        total_bookings_count = vendor_bookings_qs.count()

        next_booking_obj = vendor_bookings_qs.filter(
            status__in=['assigned', 'accepted', 'heading', 'in_progress']
        ).order_by('scheduled_date', '-created_at').first()
        next_booking = None
        if next_booking_obj:
            unlocked = booking_contact_unlocked(next_booking_obj)
            next_booking = {
                'booking_id': next_booking_obj.id,
                'booking_code': next_booking_obj.booking_number,
                'title': next_booking_obj.quick_service.title if next_booking_obj.quick_service else (next_booking_obj.package_name or 'Home Service'),
                'amount_formatted': f"₹{float(next_booking_obj.total_amount):,.2f}",
                'customer_name': (next_booking_obj.customer.get_full_name() or next_booking_obj.customer.username) if unlocked else 'Customer',
                'location': next_booking_obj.service_address if unlocked else 'Revealed upon acceptance',
                'scheduled_date': str(next_booking_obj.scheduled_date) if next_booking_obj.scheduled_date else '',
                'time_slot': next_booking_obj.time_slot or '',
                'status': next_booking_obj.status,
            }

        recent_bookings_data = []
        for b in vendor_bookings_qs[:10]:
            unlocked = booking_contact_unlocked(b)
            cust_phone = ''
            if unlocked:
                if hasattr(b.customer, 'user_profile') and b.customer.user_profile:
                    cust_phone = b.customer.user_profile.phone_number or ''
                if not cust_phone and hasattr(b.customer, 'phone_number'):
                    cust_phone = b.customer.phone_number or ''

            recent_bookings_data.append({
                'id': b.id,
                'booking_code': f"BK-{b.id:04d}",
                'service_title': b.quick_service.title if b.quick_service else (b.package_name or 'Home Service'),
                'customer_name': (b.customer.get_full_name() or b.customer.username) if unlocked else 'Customer',
                'customer_phone': cust_phone,
                'service_address': b.service_address if unlocked else '',
                'package_name': b.package_name,
                'total_amount': float(b.total_amount),
                'scheduled_date': str(b.scheduled_date),
                'scheduled_time': str(b.scheduled_time) if b.scheduled_time else '',
                'status': b.status,
                'created_at': b.created_at.strftime('%Y-%m-%d %H:%M:%S')
            })

        response_data = {
            'status': 'success',
            'vendor': vendor_data,
            'kyc': {
                'status': kyc_status,
                'is_verified': kyc_status == 'approved',
                'admin_notes': kyc.admin_notes if (kyc and kyc.admin_notes) else '',
                'id_type': kyc.get_id_type_display() if kyc else '',
                'id_number': kyc.id_number if kyc else ''
            },
            'wallet': {
                'available_balance': float(wallet.available_balance),
                'available_balance_formatted': f"₹{wallet.available_balance:,.2f}",
                'total_earned': float(wallet.total_earned),
                'total_earned_formatted': f"₹{wallet.total_earned:,.2f}",
                'total_withdrawn': float(wallet.total_withdrawn),
                'total_withdrawn_formatted': f"₹{wallet.total_withdrawn:,.2f}",
                'pending_payouts': float(pending_payouts_sum),
                'pending_payouts_formatted': f"₹{pending_payouts_sum:,.2f}"
            },
            'stats': {
                'my_services_count': my_services_count,
                'pending_bookings_count': pending_bookings_count,
                'active_bookings_count': active_bookings_count,
                'completed_bookings_count': completed_bookings_count,
                'total_bookings_count': total_bookings_count,
                'bookings_count': total_bookings_count,
                'rating': float(vp.rating) if vp.rating else 4.9
            },
            'next_booking': next_booking,
            'quick_services': qs_list,
            'bookings': recent_bookings_data
        }
        return JsonResponse(response_data, status=200)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)






@csrf_exempt
def vendor_services_api(request, service_id=None):
    """
    API for Vendor Services (Catalog)
    URL: /api/vendor/services/ and /api/vendor/services/<int:service_id>/
    Methods:
      - GET (list): public without login (returns active services; when Authorization: Bearer <token>
        is provided, returns that vendor's services)
      - GET (detail): requires Authorization: Bearer <token>
      - POST: create service OR action (edit_service, toggle_status, delete_service) [Auth required]
      - PUT / PATCH: edit service [Auth required]
      - DELETE: delete service [Auth required]
    """
    is_public_list = (request.method == 'GET' and service_id is None)
    user = None
    if is_public_list:
        has_token = bool(
            request.headers.get('Authorization')
            or request.META.get('HTTP_AUTHORIZATION')
            or request.GET.get('token')
        )
        if has_token:
            user, err = _get_user_from_bearer_token(request)
            if err:
                return JsonResponse({'status': 'error', 'message': err}, status=401)
    else:
        user, err = _get_user_from_bearer_token(request)
        if err:
            return JsonResponse({'status': 'error', 'message': err}, status=401)
    
    gs = GlobalSettings.objects.first()
    platform_config = {
        'commission_percent': gs.get_qs_commission_percent() if gs else 10.0,
        'cgst_percent': gs.get_qs_cgst_percent() if gs else 9.0,
        'sgst_percent': gs.get_qs_sgst_percent() if gs else 9.0,
        'flat_fee': gs.get_qs_flat_fee() if gs else 0.0,
        'tax_mode': gs.get_qs_tax_mode() if gs else 'commission_only',
    }

    def serialize_service(s):
        cat_name = _resolve_category_name(s.category, s.title)
        img_url = _get_category_or_service_image(cat_name, title=s.title, image_field=s.image, image_url_str=s.image_url, request=request)
        pkgs = s.service_packages or []
        v_payout = float(s.base_price)
        if pkgs and isinstance(pkgs, list) and len(pkgs) > 0 and isinstance(pkgs[0], dict):
            v_payout = float(pkgs[0].get('vendor_payout', s.base_price))

        return {
            'id': s.id,
            'title': s.title,
            'description': s.description or '',
            'category': cat_name,
            'category_id': s.category.id if s.category else None,
            'subcategory': s.subcategory.name if s.subcategory else (s.tags or ''),
            'subcategory_id': s.subcategory.id if s.subcategory else None,
            'gender': getattr(s, 'gender', 'all') or 'all',
            'delivery_mode': getattr(s, 'delivery_mode', 'both') or 'both',
            'duration': getattr(s, 'duration', '') or '45 mins',
            'brand_name': getattr(s, 'brand_name', '') or '',
            'is_mono_pack': bool(getattr(s, 'is_mono_pack', False)),
            'parlour_name': getattr(s, 'parlour_name', '') or '',
            'base_price': str(s.base_price),
            'vendor_payout': str(v_payout),
            'service_packages': pkgs,
            'inclusions': s.inclusions or [],
            'exclusions': s.exclusions or [],
            'tags': s.tags or '',
            'status': s.status,
            'approval_status': getattr(s, 'approval_status', 'approved'),
            'rejection_reason': getattr(s, 'rejection_reason', '') or '',
            'reviewed_at': s.reviewed_at.strftime('%Y-%m-%d %H:%M') if getattr(s, 'reviewed_at', None) else None,
            'locality': s.locality or '',
            'latitude': float(s.latitude) if s.latitude is not None else None,
            'longitude': float(s.longitude) if s.longitude is not None else None,
            'service_radius_km': float(s.service_radius_km) if s.service_radius_km else 10.0,
            'image_url': img_url,
            'images': [u for u in ([img_url] + [_build_absolute_image_url(request, gi.image) for gi in s.gallery_images.all() if gi.image]) if u],
            'created_at': s.created_at.isoformat()
        }

    # 1. GET Method
    if request.method == 'GET':
        if service_id:
            s = QuickService.objects.filter(id=service_id, vendor=user).select_related('category', 'subcategory').first()
            if not s:
                return JsonResponse({'status': 'error', 'message': 'Service not found.'}, status=404)
            return JsonResponse({'status': 'success', 'service': serialize_service(s), 'platform_config': platform_config}, status=200)

        if user is not None:
            services = QuickService.objects.filter(vendor=user).select_related('category', 'subcategory').order_by('-created_at')
        else:
            services = QuickService.objects.filter(status='active', approval_status='approved').select_related('category', 'subcategory').order_by('-created_at')
            vendor_id_q = request.GET.get('vendor_id')
            if vendor_id_q and str(vendor_id_q).isdigit():
                services = services.filter(vendor_id=int(vendor_id_q))
        return JsonResponse({
            'status': 'success',
            'services': [serialize_service(s) for s in services],
            'platform_config': platform_config
        }, status=200)

    # 2. DELETE Method
    if request.method == 'DELETE':
        target_id = service_id or request.GET.get('service_id')
        if not target_id:
            data = _parse_api_request(request)
            target_id = data.get('service_id') or data.get('id')
        if not target_id:
            return JsonResponse({'status': 'error', 'message': 'service_id is required.'}, status=400)
        
        srv = QuickService.objects.filter(id=target_id, vendor=user).first()
        if not srv:
            return JsonResponse({'status': 'error', 'message': 'Service not found.'}, status=404)
        srv.delete()
        return JsonResponse({'status': 'success', 'message': 'Service deleted successfully.'}, status=200)

    # 3. POST / PUT / PATCH Methods
    if request.method in ['POST', 'PUT', 'PATCH']:
        data = _parse_api_request(request)
        action = data.get('action', '').strip().lower()

        # Handle Action: delete_service
        if action in ['delete_service', 'delete']:
            target_id = service_id or data.get('service_id') or data.get('id')
            if not target_id:
                return JsonResponse({'status': 'error', 'message': 'service_id is required.'}, status=400)
            srv = QuickService.objects.filter(id=target_id, vendor=user).first()
            if not srv:
                return JsonResponse({'status': 'error', 'message': 'Service not found.'}, status=404)
            srv.delete()
            return JsonResponse({'status': 'success', 'message': 'Service deleted successfully.'}, status=200)

        # Handle Action: toggle_status
        if action in ['toggle_status', 'status', 'update_status']:
            target_id = service_id or data.get('service_id') or data.get('id')
            new_status = data.get('status', '').strip().lower()
            if not target_id:
                return JsonResponse({'status': 'error', 'message': 'service_id is required.'}, status=400)
            if new_status not in ['active', 'paused', 'draft']:
                return JsonResponse({'status': 'error', 'message': 'Invalid status. Choose active, paused, or draft.'}, status=400)
            
            srv = QuickService.objects.filter(id=target_id, vendor=user).first()
            if not srv:
                return JsonResponse({'status': 'error', 'message': 'Service not found.'}, status=404)
            srv.status = new_status
            srv.save(update_fields=['status'])
            return JsonResponse({
                'status': 'success',
                'message': f"Service '{srv.title}' status updated to {new_status}.",
                'service_id': srv.id,
                'new_status': srv.status
            }, status=200)

        # Helper to parse packages safely from multipart or JSON
        def parse_form_packages(default_price=0.0, default_duration='45 mins'):
            raw_pkgs = data.get('packages') or data.get('service_packages') or data.get('packages_json')
            if isinstance(raw_pkgs, str) and raw_pkgs.strip():
                try:
                    parsed = json.loads(raw_pkgs)
                    if isinstance(parsed, list):
                        raw_pkgs = parsed
                except Exception:
                    pass

            pkgs = []
            if isinstance(raw_pkgs, list):
                for p in raw_pkgs:
                    if isinstance(p, dict) and p.get('name'):
                        p_raw = p.get('price') or p.get('vendor_payout', default_price)
                        try: p_raw = float(p_raw)
                        except (ValueError, TypeError): p_raw = default_price
                        calc = gs.calculate_qs_customer_price(p_raw) if gs else {'customer_price': round(p_raw), 'vendor_payout': raw_p, 'commission': 0, 'total_tax': 0}
                        pkgs.append({
                            'name': str(p.get('name', 'Package')).strip(),
                            'price': calc['customer_price'],
                            'vendor_payout': calc['vendor_payout'],
                            'commission': calc.get('commission', 0),
                            'tax': calc.get('total_tax', 0),
                            'duration': str(p.get('duration', default_duration)).strip() or default_duration,
                            'desc': str(p.get('desc', p.get('description', ''))).strip()
                        })
                if pkgs:
                    return pkgs

            # Check if multipart form-data array fields exist (e.g. package_name[] or package_name)
            if hasattr(request, 'POST'):
                pkg_names = request.POST.getlist('package_name[]') or request.POST.getlist('package_name') or request.POST.getlist('packages_name[]') or request.POST.getlist('packages_name')
                pkg_prices = request.POST.getlist('package_price[]') or request.POST.getlist('package_price') or request.POST.getlist('packages_price[]') or request.POST.getlist('packages_price')
                pkg_durations = request.POST.getlist('package_duration[]') or request.POST.getlist('package_duration') or request.POST.getlist('packages_duration[]') or request.POST.getlist('packages_duration')
                pkg_descs = request.POST.getlist('package_desc[]') or request.POST.getlist('package_desc') or request.POST.getlist('package_description[]') or request.POST.getlist('package_description')

                if pkg_names:
                    for i, name in enumerate(pkg_names):
                        if not name.strip():
                            continue
                        try: p_raw = float(pkg_prices[i]) if i < len(pkg_prices) else default_price
                        except (ValueError, TypeError): p_raw = default_price
                        calc = gs.calculate_qs_customer_price(p_raw) if gs else {'customer_price': round(p_raw), 'vendor_payout': raw_p, 'commission': 0, 'total_tax': 0}
                        d_val = pkg_descs[i].strip() if i < len(pkg_descs) else ''
                        dur_val = pkg_durations[i].strip() if i < len(pkg_durations) and pkg_durations[i].strip() else default_duration
                        pkgs.append({
                            'name': name.strip(),
                            'price': calc['customer_price'],
                            'vendor_payout': calc['vendor_payout'],
                            'commission': calc.get('commission', 0),
                            'tax': calc.get('total_tax', 0),
                            'duration': dur_val,
                            'desc': d_val
                        })
                    if pkgs:
                        return pkgs

            return []

        # Helper to parse list fields (inclusions / exclusions) safely from multipart or JSON
        def parse_form_list(field_name):
            if hasattr(request, 'POST'):
                raw_list = request.POST.getlist(f"{field_name}[]") or request.POST.getlist(field_name)
                if len(raw_list) > 1 or (len(raw_list) == 1 and not raw_list[0].startswith('[')):
                    cleaned = []
                    for item in raw_list:
                        if ',' in item:
                            cleaned.extend([x.strip() for x in item.split(',') if x.strip()])
                        elif item.strip():
                            cleaned.append(item.strip())
                    if cleaned:
                        return cleaned

            val = data.get(field_name) or data.get(f"{field_name}[]") or data.get(f"{field_name}_json")
            if isinstance(val, str) and val.strip():
                try:
                    parsed = json.loads(val)
                    if isinstance(parsed, list):
                        return [str(x).strip() for x in parsed if str(x).strip()]
                except Exception:
                    pass
                if ',' in val:
                    return [x.strip() for x in val.split(',') if x.strip()]
                return [val.strip()]
            elif isinstance(val, list):
                return [str(x).strip() for x in val if str(x).strip()]

            return []

        # Determine if this is an Edit or Create
        is_edit = (request.method in ['PUT', 'PATCH']) or (action in ['edit_service', 'edit', 'update']) or (service_id is not None) or (data.get('service_id') and str(data.get('service_id')).isdigit())
        edit_id = service_id or data.get('service_id') or data.get('id')

        if is_edit and edit_id:
            qs_obj = QuickService.objects.filter(id=edit_id, vendor=user).first()
            if not qs_obj:
                return JsonResponse({'status': 'error', 'message': 'Service not found or unauthorized.'}, status=404)
            
            title = data.get('title', qs_obj.title).strip()
            if not title:
                title = qs_obj.title
            
            category_id = data.get('category_id') or data.get('category')
            if category_id:
                try:
                    qs_obj.category = Category.objects.get(id=category_id)
                except Category.DoesNotExist:
                    try:
                        qs_obj.category = Category.objects.filter(name__iexact=str(category_id).strip()).first()
                    except Exception:
                        pass

            subcategory_id = data.get('subcategory_id') or data.get('subcategory')
            if subcategory_id:
                try:
                    qs_obj.subcategory = SubCategory.objects.get(id=subcategory_id)
                except (SubCategory.DoesNotExist, ValueError):
                    try:
                        qs_obj.subcategory = SubCategory.objects.filter(name__iexact=str(subcategory_id).strip()).first()
                    except Exception:
                        pass

            if 'tags' in data:
                qs_obj.tags = data.get('tags', '').strip()
            
            new_status = data.get('status', qs_obj.status).strip().lower()
            if new_status in ['active', 'paused', 'draft']:
                qs_obj.status = new_status
            
            if 'description' in data:
                qs_obj.description = data.get('description', '').strip()
            if 'locality' in data:
                qs_obj.locality = data.get('locality', '').strip()
            if 'latitude' in data or 'longitude' in data or 'lat' in data or 'lng' in data:
                from .customer_services import parse_geo_pair
                raw_lat = data.get('latitude') if 'latitude' in data else data.get('lat')
                raw_lng = data.get('longitude') if 'longitude' in data else data.get('lng')
                lat_f, lng_f, geo_err = parse_geo_pair(raw_lat, raw_lng)
                if geo_err:
                    return JsonResponse({'status': 'error', 'message': geo_err}, status=400)
                qs_obj.latitude = Decimal(str(round(lat_f, 6))) if lat_f is not None else None
                qs_obj.longitude = Decimal(str(round(lng_f, 6))) if lng_f is not None else None
            if 'service_radius_km' in data:
                try:
                    qs_obj.service_radius_km = min(max(0.5, float(data.get('service_radius_km'))), 10.0)
                except (ValueError, TypeError):
                    pass

            if 'gender' in data:
                g_val = str(data.get('gender', 'all')).strip().lower()
                qs_obj.gender = g_val if g_val in ['women', 'men', 'all'] else 'all'

            if 'delivery_mode' in data:
                dm_val = str(data.get('delivery_mode', 'both')).strip().lower()
                qs_obj.delivery_mode = dm_val if dm_val in ['home', 'parlour', 'both'] else 'both'

            if 'duration' in data:
                qs_obj.duration = str(data.get('duration', '')).strip() or '45 mins'

            if 'brand_name' in data:
                qs_obj.brand_name = str(data.get('brand_name', '')).strip() or None

            if 'is_mono_pack' in data:
                raw_mono = data.get('is_mono_pack')
                if isinstance(raw_mono, bool):
                    qs_obj.is_mono_pack = raw_mono
                elif isinstance(raw_mono, (int, str)):
                    qs_obj.is_mono_pack = str(raw_mono).lower() in ['true', '1', 'yes']
                else:
                    qs_obj.is_mono_pack = False

            if 'parlour_name' in data:
                qs_obj.parlour_name = str(data.get('parlour_name', '')).strip() or None

            # Packages (parsed from JSON, array fields, or fallback)
            updated_packages = parse_form_packages(default_price=float(qs_obj.base_price), default_duration=qs_obj.duration or '45 mins')
            if updated_packages:
                qs_obj.service_packages = updated_packages
                qs_obj.base_price = min(p['price'] for p in updated_packages)

            # Inclusions / Exclusions
            inc_edit = parse_form_list('inclusions')
            if inc_edit:
                qs_obj.inclusions = inc_edit
            exc_edit = parse_form_list('exclusions')
            if exc_edit:
                qs_obj.exclusions = exc_edit

            # Image (from multipart upload or preset URL)
            img_file = request.FILES.get('image') or request.FILES.get('cover_image') or request.FILES.get('file')
            gal_files = (
                request.FILES.getlist('images')
                or request.FILES.getlist('images[]')
                or request.FILES.getlist('gallery_images')
                or request.FILES.getlist('gallery_images[]')
            )
            if img_file:
                qs_obj.image = img_file
            elif not qs_obj.image and gal_files:
                qs_obj.image = gal_files[0]
                gal_files = gal_files[1:]
            image_preset = data.get('image_preset') or data.get('image_url')
            if image_preset:
                qs_obj.image_url = image_preset

            qs_obj.title = title
            qs_obj.status = 'pending_approval'
            qs_obj.approval_status = 'pending'
            qs_obj.rejection_reason = ''
            qs_obj.save()

            from .models import QuickServiceImage
            remove_ids = data.get('remove_gallery_ids')
            if hasattr(request, 'POST') and request.POST.getlist('remove_gallery_ids'):
                remove_ids = request.POST.getlist('remove_gallery_ids')
            if isinstance(remove_ids, list):
                clean_ids = [int(x) for x in remove_ids if str(x).isdigit()]
                if clean_ids:
                    qs_obj.gallery_images.filter(id__in=clean_ids).delete()
            if gal_files:
                next_order = qs_obj.gallery_images.count()
                for offset, gf in enumerate(gal_files):
                    QuickServiceImage.objects.create(service=qs_obj, image=gf, order=next_order + offset)

            return JsonResponse({
                'status': 'success',
                'message': 'Service updated and submitted for admin approval.',
                'service': serialize_service(qs_obj)
            }, status=200)

        # Otherwise CREATE NEW SERVICE
        try:
            title = data.get('title', '').strip()
            if not title:
                return JsonResponse({'status': 'error', 'message': 'Title is required.'}, status=400)
            
            price_val = data.get('price') or data.get('base_price', 0.0)
            try:
                base_price = float(price_val)
            except (ValueError, TypeError):
                base_price = 0.0

            category_id = data.get('category_id') or data.get('category')
            category = None
            if category_id:
                try:
                    category = Category.objects.get(id=category_id)
                except Category.DoesNotExist:
                    try:
                        category = Category.objects.filter(name__iexact=str(category_id).strip()).first()
                    except Exception:
                        pass

            subcategory_id = data.get('subcategory_id') or data.get('subcategory')
            subcategory = None
            if subcategory_id:
                try:
                    subcategory = SubCategory.objects.get(id=subcategory_id)
                except (SubCategory.DoesNotExist, ValueError):
                    try:
                        subcategory = SubCategory.objects.filter(name__iexact=str(subcategory_id).strip()).first()
                    except Exception:
                        pass

            # Target Audience, Delivery Mode & Specifications
            gender_val = str(data.get('gender', 'all')).strip().lower()
            if gender_val not in ['women', 'men', 'all']:
                gender_val = 'all'

            delivery_mode_val = str(data.get('delivery_mode', 'both')).strip().lower()
            if delivery_mode_val not in ['home', 'parlour', 'both']:
                delivery_mode_val = 'both'

            duration_val = str(data.get('duration', '45 mins')).strip() or '45 mins'
            brand_name_val = str(data.get('brand_name', '')).strip() or None
            parlour_name_val = str(data.get('parlour_name', '')).strip() or None

            raw_mono = data.get('is_mono_pack')
            if isinstance(raw_mono, bool):
                is_mono_pack_val = raw_mono
            elif isinstance(raw_mono, (int, str)):
                is_mono_pack_val = str(raw_mono).lower() in ['true', '1', 'yes']
            else:
                is_mono_pack_val = False

            # Parse Packages (from JSON string, multipart arrays, or default)
            updated_packages = parse_form_packages(default_price=base_price, default_duration=duration_val)
            if not updated_packages:
                calc = gs.calculate_qs_customer_price(base_price) if gs else {'customer_price': round(base_price), 'vendor_payout': base_price, 'commission': 0, 'total_tax': 0}
                updated_packages = [{
                    'name': 'Standard Service',
                    'price': calc['customer_price'],
                    'vendor_payout': calc['vendor_payout'],
                    'commission': calc.get('commission', 0),
                    'tax': calc.get('total_tax', 0),
                    'duration': duration_val,
                    'desc': data.get('description', '')
                }]

            # Parse Inclusions & Exclusions (from multipart arrays, comma strings, or JSON)
            inclusions = parse_form_list('inclusions')
            exclusions = parse_form_list('exclusions')

            final_customer_price = min(p['price'] for p in updated_packages)
            status_val = data.get('status', 'active').strip().lower()
            if status_val not in ['active', 'paused', 'draft']:
                status_val = 'active'
            
            radius_val = 10.0
            try:
                if data.get('service_radius_km'):
                    radius_val = min(max(0.5, float(data.get('service_radius_km'))), 10.0)
            except (ValueError, TypeError):
                radius_val = 10.0

            from .customer_services import parse_geo_pair
            raw_lat = data.get('latitude') if 'latitude' in data else data.get('lat')
            raw_lng = data.get('longitude') if 'longitude' in data else data.get('lng')
            svc_lat_f, svc_lng_f, geo_err = parse_geo_pair(raw_lat, raw_lng)
            if geo_err:
                return JsonResponse({'status': 'error', 'message': geo_err}, status=400)
            if svc_lat_f is None and svc_lng_f is None:
                vp_geo = getattr(user, 'vendor_profile', None)
                if vp_geo and vp_geo.latitude is not None and vp_geo.longitude is not None:
                    svc_lat_f, svc_lng_f = float(vp_geo.latitude), float(vp_geo.longitude)

            image_url_val = data.get('image_preset') or data.get('image_url') or None

            qs = QuickService.objects.create(
                vendor=user,
                title=title,
                category=category,
                subcategory=subcategory,
                tags=data.get('tags', '').strip() or None,
                gender=gender_val,
                delivery_mode=delivery_mode_val,
                duration=duration_val,
                brand_name=brand_name_val,
                is_mono_pack=is_mono_pack_val,
                parlour_name=parlour_name_val,
                base_price=final_customer_price,
                description=data.get('description', ''),
                locality=data.get('locality', '').strip(),
                latitude=Decimal(str(round(svc_lat_f, 6))) if svc_lat_f is not None else None,
                longitude=Decimal(str(round(svc_lng_f, 6))) if svc_lng_f is not None else None,
                service_radius_km=radius_val,
                service_packages=updated_packages,
                inclusions=inclusions,
                exclusions=exclusions,
                status='pending_approval',
                approval_status='pending',
                rejection_reason='',
                image_url=image_url_val
            )
            
            # Save uploaded image file(s) from multipart form-data
            img_file = request.FILES.get('image') or request.FILES.get('cover_image') or request.FILES.get('file')
            gal_files = (
                request.FILES.getlist('images')
                or request.FILES.getlist('images[]')
                or request.FILES.getlist('gallery_images')
                or request.FILES.getlist('gallery_images[]')
            )
            if not img_file and gal_files:
                img_file = gal_files[0]
                gal_files = gal_files[1:]
            if img_file:
                qs.image = img_file
                qs.save()
            elif not qs.image and not qs.image_url:
                cat_name = _resolve_category_name(qs.category, qs.title)
                qs.image_url = CATEGORY_IMAGE_MAP.get(cat_name, CATEGORY_IMAGE_MAP.get('Beauty' if 'beauty' in cat_name.lower() else 'Default'))
                qs.save(update_fields=['image_url'])

            from .models import QuickServiceImage
            for idx, gf in enumerate(gal_files):
                QuickServiceImage.objects.create(service=qs, image=gf, order=idx)

            return JsonResponse({
                'status': 'success',
                'message': 'Service submitted for admin approval.',
                'service_id': qs.id,
                'service': serialize_service(qs)
            }, status=201)
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)}, status=500)

    return JsonResponse({'status': 'error', 'message': 'Method not allowed.'}, status=405)

@csrf_exempt
def vendor_service_suggestions_api(request):
    """
    API for Service Title/Description Suggestions by Category
    URL: /api/vendor/service-suggestions/
    Method: GET
    Query: ?category=Electrical (or category_id=5)
    Header: Authorization: Bearer <token>
    """
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed. Use GET.'}, status=405)

    user, err = _get_user_from_bearer_token(request)
    if err:
        return JsonResponse({'status': 'error', 'message': err}, status=401)

    CATEGORY_SUGGESTIONS = {
        'Electrical': [
            {'title': 'Switchboard Repair', 'base_price': 149, 'description': 'Professional switchboard repair and wiring fix by certified electricians.'},
            {'title': 'Ceiling Fan Installation', 'base_price': 199, 'description': 'Complete fan mounting, wiring and speed regulator setup.'},
            {'title': 'LED Light & Tube Fix', 'base_price': 99, 'description': 'LED panel, tube light and CFL replacement with proper wiring.'},
            {'title': 'MCB & Safety Check', 'base_price': 299, 'description': 'Full house MCB trip analysis, earthing test and safety audit.'},
            {'title': 'Inverter & UPS Setup', 'base_price': 399, 'description': 'Inverter installation, battery check and backup wiring setup.'},
        ],
        'Plumbing': [
            {'title': 'Tap & Mixer Repair', 'base_price': 149, 'description': 'Leaking tap fix, mixer cartridge replacement and joint sealing.'},
            {'title': 'Pipe Leakage Repair', 'base_price': 249, 'description': 'Hidden and visible pipe leak detection, cutting and re-joining.'},
            {'title': 'Toilet & Flush Repair', 'base_price': 299, 'description': 'Flush mechanism fix, seat replacement and drain cleaning.'},
            {'title': 'Water Tank Cleaning', 'base_price': 799, 'description': 'Complete tank drain, scrub, disinfection and refill service.'},
            {'title': 'Bathroom Fitting Install', 'base_price': 349, 'description': 'Shower, geyser, basin and accessory installation by experts.'},
        ],
        'Cleaning': [
            {'title': 'Deep Home Cleaning', 'base_price': 1499, 'description': 'Room by room deep clean including kitchen, bathrooms and balconies.'},
            {'title': 'Bathroom & Kitchen Cleaning', 'base_price': 699, 'description': 'Intensive scrub, tile stain removal and sanitization of wet areas.'},
            {'title': 'Sofa & Carpet Shampoo', 'base_price': 599, 'description': 'Professional fabric shampooing, vacuuming and stain treatment.'},
            {'title': 'Water Tank Cleaning', 'base_price': 799, 'description': 'Full drain, scrub, anti-bacterial wash and safe refill.'},
            {'title': 'Office & Commercial Cleaning', 'base_price': 1999, 'description': 'Desk area, floor, glass and washroom deep cleaning for offices.'},
        ],
        'AC': [
            {'title': 'AC Comprehensive Service', 'base_price': 499, 'description': 'Filter wash, gas pressure check and cooling coil cleaning.'},
            {'title': 'AC Gas Refill & Top-Up', 'base_price': 1499, 'description': 'Refrigerant gas leak check, top-up and performance test.'},
            {'title': 'AC Installation & Uninstall', 'base_price': 999, 'description': 'Wall mount, copper piping and drain pipe setup for split AC.'},
            {'title': 'AC PCB & Compressor Repair', 'base_price': 899, 'description': 'Circuit board diagnosis, compressor check and parts replacement.'},
        ],
        'Painting': [
            {'title': 'Room Wall Painting', 'base_price': 1999, 'description': 'Single or multi-room emulsion or distemper painting service.'},
            {'title': 'Exterior Wall Painting', 'base_price': 4999, 'description': 'Weatherproof exterior paint with primer and putty finish.'},
            {'title': 'Waterproofing & Sealing', 'base_price': 2499, 'description': 'Terrace, bathroom and wall waterproof coating application.'},
        ],
        'Carpentry': [
            {'title': 'Furniture Assembly', 'base_price': 399, 'description': 'Bed, wardrobe, table and shelf assembly or disassembly.'},
            {'title': 'Door & Lock Repair', 'base_price': 249, 'description': 'Door hinge fix, lock replacement and alignment adjustment.'},
            {'title': 'Custom Woodwork', 'base_price': 799, 'description': 'Custom shelving, cabinet and wooden partition fabrication.'},
        ],
        'Beauty': [
            {'title': 'O3+ Bridal Glow Facial & De-Tan', 'base_price': 1199, 'duration': '60 mins', 'brand_name': 'O3+', 'is_mono_pack': True, 'gender': 'women', 'delivery_mode': 'home', 'description': 'Deep brightening facial with sealed single-dose mono pack and lactic peel.'},
            {'title': "Men's Royal Grooming & Beard Styling", 'base_price': 499, 'duration': '45 mins', 'brand_name': "Philips", 'is_mono_pack': False, 'gender': 'men', 'delivery_mode': 'home', 'description': 'Precision haircut, beard shaping with razor finish and soothing face massage.'},
            {'title': "L'Oréal Anti-Frizz Hair Spa Treatment", 'base_price': 899, 'duration': '60 mins', 'brand_name': "L'Oréal", 'is_mono_pack': False, 'gender': 'women', 'delivery_mode': 'both', 'description': 'Deep nourishing scalp detox, steam therapy and smooth blowout.'},
            {'title': 'Classic Chocolate Waxing & Threading', 'base_price': 599, 'duration': '45 mins', 'brand_name': 'Rica', 'is_mono_pack': True, 'gender': 'women', 'delivery_mode': 'home', 'description': 'Pain-free peel-off waxing with pre and post-wax soothing lotions.'},
            {'title': 'Deep Cleansing Charcoal Facial & Scrub', 'base_price': 699, 'duration': '45 mins', 'brand_name': 'Lotus', 'is_mono_pack': True, 'gender': 'all', 'delivery_mode': 'both', 'description': 'Blackhead extraction, active charcoal mask and pore refining tone.'},
        ],
        '_default': [
            {'title': 'Professional Home Service', 'base_price': 199, 'description': 'Verified and trained professionals for all home needs.'},
            {'title': 'Premium Maintenance Visit', 'base_price': 349, 'description': 'Comprehensive inspection and maintenance by certified experts.'},
            {'title': 'Emergency Repair Service', 'base_price': 299, 'description': 'Quick response repair and fix service at your doorstep.'},
        ],
    }

    CATEGORY_INCLUSIONS = {
        'Electrical': [
            'Complete wiring inspection and safety diagnostic',
            'Certified electrician with verified background',
            'Post-service cleanup and debris removal',
            '30 days Elec Mart protection warranty on workmanship',
            'All basic components and consumables included',
        ],
        'Plumbing': [
            'Full pipe and joint inspection before work',
            'Licensed plumber with verified credentials',
            'Leak-proof guarantee on all joints and fittings',
            '30 days Elec Mart protection warranty on workmanship',
            'Basic sealants, tape and washers included',
        ],
        'Cleaning': [
            'Professional grade cleaning chemicals and tools',
            'Trained and background-verified cleaning staff',
            'Post-service sanitization and disinfection',
            'Satisfaction guarantee or free re-clean within 48hrs',
            'Eco-friendly and child-safe products used',
        ],
        'AC': [
            'Complete AC diagnostic and performance check',
            'Certified AC technician with brand training',
            'Gas pressure test and cooling efficiency report',
            '30 days Elec Mart protection warranty on service',
            'Filter cleaning and drain pipe flush included',
        ],
        'Painting': [
            'Surface preparation, putty and primer included',
            'Trained painters with 3+ years experience',
            'Furniture and floor protection during work',
            '30 days Elec Mart protection warranty on finish',
            'Final touch-up and cleanup after completion',
        ],
        'Carpentry': [
            'Precision measurement and material assessment',
            'Experienced carpenter with verified portfolio',
            'Hardware, screws and basic fittings included',
            '30 days Elec Mart protection warranty on work',
            'Post-work cleanup and debris removal',
        ],
        'Beauty': [
            '100% Sealed Single-Dose Mono-Pack opened in front of customer',
            'Single-use disposable bedsheet, cape, head-band and wipes',
            'Sterilized stainless steel tools sealed in freshness pouch',
            'Post-service cleanup and disposal of all session waste',
            'Verified & certified aesthetician with rigorous brand training',
        ],
        '_default': [
            'Complete diagnostic inspection of existing fittings and components',
            'Execution by certified, background-checked professional',
            'Post-service sanitization and thorough debris cleanup',
            '30 days Elec Mart protection warranty on all workmanship',
        ],
    }

    CATEGORY_EXCLUSIONS = {
        'Electrical': ['Major civil masonry, pipe embedding or wall tearing included', 'Spare parts / extra hardware to be purchased or charged separately'],
        'Plumbing': ['Major civil masonry or wall breaking', 'Fixtures and fittings cost not included'],
        'Cleaning': ['Pest control treatment', 'Wall painting or polishing'],
        'AC': ['Spare parts / compressor replacement cost', 'Stabilizer or electrical wiring changes'],
        'Painting': ['Furniture shifting or moving', 'Structural repairs or plastering'],
        'Carpentry': ['Raw material / wood cost', 'Glass or mirror installations'],
        'Beauty': ['Permanent laser treatments or clinical invasive procedures', 'Chemical hair treatments beyond selected package scope', 'Equipment or tools for personal keeping'],
        '_default': ['Major civil masonry, pipe embedding or wall tearing included', 'Spare parts / extra hardware to be purchased or charged separately'],
    }

    def get_cat_key(cat_name):
        if not cat_name:
            return '_default'
        n = cat_name.lower()
        if 'beauty' in n or 'salon' in n or 'spa' in n or 'parlour' in n: return 'Beauty'
        if 'electr' in n: return 'Electrical'
        if 'plumb' in n: return 'Plumbing'
        if 'clean' in n: return 'Cleaning'
        if 'ac' in n or 'appliance' in n or 'air' in n: return 'AC'
        if 'paint' in n: return 'Painting'
        if 'carpen' in n or 'wood' in n: return 'Carpentry'
        return '_default'

    # Resolve category from request
    cat_name = request.GET.get('category', '').strip()
    cat_id = request.GET.get('category_id', '').strip()

    if cat_id:
        try:
            cat_obj = Category.objects.get(id=cat_id)
            cat_name = cat_obj.name
        except Category.DoesNotExist:
            pass

    key = get_cat_key(cat_name)
    suggestions = CATEGORY_SUGGESTIONS.get(key, CATEGORY_SUGGESTIONS['_default'])
    inclusions = CATEGORY_INCLUSIONS.get(key, CATEGORY_INCLUSIONS['_default'])
    exclusions = CATEGORY_EXCLUSIONS.get(key, CATEGORY_EXCLUSIONS['_default'])

    gs = GlobalSettings.objects.first()
    platform_config = {
        'commission_percent': gs.get_qs_commission_percent() if gs else 10.0,
        'cgst_percent': gs.get_qs_cgst_percent() if gs else 9.0,
        'sgst_percent': gs.get_qs_sgst_percent() if gs else 9.0,
        'flat_fee': gs.get_qs_flat_fee() if gs else 0.0,
        'tax_mode': gs.get_qs_tax_mode() if gs else 'commission_only',
    }

    return JsonResponse({
        'status': 'success',
        'category': cat_name or 'General',
        'suggestions': suggestions,
        'inclusions': inclusions,
        'exclusions': exclusions,
        'brands': ["O3+", "L'Oréal", "Kérastase", "VLCC", "Lotus", "Havells", "Philips", "Streax"],
        'durations': ["30 mins", "45 mins", "60 mins", "75 mins", "90 mins", "120 mins"],
        'platform_config': platform_config
    }, status=200)

@csrf_exempt
def vendor_bookings_api(request):
    """
    API for Vendor Bookings
    URL: /api/vendor/bookings/
    Method: GET
    Header: Authorization: Bearer <token>
    """
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed. Use GET.'}, status=405)

    user, err = _get_user_from_bearer_token(request)
    if err:
        return JsonResponse({'status': 'error', 'message': err}, status=401)
    
    try:
        bookings = ServiceBooking.objects.filter(
            Q(vendor=user) | Q(vendor__isnull=True, quick_service__vendor=user, status='pending')
        ).select_related('customer', 'quick_service', 'review').order_by('-created_at')
        bookings_list = []
        for b in bookings:
            # PRIVACY: customer identity & location are revealed only after the vendor accepts.
            unlocked = booking_contact_unlocked(b)

            lat, lng = None, None
            clean_addr = ''
            map_url = ''
            cust_phone = ''
            full_address = ''
            if unlocked:
                full_address = b.service_address or ''
                clean_addr = full_address
                if full_address:
                    m = re.search(r'\[GPS:\s*([-\d.]+),\s*([-\d.]+)', full_address)
                    if m:
                        lat, lng = m.group(1), m.group(2)
                    clean_addr = re.sub(r'\[GPS:[^\]]+\]', '', full_address).strip()

                # Map tracking URL
                if lat and lng:
                    map_url = f"https://www.google.com/maps/search/?api=1&query={lat},{lng}"
                elif clean_addr:
                    map_url = f"https://www.google.com/maps/search/?api=1&query={clean_addr.replace(' ', '+')}"

                if hasattr(b.customer, 'user_profile') and b.customer.user_profile:
                    cust_phone = b.customer.user_profile.phone_number or ''
                if not cust_phone and hasattr(b.customer, 'phone_number'):
                    cust_phone = b.customer.phone_number or ''

            review = getattr(b, 'review', None)

            if unlocked:
                from .live_tracking import build_booking_map_tracking
                row_tracking = build_booking_map_tracking(b, request=request)
            else:
                row_tracking = None

            bookings_list.append({
                'id': b.id,
                'service_title': b.quick_service.title if b.quick_service else 'Unknown Service',
                'details_locked': not unlocked,
                'locked_message': '' if unlocked else 'Customer details and location are shared after you accept this booking.',
                'customer_id': b.customer.id if unlocked else None,
                'customer_name': (b.customer.get_full_name() or b.customer.username) if unlocked else 'Customer',
                'customer_email': (b.customer.email or '') if unlocked else '',
                'customer_phone': cust_phone,
                'package_name': b.package_name,
                'total_amount': str(b.total_amount),
                'total_price': str(b.total_amount),
                'scheduled_date': str(b.scheduled_date),
                'scheduled_time': str(b.scheduled_time) if b.scheduled_time else '',
                'service_address': full_address,
                'clean_address': clean_addr,
                'latitude': lat,
                'longitude': lng,
                'map_url': map_url,
                'map_tracking': row_tracking,
                'status': b.status,
                'payment_status': b.payment_status,
                'payment_method': b.payment_method or '',
                'transaction_reference': b.transaction_reference or '',
                'additional_charges': float(b.additional_charges or 0.0),
                'additional_notes': b.additional_notes or '',
                'completed_at': b.completed_at.isoformat() if b.completed_at else None,
                'review_rating': review.rating if review else None,
                'review_comment': review.comment if review else '',
                'created_at': b.created_at.isoformat()
            })
        return JsonResponse({'status': 'success', 'bookings': bookings_list}, status=200)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)

@csrf_exempt
@require_POST
def vendor_booking_status_api(request, booking_id):
    """
    API for Vendor to Update Booking Status
    URL: /api/vendor/bookings/<id>/status/
    Method: POST
    Header: Authorization: Bearer <token>
    Body: {'status': 'accepted' | 'completed' | 'cancelled'}
    """
    user, err = _get_user_from_bearer_token(request)
    if err:
        return JsonResponse({'status': 'error', 'message': err}, status=401)
    
    try:
        booking = ServiceBooking.objects.filter(
            Q(vendor=user) | Q(vendor__isnull=True, quick_service__vendor=user, status='pending'),
            id=booking_id,
        ).first()
        if not booking:
            return JsonResponse({'status': 'error', 'message': 'Booking not found.'}, status=404)
        data = _parse_api_request(request)
        new_status = data.get('status')
        if new_status not in dict(ServiceBooking.STATUS_CHOICES).keys():
            return JsonResponse({'status': 'error', 'message': 'Invalid status.'}, status=400)

        if new_status == booking.status:
            return JsonResponse({'status': 'success', 'message': f'Booking is already {new_status}.'}, status=200)

        # 'completed' is only reachable through billing / payment confirmation so that
        # payment, wallet settlement and customer reviews can never be skipped.
        if new_status == 'completed':
            return JsonResponse({
                'status': 'error',
                'message': 'Complete the job from the billing screen to collect payment.'
            }, status=400)

        allowed_transitions = {
            'pending': ('accepted', 'heading', 'cancelled'),
            'assigned': ('accepted', 'rejected', 'heading', 'cancelled'),
            'accepted': ('heading', 'in_progress', 'cancelled'),
            'heading': ('in_progress', 'cancelled'),
        }
        if new_status not in allowed_transitions.get(booking.status, ()):
            return JsonResponse({
                'status': 'error',
                'message': f'A {booking.status} booking cannot be changed to {new_status}.'
            }, status=400)

        if booking.vendor_id is None and new_status in ('accepted', 'heading'):
            booking.vendor = user
            booking.save(update_fields=['vendor'])

        from .live_tracking import apply_booking_status_tracking, build_booking_map_tracking
        geo_err = apply_booking_status_tracking(booking, new_status, data=data)
        if geo_err:
            return JsonResponse({'status': 'error', 'message': geo_err}, status=400)

        return JsonResponse({
            'status': 'success',
            'message': f'Booking status updated to {new_status}.',
            'booking_status': booking.status,
            'map_tracking': build_booking_map_tracking(booking, request=request),
        }, status=200)
    except ServiceBooking.DoesNotExist:
        return JsonResponse({'status': 'error', 'message': 'Booking not found.'}, status=404)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


# REVIEWS & RATINGS

def _review_service_title(r):
    if r.booking and r.booking.quick_service:
        return r.booking.quick_service.title
    if r.quick_service:
        return r.quick_service.title
    return ''


@csrf_exempt
def vendor_reviews_api(request):
    """
    API for the service provider's "My Reviews" screen.
    URL: /api/vendor/reviews/
    Method: GET
    Header: Authorization: Bearer <token>
    Query: ?rating=1..5 (optional filter), ?limit=50&offset=0
    Customer names are masked (e.g. "Rahul P.").
    """
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed. Use GET.'}, status=405)

    user, err = _get_user_from_bearer_token(request)
    if err:
        return JsonResponse({'status': 'error', 'message': err}, status=401)

    try:
        qs = ServiceReview.objects.filter(vendor=user, status='published').select_related(
            'customer', 'booking', 'booking__quick_service', 'quick_service'
        ).order_by('-created_at')

        rating_filter = (request.GET.get('rating') or '').strip()
        if rating_filter.isdigit() and 1 <= int(rating_filter) <= 5:
            qs = qs.filter(rating=int(rating_filter))

        try:
            limit = max(1, min(int(request.GET.get('limit', 50)), 100))
            offset = max(0, int(request.GET.get('offset', 0)))
        except (ValueError, TypeError):
            limit, offset = 50, 0

        total_filtered = qs.count()
        reviews = []
        for r in qs[offset:offset + limit]:
            reviews.append({
                'id': r.id,
                'booking_id': r.booking_id,
                'customer_name': mask_customer_name(r.customer),
                'rating': r.rating,
                'title': r.review_title or '',
                'comment': r.comment or '',
                'image_url': _build_absolute_image_url(request, r.review_image) if r.review_image else '',
                'service_title': _review_service_title(r),
                'created_at': r.created_at.isoformat(),
                'time_ago': _format_time_ago(r.created_at),
            })

        summary = vendor_review_summary(user)
        return JsonResponse({
            'status': 'success',
            'summary': summary,
            'count': total_filtered,
            'reviews': reviews,
        }, status=200)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@csrf_exempt
@require_POST
def user_submit_review_api(request):
    """
    Customer submits (or updates) a review for a COMPLETED booking.
    URL: /api/user/reviews/submit/
    Method: POST (JSON or multipart)
    Header: Authorization: Bearer <token>
    Body: booking_id, rating (1-5), comment (optional), title (optional), image (optional file)
    """
    user, err = _get_user_from_bearer_token(request)
    if err:
        return JsonResponse({'status': 'error', 'message': err}, status=401)

    try:
        data = _parse_api_request(request)
        review, created = submit_booking_review(
            customer=user,
            booking_id=data.get('booking_id'),
            rating=data.get('rating'),
            comment=data.get('comment') or data.get('review') or '',
            title=data.get('title') or data.get('review_title') or '',
            image=request.FILES.get('image') or request.FILES.get('review_image'),
        )
        return JsonResponse({
            'status': 'success',
            'message': 'Thank you! Your review has been submitted.' if created else 'Your review has been updated.',
            'review': {
                'id': review.id,
                'booking_id': review.booking_id,
                'rating': review.rating,
                'title': review.review_title or '',
                'comment': review.comment or '',
                'created_at': review.created_at.isoformat(),
            },
        }, status=201 if created else 200)
    except ReviewError as e:
        return JsonResponse({'status': 'error', 'message': e.message}, status=e.status)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@csrf_exempt
def user_pending_reviews_api(request):
    """
    Completed bookings of the customer that still need a rating & review.
    URL: /api/user/reviews/pending/
    Method: GET
    Header: Authorization: Bearer <token>
    """
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed. Use GET.'}, status=405)

    user, err = _get_user_from_bearer_token(request)
    if err:
        return JsonResponse({'status': 'error', 'message': err}, status=401)

    try:
        pending = ServiceBooking.objects.filter(
            customer=user, status='completed', review__isnull=True
        ).select_related('vendor', 'vendor__vendor_profile', 'quick_service').order_by('-completed_at', '-created_at')

        items = []
        for b in pending:
            if b.vendor:
                vendor_name = b.vendor.get_full_name() or b.vendor.username
                vp = getattr(b.vendor, 'vendor_profile', None)
                if vp and vp.company_name:
                    vendor_name = vp.company_name
            else:
                vendor_name = 'Service Provider'
            items.append({
                'booking_id': b.id,
                'booking_number': b.booking_number,
                'service_title': b.quick_service.title if b.quick_service else b.package_name,
                'vendor_id': b.vendor_id,
                'vendor_name': vendor_name,
                'total_amount': str(b.total_amount),
                'completed_at': b.completed_at.isoformat() if b.completed_at else None,
            })
        return JsonResponse({'status': 'success', 'count': len(items), 'pending_reviews': items}, status=200)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


def _vendor_can_see_customer(vendor, customer):
    """
    A service provider may see a customer's contact details only once a booking
    with that customer has been accepted or completed.
    Non-provider/customer pairs are unaffected.
    """
    if vendor.role not in PROVIDER_ROLES or customer.role not in CUSTOMER_ROLES:
        return True
    return ServiceBooking.objects.filter(
        vendor=vendor,
        customer=customer,
        status__in=UNLOCKED_BOOKING_STATUSES,
    ).exists()



@csrf_exempt
def book_service_api(request):
    """
    API for a user to book a vendor's service (QuickService).
    URL: /api/user/services/book/
    Method: POST
    """
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

    user = _authenticate_api_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Unauthorized. Please log in.'}, status=401)
        
    data = _parse_api_request(request)
    
    qs_id_raw = data.get('qs_id')
    package_name = data.get('package_name', 'Standard')
    service_title = data.get('service_title', '')
    total_amount = data.get('total_amount', 0)
    scheduled_date = data.get('scheduled_date')
    scheduled_time = data.get('scheduled_time', '')
    service_address = (data.get('service_address') or '').strip()
    additional_notes = (data.get('additional_notes') or '').strip()

    # If scheduled_date is missing, default to tomorrow
    if not scheduled_date:
        from django.utils import timezone
        import datetime
        scheduled_date = str((timezone.now() + datetime.timedelta(days=1)).date())

    # If service_address is missing, fallback to user's saved address or profile
    if not service_address:
        if hasattr(user, 'customer_addresses') and user.customer_addresses.exists():
            addr = user.customer_addresses.first()
            service_address = addr.full_address or f"{addr.house_no or ''}, {addr.street or ''}, {addr.city or ''}".strip(', ')
        elif hasattr(user, 'user_profile') and user.user_profile and user.user_profile.address:
            service_address = user.user_profile.address
        else:
            service_address = 'Customer Doorstep Location'

    # Resolve QuickService object
    qs = None
    if qs_id_raw is not None:
        qs_id_clean = str(qs_id_raw).replace('qs_', '').strip()
        if qs_id_clean.isdigit():
            qs = QuickService.objects.select_related('vendor', 'vendor__vendor_profile', 'category').filter(id=int(qs_id_clean)).first()

    if not qs and service_title:
        qs = QuickService.objects.select_related('vendor', 'vendor__vendor_profile', 'category').filter(title__icontains=service_title).first()

    if not qs and data.get('category_id'):
        qs = QuickService.objects.select_related('vendor', 'vendor__vendor_profile', 'category').filter(category_id=data.get('category_id')).first()

    if not qs:
        # Fallback to any active quick service
        qs = QuickService.objects.select_related('vendor', 'vendor__vendor_profile', 'category').first()

    if not qs:
        return JsonResponse({
            'status': 'error', 
            'message': 'No matching service found in catalog.'
        }, status=404)
        
    try:
        # Vendor selection: prefer qs.vendor. If qs.vendor is offline, check for an online vendor in same category
        target_vendor = qs.vendor
        if hasattr(target_vendor, 'vendor_profile') and not target_vendor.vendor_profile.is_online:
            alt_qs = QuickService.objects.filter(
                category=qs.category,
                vendor__vendor_profile__is_online=True
            ).select_related('vendor', 'vendor__vendor_profile').first()
            if alt_qs and alt_qs.vendor:
                target_vendor = alt_qs.vendor
            
        # Parse scheduled_time to 24-hour format if it contains AM/PM
        parsed_time = None
        if scheduled_time:
            try:
                from datetime import datetime
                time_str = scheduled_time.strip()
                if 'AM' in time_str.upper() or 'PM' in time_str.upper():
                    parsed_time = datetime.strptime(time_str, '%I:%M %p').time()
                elif ':' in time_str:
                    time_parts = time_str.split(':')
                    parsed_time = datetime.strptime(f"{int(time_parts[0]):02d}:{int(time_parts[1][:2]):02d}", '%H:%M').time()
            except Exception:
                parsed_time = None

        if not parsed_time:
            return JsonResponse({
                'status': 'error',
                'message': 'A valid scheduled_time is required (HH:MM or HH:MM AM/PM).',
            }, status=400)
        try:
            scheduled_date_obj = datetime.strptime(str(scheduled_date), '%Y-%m-%d').date()
        except (TypeError, ValueError):
            return JsonResponse({
                'status': 'error',
                'message': 'scheduled_date must use YYYY-MM-DD format.',
            }, status=400)

        # Lock the schedule row while checking capacity and creating the booking.
        # This prevents two simultaneous requests from taking the final place.
        with transaction.atomic():
            VendorProfile.objects.get_or_create(user=target_vendor)
            vp = VendorProfile.objects.select_for_update().get(user=target_vendor)
            availability = get_slot_availability(vp, scheduled_date_obj)
            requested_start = parsed_time.strftime('%H:%M')
            selected_slot = next(
                (slot for slot in availability['slots'] if slot['start'] == requested_start),
                None,
            )
            if not selected_slot:
                return JsonResponse({
                    'status': 'error',
                    'message': 'The vendor does not offer this time slot on the selected date.',
                    'availability': availability,
                }, status=409)
            if not selected_slot['available']:
                messages_by_status = {
                    'full': 'This time slot is already booked / full.',
                    'past': 'This time slot has already passed.',
                    'unavailable': 'The vendor marked this time slot as unavailable.',
                }
                return JsonResponse({
                    'status': 'error',
                    'message': messages_by_status.get(
                        selected_slot['status'], 'This time slot is unavailable.'
                    ),
                    'slot': selected_slot,
                }, status=409)

            from .customer_services import parse_geo_pair
            c_lat, c_lng, _ = parse_geo_pair(
                data.get('latitude') if 'latitude' in data else data.get('lat'),
                data.get('longitude') if 'longitude' in data else data.get('lng'),
            )
            booking = ServiceBooking.objects.create(
                customer=user,
                vendor=target_vendor,
                quick_service=qs,
                package_name=package_name or qs.title,
                total_amount=total_amount or qs.base_price,
                scheduled_date=scheduled_date_obj,
                scheduled_time=parsed_time,
                service_address=service_address,
                customer_latitude=Decimal(f"{c_lat:.6f}") if c_lat is not None else None,
                customer_longitude=Decimal(f"{c_lng:.6f}") if c_lng is not None else None,
                additional_notes=additional_notes,
                status='pending',
                payment_status='pending'
            )

        vendor_phone = ''
        if vp and getattr(vp, 'mobile', None):
            vendor_phone = vp.mobile
        elif hasattr(target_vendor, 'phone_number'):
            vendor_phone = target_vendor.phone_number or ''

        return JsonResponse({
            'status': 'success', 
            'message': 'Service booked successfully! Awaiting vendor acceptance.',
            'booking_id': booking.id,
            'booking': {
                'id': booking.id,
                'booking_code': f"BK-{booking.id:04d}",
                'service_id': qs.id,
                'service_title': qs.title,
                'vendor_id': target_vendor.id,
                'vendor_name': (target_vendor.get_full_name() or (vp.company_name if vp else '') or target_vendor.username),
                'vendor_phone': vendor_phone,
                'vendor_rating': float(vp.rating) if (vp and vp.rating) else 4.9,
                'package_name': booking.package_name,
                'scheduled_date': str(booking.scheduled_date),
                'scheduled_time': str(booking.scheduled_time) if booking.scheduled_time else '',
                'total_amount': float(booking.total_amount),
                'service_address': booking.service_address,
                'additional_notes': booking.additional_notes,
                'status': booking.status,
                'payment_status': booking.payment_status,
                'created_at': booking.created_at.strftime("%Y-%m-%d %H:%M:%S")
            }
        }, status=201)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)



@csrf_exempt
def user_bookings_api(request):
    """
    API for User (Customer) to fetch their Bookings.
    URL: /api/user/bookings/
    Method: GET
    Header: Authorization: Bearer <token>
    """
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed. Use GET.'}, status=405)

    user, err = _get_user_from_bearer_token(request)
    if err:
        return JsonResponse({'status': 'error', 'message': err}, status=401)
    
    try:
        from .models import ServiceBooking

        # Fetch Customer ServiceBookings
        bookings = ServiceBooking.objects.filter(customer=user).select_related('vendor', 'quick_service', 'review').order_by('-created_at')
        bookings_list = []
        for b in bookings:
            vendor_name = b.vendor.get_full_name() or b.vendor.username if b.vendor else 'Unknown Service Provider'
            vendor_phone = ''
            if b.vendor:
                if hasattr(b.vendor, 'user_profile') and b.vendor.user_profile:
                    vendor_phone = b.vendor.user_profile.phone_number or ''
                if not vendor_phone and hasattr(b.vendor, 'phone_number'):
                    vendor_phone = getattr(b.vendor, 'phone_number', '')

            review = getattr(b, 'review', None)

            bookings_list.append({
                'id': b.id,
                'booking_type': 'quick_service',
                'service_title': b.quick_service.title if b.quick_service else 'Unknown Service',
                'vendor_id': b.vendor.id if b.vendor else None,
                'vendor_name': vendor_name,
                'vendor_phone': vendor_phone,
                'package_name': b.package_name,
                'total_amount': float(b.total_amount),
                'total_price': float(b.total_amount),
                'scheduled_date': str(b.scheduled_date),
                'scheduled_time': str(b.scheduled_time) if b.scheduled_time else '',
                'service_address': b.service_address or '',
                'additional_notes': b.additional_notes or '',
                'additional_charges': float(b.additional_charges or 0.0),
                'status': b.status,
                'payment_status': b.payment_status,
                'payment_method': b.payment_method or '',
                'transaction_reference': b.transaction_reference or '',
                'completed_at': b.completed_at.isoformat() if b.completed_at else None,
                'review_rating': review.rating if review else None,
                'review_comment': review.comment if review else '',
                'created_at': b.created_at.isoformat(),
            })

        return JsonResponse({'status': 'success', 'bookings': bookings_list}, status=200)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


    






# CHAT & MESSAGING APIS (BEARER TOKEN PROTECTED)

@csrf_exempt
def chat_conversations_api(request):
    """
    API to retrieve list of active chat conversations for authenticated user.
    URL: /api/chat/conversations/
    Method: GET
    Header: Authorization: Bearer <token>
    """
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed. Use GET.'}, status=405)

    user, err = _get_user_from_bearer_token(request)
    if err:
        return JsonResponse({'status': 'error', 'message': err}, status=401)

    try:
        # Find all distinct user IDs that have exchanged messages with this user
        sent_to = set(Message.objects.filter(sender=user).values_list('receiver_id', flat=True))
        received_from = set(Message.objects.filter(receiver=user).values_list('sender_id', flat=True))
        partner_ids = sent_to.union(received_from)

        # If user is a service provider, also include customers who have booked with them
        if user.role in PROVIDER_ROLES:
            # Only customers whose booking the provider has accepted (or completed) are listed.
            customer_ids = set(ServiceBooking.objects.filter(vendor=user, status__in=UNLOCKED_BOOKING_STATUSES).values_list('customer_id', flat=True))
            partner_ids = partner_ids.union(customer_ids)
        elif user.role in CUSTOMER_ROLES:
            vendor_ids = set(ServiceBooking.objects.filter(customer=user).values_list('vendor_id', flat=True))
            partner_ids = partner_ids.union(vendor_ids)

        conversations = []
        for pid in partner_ids:
            if not pid or pid == user.id:
                continue
            partner = User.objects.filter(id=pid, is_active=True).first()
            if not partner:
                continue

            # Most recent message between user and partner
            last_msg = Message.objects.filter(
                (Q(sender=user, receiver=partner) | Q(sender=partner, receiver=user))
            ).order_by('-created_at').first()

            # Unread count (messages sent by partner to current user that are unread)
            unread_count = Message.objects.filter(
                sender=partner, receiver=user, is_read=False
            ).count()

            # Avatar and Phone
            avatar_url = ""
            phone = ""
            if partner.role in PROVIDER_ROLES and hasattr(partner, 'vendor_profile') and partner.vendor_profile:
                vp_img = partner.vendor_profile.image or partner.vendor_profile.profile_image
                if vp_img:
                    avatar_url = _build_absolute_image_url(request, vp_img)
                phone = partner.vendor_profile.mobile or ''
            elif hasattr(partner, 'user_profile') and partner.user_profile:
                if partner.user_profile.profile_image:
                    avatar_url = _build_absolute_image_url(request, partner.user_profile.profile_image)
                phone = partner.user_profile.phone_number or ''

            if not _vendor_can_see_customer(user, partner):
                phone = ''

            display_name = partner.get_full_name() or partner.username
            if partner.role in PROVIDER_ROLES and hasattr(partner, 'vendor_profile') and partner.vendor_profile and partner.vendor_profile.company_name:
                display_name = partner.vendor_profile.company_name

            # Associated home service title if applicable
            service_title = ""
            if last_msg and last_msg.quick_service:
                service_title = last_msg.quick_service.title
            else:
                recent_booking = ServiceBooking.objects.filter(
                    (Q(vendor=user, customer=partner) | Q(vendor=partner, customer=user))
                ).select_related('quick_service').order_by('-created_at').first()
                if recent_booking and recent_booking.quick_service:
                    service_title = recent_booking.quick_service.title

            last_message_text = last_msg.content if last_msg else "Tap to start conversation"
            last_message_time = last_msg.created_at.strftime('%I:%M %p').lstrip('0') if last_msg else ""
            last_message_iso = last_msg.created_at.isoformat() if last_msg else ""
            sort_time = last_msg.created_at if last_msg else partner.date_joined

            conversations.append({
                'user_id': partner.id,
                'name': display_name,
                'phone': phone,
                'avatar': avatar_url,
                'role': partner.role,
                'last_message': last_message_text,
                'last_message_time': last_message_time,
                'last_message_iso': last_message_iso,
                'unread_count': unread_count,
                'service_title': service_title,
                '_sort_time': sort_time
            })

        # Sort by latest message / interaction
        conversations.sort(key=lambda x: x['_sort_time'], reverse=True)
        for c in conversations:
            c.pop('_sort_time', None)

        return JsonResponse({'status': 'success', 'conversations': conversations}, status=200)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


from django.views.decorators.cache import never_cache

@csrf_exempt
@never_cache
def chat_messages_api(request, other_user_id):
    """
    API to fetch message history between authenticated user and other_user_id.
    Also automatically marks incoming messages from other_user_id as read.
    URL: /api/chat/messages/<other_user_id>/
    Method: GET
    Header: Authorization: Bearer <token>
    """
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed. Use GET.'}, status=405)

    user, err = _get_user_from_bearer_token(request)
    if err:
        return JsonResponse({'status': 'error', 'message': err}, status=401)

    try:
        partner = User.objects.filter(id=other_user_id).first()
        if not partner:
            return JsonResponse({'status': 'error', 'message': 'User not found.'}, status=404)

        # Mark unread messages from other_user to current user as read
        Message.objects.filter(sender=partner, receiver=user, is_read=False).update(is_read=True)

        # Retrieve message history
        messages_qs = Message.objects.filter(
            (Q(sender=user, receiver=partner) | Q(sender=partner, receiver=user))
        ).select_related('sender', 'receiver', 'quick_service').order_by('created_at')

        messages_list = []
        for m in messages_qs:
            is_me = (m.sender_id == user.id)
            messages_list.append({
                'id': m.id,
                'sender_id': m.sender_id,
                'sender_name': m.sender.get_full_name() or m.sender.username,
                'receiver_id': m.receiver_id,
                'is_me': is_me,
                'content': m.content,
                'is_read': m.is_read,
                'created_at': m.created_at.isoformat(),
                'time_formatted': m.created_at.strftime('%I:%M %p').lstrip('0'),
                'quick_service_id': m.quick_service_id,
            })

        # Partner profile info
        partner_avatar = ""
        partner_phone = ""
        if partner.role in PROVIDER_ROLES and hasattr(partner, 'vendor_profile') and partner.vendor_profile:
            vp_img = partner.vendor_profile.image or partner.vendor_profile.profile_image
            if vp_img:
                partner_avatar = _build_absolute_image_url(request, vp_img)
            partner_phone = partner.vendor_profile.mobile or ''
        elif hasattr(partner, 'user_profile') and partner.user_profile:
            if partner.user_profile.profile_image:
                partner_avatar = _build_absolute_image_url(request, partner.user_profile.profile_image)
            partner_phone = partner.user_profile.phone_number or ''

        if not _vendor_can_see_customer(user, partner):
            partner_phone = ''

        partner_name = partner.get_full_name() or partner.username
        if partner.role in PROVIDER_ROLES and hasattr(partner, 'vendor_profile') and partner.vendor_profile and partner.vendor_profile.company_name:
            partner_name = partner.vendor_profile.company_name

        # Associated service info if any
        service_title = ""
        recent_booking = ServiceBooking.objects.filter(
            (Q(vendor=user, customer=partner) | Q(vendor=partner, customer=user))
        ).select_related('quick_service').order_by('-created_at').first()
        if recent_booking and recent_booking.quick_service:
            service_title = recent_booking.quick_service.title

        return JsonResponse({
            'status': 'success',
            'partner': {
                'id': partner.id,
                'name': partner_name,
                'phone': partner_phone,
                'avatar': partner_avatar,
                'role': partner.role,
                'service_title': service_title,
            },
            'messages': messages_list
        }, status=200)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@csrf_exempt
@require_POST
def chat_send_message_api(request):
    """
    API to send a chat message to another user.
    URL: /api/chat/send/
    Method: POST
    Header: Authorization: Bearer <token>
    Body: {
        "receiver_id": int,
        "content": str,
        "quick_service_id": int (optional)
    }
    """
    user, err = _get_user_from_bearer_token(request)
    if err:
        return JsonResponse({'status': 'error', 'message': err}, status=401)

    try:
        data = _parse_api_request(request)
        receiver_id = data.get('receiver_id')
        content = (data.get('content') or data.get('message') or '').strip()
        quick_service_id = data.get('quick_service_id')

        if not receiver_id:
            return JsonResponse({'status': 'error', 'message': 'receiver_id is required.'}, status=400)

        try:
            receiver_id = int(receiver_id)
        except (ValueError, TypeError):
            return JsonResponse({'status': 'error', 'message': 'Invalid receiver_id.'}, status=400)

        if not content:
            return JsonResponse({'status': 'error', 'message': 'Message content cannot be empty.'}, status=400)

        receiver = User.objects.filter(id=receiver_id).first()
        if not receiver:
            return JsonResponse({'status': 'error', 'message': 'Receiver user not found.'}, status=404)

        if receiver.id == user.id:
            return JsonResponse({'status': 'error', 'message': 'Cannot send message to yourself.'}, status=400)

        qs_obj = None
        if quick_service_id:
            try:
                qs_obj = QuickService.objects.filter(id=int(quick_service_id)).first()
            except (ValueError, TypeError):
                pass

        msg = Message.objects.create(
            sender=user,
            receiver=receiver,
            content=content,
            quick_service=qs_obj,
            is_read=False
        )

        # Broadcast message to Channels WebSocket group so web clients receive it immediately
        try:
            from channels.layers import get_channel_layer
            from asgiref.sync import async_to_sync
            channel_layer = get_channel_layer()
            if channel_layer:
                user_ids = sorted([user.id, receiver.id])
                room_group_name = f'chat_{user_ids[0]}_{user_ids[1]}'
                async_to_sync(channel_layer.group_send)(
                    room_group_name,
                    {
                        'type': 'chat_message',
                        'id': msg.id,
                        'message': msg.content,
                        'sender_id': user.id,
                        'sender_name': user.get_full_name() or user.username,
                        'time': msg.created_at.strftime("%I:%M %p").lstrip('0')
                    }
                )
        except Exception:
            pass

        return JsonResponse({
            'status': 'success',
            'message': 'Message sent successfully.',
            'chat_message': {
                'id': msg.id,
                'sender_id': user.id,
                'sender_name': user.get_full_name() or user.username,
                'receiver_id': receiver.id,
                'is_me': True,
                'content': msg.content,
                'is_read': msg.is_read,
                'created_at': msg.created_at.isoformat(),
                'time_formatted': msg.created_at.strftime('%I:%M %p').lstrip('0'),
                'quick_service_id': msg.quick_service_id,
            }
        }, status=201)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


# HOME SERVICE COMPLETION, UPI QR & REVENUE SPLIT APIS

def _generate_upi_qr_base64(upi_string):
    """
    Generates a high-contrast base64 encoded PNG data URI for a UPI payment URI.
    """
    try:
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=10,
            border=2,
        )
        qr.add_data(upi_string)
        qr.make(fit=True)
        img = qr.make_image(fill_color="#0f172a", back_color="white")
        buffered = io.BytesIO()
        img.save(buffered, format="PNG")
        img_str = base64.b64encode(buffered.getvalue()).decode("utf-8")
        return f"data:image/png;base64,{img_str}"
    except Exception as e:
        return ""


@csrf_exempt
def generate_booking_bill_api(request, booking_id):
    """
    Dedicated API to generate the final completion bill and dynamic UPI QR Code.
    URL: /api/quick-services/bookings/<booking_id>/generate-bill/
    Method: POST
    Header: Authorization: Bearer <token>
    Payload: {
        "additional_charges": float (optional, e.g. parts/materials),
        "additional_notes": str (optional),
        "discount": float (optional)
    }
    """
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed. Use POST.'}, status=405)

    user, err = _get_user_from_bearer_token(request)
    if err:
        return JsonResponse({'status': 'error', 'message': err}, status=401)

    try:
        booking = ServiceBooking.objects.select_related('customer', 'vendor', 'quick_service').get(id=booking_id)

        # Only assigned vendor or superadmin can complete and bill
        if booking.vendor_id != user.id and not user.is_superuser:
            return JsonResponse({'status': 'error', 'message': 'Unauthorized to generate bill for this booking.'}, status=403)

        data = _parse_api_request(request)
        try:
            extra_charges = float(data.get('additional_charges') or request.POST.get('additional_charges') or 0.0)
            if extra_charges < 0:
                extra_charges = 0.0
        except (ValueError, TypeError):
            extra_charges = 0.0

        try:
            discount = float(data.get('discount') or request.POST.get('discount') or 0.0)
            if discount < 0:
                discount = 0.0
        except (ValueError, TypeError):
            discount = 0.0

        notes = (data.get('additional_notes') or request.POST.get('additional_notes') or '').strip()

        # Customer total payable bill (inclusive of service and approved extras)
        base_service_amount = float(booking.total_amount or (booking.quick_service.base_price if booking.quick_service else 0.0))
        final_customer_total = max(0.0, base_service_amount + extra_charges - discount)

        # Dynamic calculations via GlobalSettings
        gs = GlobalSettings.objects.first()
        if not gs:
            gs = GlobalSettings.objects.create()

        financials = gs.split_qs_final_total(final_customer_total)
        vendor_payout = financials['vendor_payout']
        platform_commission = financials['commission']
        cgst = financials['cgst']
        sgst = financials['sgst']
        total_tax = financials['total_tax']
        flat_fee = financials['flat_fee']
        total_customer_price = financials['customer_price']
        superadmin_cut = financials['superadmin_share']

        # Generate unique transaction reference
        txn_ref = f"TXN_QS_{booking.id}_{random.randint(10000, 99999)}"
        admin_vpa = getattr(gs, 'admin_upi_id', None) or "sugu.platform@okaxis"
        payee_name = "Elec Mart"

        # Standard UPI URI scheme
        upi_intent = (
            f"upi://pay?pa={admin_vpa}"
            f"&pn={payee_name.replace(' ', '%20')}"
            f"&am={total_customer_price:.2f}"
            f"&cu=INR"
            f"&tn=Booking_{booking.id}_Payment"
            f"&tr={txn_ref}"
        )

        qr_data_url = _generate_upi_qr_base64(upi_intent)

        # Update booking details
        booking.additional_charges = Decimal(str(extra_charges)).quantize(Decimal('0.01'))
        if notes:
            booking.additional_notes = notes
        booking.transaction_reference = txn_ref
        booking.save(update_fields=['additional_charges', 'additional_notes', 'transaction_reference'])

        return JsonResponse({
            'status': 'success',
            'booking_id': booking.id,
            'service_title': booking.quick_service.title if booking.quick_service else booking.package_name,
            'customer_name': booking.customer.get_full_name() or booking.customer.username,
            'customer_phone': getattr(booking.customer, 'phone_number', None) or getattr(booking.customer, 'username', ''),
            'financials': {
                'base_service_amount': base_service_amount,
                'additional_charges': extra_charges,
                'discount': discount,
                'net_vendor_payout': vendor_payout,
                'platform_commission': platform_commission,
                'cgst': cgst,
                'sgst': sgst,
                'total_tax': total_tax,
                'flat_fee': flat_fee,
                'superadmin_share': superadmin_cut,
                'total_customer_payable': total_customer_price,
                'commission_percent': financials['commission_percent'],
                'cgst_percent': financials['cgst_percent'],
                'sgst_percent': financials['sgst_percent'],
            },
            'payment': {
                'upi_intent': upi_intent,
                'qr_data_url': qr_data_url,
                'transaction_reference': txn_ref,
                'payee_vpa': admin_vpa,
                'payee_name': payee_name,
                'amount': total_customer_price
            }
        }, status=200)

    except ServiceBooking.DoesNotExist:
        return JsonResponse({'status': 'error', 'message': f'Booking #{booking_id} not found.'}, status=404)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@csrf_exempt
def booking_payment_qr_api(request, booking_id):
    """
    Dedicated API to retrieve the dynamic QR code for a booking.
    URL: /api/quick-services/bookings/<booking_id>/payment-qr/
    Method: GET
    Header: Authorization: Bearer <token>
    """
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed. Use GET.'}, status=405)

    user, err = _get_user_from_bearer_token(request)
    if err:
        return JsonResponse({'status': 'error', 'message': err}, status=401)

    try:
        booking = ServiceBooking.objects.select_related('customer', 'vendor', 'quick_service').get(id=booking_id)

        # Accessible by vendor, customer or admin
        if user.id not in [booking.vendor_id, booking.customer_id] and not user.is_superuser:
            return JsonResponse({'status': 'error', 'message': 'Unauthorized to view QR code for this booking.'}, status=403)

        gs = GlobalSettings.objects.first()
        if not gs:
            gs = GlobalSettings.objects.create()

        base_amount = float(booking.total_amount or 0.0) + float(booking.additional_charges or 0.0)
        calc = gs.split_qs_final_total(base_amount)
        total_customer_price = calc['customer_price']

        txn_ref = booking.transaction_reference or f"TXN_QS_{booking.id}_{random.randint(10000, 99999)}"
        admin_vpa = getattr(gs, 'admin_upi_id', None) or "sugu.platform@okaxis"
        payee_name = "Elec Mart"

        upi_intent = (
            f"upi://pay?pa={admin_vpa}"
            f"&pn={payee_name.replace(' ', '%20')}"
            f"&am={total_customer_price:.2f}"
            f"&cu=INR"
            f"&tn=Booking_{booking.id}_Payment"
            f"&tr={txn_ref}"
        )

        qr_data_url = _generate_upi_qr_base64(upi_intent)

        return JsonResponse({
            'status': 'success',
            'booking_id': booking.id,
            'is_paid': booking.payment_status == 'paid',
            'payment_status': booking.payment_status,
            'total_amount': total_customer_price,
            'upi_intent': upi_intent,
            'qr_data_url': qr_data_url,
            'transaction_reference': txn_ref
        }, status=200)

    except ServiceBooking.DoesNotExist:
        return JsonResponse({'status': 'error', 'message': f'Booking #{booking_id} not found.'}, status=404)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@csrf_exempt
@require_POST
def confirm_booking_payment_api(request, booking_id):
    """
    Dedicated API to verify customer payment, mark service completed,
    credit net payout to Vendor Wallet, and settle SuperAdmin cut & GST.
    URL: /api/quick-services/bookings/<booking_id>/payment/confirm/
    Method: POST
    Header: Authorization: Bearer <token>
    Payload: {
        "payment_method": "upi_qr" | "cash_collected" | "online",
        "transaction_reference": str (optional),
        "amount_received": float (optional)
    }
    """
    user, err = _get_user_from_bearer_token(request)
    if err:
        return JsonResponse({'status': 'error', 'message': err}, status=401)

    try:
        data = _parse_api_request(request)
        payment_method = (data.get('payment_method') or request.POST.get('payment_method') or 'upi_qr').strip().lower()
        txn_ref = (data.get('transaction_reference') or request.POST.get('transaction_reference') or '').strip()

        with transaction.atomic():
            booking = ServiceBooking.objects.select_for_update().select_related('customer', 'vendor', 'quick_service').get(id=booking_id)

            if booking.vendor_id != user.id and not user.is_superuser:
                return JsonResponse({'status': 'error', 'message': 'Unauthorized to confirm payment for this booking.'}, status=403)

            # Idempotency check: if already paid, return current state
            if booking.payment_status == 'paid' and booking.status == 'completed':
                vw = VendorWallet.objects.filter(vendor=booking.vendor).first()
                return JsonResponse({
                    'status': 'success',
                    'message': 'This booking has already been completed and paid.',
                    'already_settled': True,
                    'booking_id': booking.id,
                    'booking_status': 'completed',
                    'payment_status': 'paid',
                    'wallet_balance': float(vw.available_balance if vw else 0.0)
                }, status=200)

            gs = GlobalSettings.objects.first()
            if not gs:
                gs = GlobalSettings.objects.create()

            base_amount = float(booking.total_amount or 0.0) + float(booking.additional_charges or 0.0)
            calc = gs.split_qs_final_total(base_amount)

            vendor_payout = Decimal(str(calc['vendor_payout'])).quantize(Decimal('0.01'))
            platform_comm = Decimal(str(calc['commission'])).quantize(Decimal('0.01'))
            cgst = Decimal(str(calc['cgst'])).quantize(Decimal('0.01'))
            sgst = Decimal(str(calc['sgst'])).quantize(Decimal('0.01'))
            flat_fee = Decimal(str(calc['flat_fee'])).quantize(Decimal('0.01'))
            total_customer_paid = Decimal(str(calc['customer_price'])).quantize(Decimal('0.01'))

            txn_ref = txn_ref or booking.transaction_reference or f"TXN_QS_{booking.id}_{random.randint(10000, 99999)}"

            # 1. Update Booking
            booking.status = 'completed'
            booking.payment_status = 'paid'
            booking.payment_method = payment_method
            booking.transaction_reference = txn_ref
            booking.completed_at = timezone.now()
            booking.save(update_fields=[
                'status', 'payment_status', 'payment_method',
                'transaction_reference', 'completed_at', 'updated_at'
            ])

            # 2. Credit Vendor Wallet
            vw, _ = VendorWallet.objects.get_or_create(vendor=booking.vendor)
            vw.available_balance = (vw.available_balance or Decimal('0.00')) + vendor_payout
            vw.total_earned = (vw.total_earned or Decimal('0.00')) + vendor_payout
            vw.save(update_fields=['available_balance', 'total_earned', 'updated_at'])

            # 3. Create Wallet Transaction Log
            service_name = booking.quick_service.title if booking.quick_service else booking.package_name
            WalletTransaction.objects.create(
                wallet=vw,
                amount=vendor_payout,
                transaction_type='credit',
                related_quick_service=booking.quick_service,
                description=f"Earnings for Booking #{booking.id}: {service_name}"
            )

            # 4. Record SuperAdmin Platform Revenue Ledger
            superadmin_revenue = platform_comm + cgst + sgst + flat_fee
            PlatformRevenueLedger.objects.create(
                related_booking=booking,
                related_quick_service=booking.quick_service,
                vendor=booking.vendor,
                vendor_payout=vendor_payout,
                platform_commission=platform_comm,
                cgst_collected=cgst,
                sgst_collected=sgst,
                flat_fee_collected=flat_fee,
                total_customer_paid=total_customer_paid,
                settled_at=timezone.now()
            )

        return JsonResponse({
            'status': 'success',
            'message': f'Payment verified! â‚¹{float(vendor_payout):,.2f} credited to your Vendor Wallet. â‚¹{float(superadmin_revenue):,.2f} platform fee & GST settled.',
            'booking_id': booking.id,
            'booking_status': 'completed',
            'payment_status': 'paid',
            'settlement': {
                'customer_paid': float(total_customer_paid),
                'credited_to_wallet': float(vendor_payout),
                'superadmin_commission': float(platform_comm),
                'cgst': float(cgst),
                'sgst': float(sgst),
                'superadmin_total': float(superadmin_revenue)
            },
            'wallet': {
                'new_available_balance': float(vw.available_balance),
                'total_earned': float(vw.total_earned)
            }
        }, status=200)

    except ServiceBooking.DoesNotExist:
        return JsonResponse({'status': 'error', 'message': f'Booking #{booking_id} not found.'}, status=404)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@csrf_exempt
def booking_payment_status_api(request, booking_id):
    """
    Dedicated API to poll the real-time payment and completion status of a booking.
    URL: /api/quick-services/bookings/<booking_id>/payment/status/
    Method: GET
    Header: Authorization: Bearer <token>
    """
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed. Use GET.'}, status=405)

    user, err = _get_user_from_bearer_token(request)
    if err:
        return JsonResponse({'status': 'error', 'message': err}, status=401)

    try:
        booking = ServiceBooking.objects.select_related('customer', 'vendor').get(id=booking_id)

        if user.id not in [booking.vendor_id, booking.customer_id] and not user.is_superuser:
            return JsonResponse({'status': 'error', 'message': 'Unauthorized to view payment status.'}, status=403)

        vw = VendorWallet.objects.filter(vendor=booking.vendor).first()
        wallet_balance = float(vw.available_balance) if vw else 0.0

        return JsonResponse({
            'status': 'success',
            'booking_id': booking.id,
            'booking_status': booking.status,
            'payment_status': booking.payment_status or 'pending',
            'is_paid': booking.payment_status == 'paid',
            'payment_method': booking.payment_method,
            'transaction_reference': booking.transaction_reference,
            'completed_at': booking.completed_at.strftime('%Y-%m-%d %H:%M:%S') if booking.completed_at else None,
            'wallet_balance': wallet_balance
        }, status=200)

    except ServiceBooking.DoesNotExist:
        return JsonResponse({'status': 'error', 'message': f'Booking #{booking_id} not found.'}, status=404)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@csrf_exempt
def vendor_wallet_balance_api(request):
    """
    Dedicated API to fetch real-time vendor wallet balance and financial earnings.
    URL: /api/vendor/wallet/balance/
    Method: GET
    Header: Authorization: Bearer <token>
    """
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed. Use GET.'}, status=405)

    user, err = _get_user_from_bearer_token(request)
    if err:
        return JsonResponse({'status': 'error', 'message': err}, status=401)

    try:
        vw, _ = VendorWallet.objects.get_or_create(vendor=user)
        recent_txns = WalletTransaction.objects.filter(wallet=vw).order_by('-created_at')[:5]

        txns_data = []
        for t in recent_txns:
            is_credit = t.transaction_type == 'credit'
            sign = '+' if is_credit else '-'
            txns_data.append({
                'id': f"TX-{t.id:05d}",
                'raw_id': t.id,
                'amount': float(t.amount),
                'amount_formatted': f"{sign}â‚¹{float(t.amount):,.2f}",
                'title': t.description or ('Earnings Credit' if is_credit else 'Payout Debit'),
                'type': t.transaction_type,
                'type_label': t.get_transaction_type_display(),
                'is_credit': is_credit,
                'description': t.description,
                'status': 'Settled',
                'date': t.created_at.strftime('%d %b %Y, %I:%M %p'),
                'formatted_date': t.created_at.strftime('%d %b %Y, %I:%M %p')
            })

        return JsonResponse({
            'status': 'success',
            'wallet': {
                'available_balance': float(vw.available_balance or 0.0),
                'available_balance_formatted': f"â‚¹{float(vw.available_balance or 0.0):,.2f}",
                'total_earned': float(vw.total_earned or 0.0),
                'total_earned_formatted': f"â‚¹{float(vw.total_earned or 0.0):,.2f}",
                'total_withdrawn': float(vw.total_withdrawn or 0.0),
                'total_withdrawn_formatted': f"â‚¹{float(vw.total_withdrawn or 0.0):,.2f}",
                'last_updated': vw.updated_at.strftime('%Y-%m-%d %H:%M:%S') if vw.updated_at else None,
            },
            'recent_transactions': txns_data
        }, status=200)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@csrf_exempt
def vendor_wallet_transactions_api(request):
    """
    Dedicated API to fetch paginated wallet transaction history.
    URL: /api/vendor/wallet/transactions/
    Method: GET
    Header: Authorization: Bearer <token>
    Query: type=credit|debit|all, limit=50
    """
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed. Use GET.'}, status=405)

    user, err = _get_user_from_bearer_token(request)
    if err:
        return JsonResponse({'status': 'error', 'message': err}, status=401)

    try:
        vw, _ = VendorWallet.objects.get_or_create(vendor=user)
        txns_qs = WalletTransaction.objects.filter(wallet=vw).order_by('-created_at')

        type_filter = request.GET.get('type', '').strip().lower()
        if type_filter and type_filter != 'all':
            txns_qs = txns_qs.filter(transaction_type=type_filter)

        try:
            limit = int(request.GET.get('limit', 50))
        except (ValueError, TypeError):
            limit = 50

        txns_qs = txns_qs[:limit]

        transactions_data = []
        for t in txns_qs:
            is_credit = t.transaction_type == 'credit'
            sign = '+' if is_credit else '-'
            transactions_data.append({
                'id': f"TX-{t.id:05d}",
                'raw_id': t.id,
                'amount': float(t.amount),
                'amount_formatted': f"{sign}â‚¹{float(t.amount):,.2f}",
                'title': t.description or ('Earnings Credit' if is_credit else 'Payout Debit'),
                'type': t.transaction_type,
                'type_label': t.get_transaction_type_display(),
                'is_credit': is_credit,
                'description': t.description,
                'status': 'Settled',
                'date': t.created_at.strftime('%d %b %Y, %I:%M %p'),
                'formatted_date': t.created_at.strftime('%d %b %Y, %I:%M %p'),
                'related_service_id': t.related_quick_service_id,
                'created_at': t.created_at.isoformat(),
            })

        return JsonResponse({
            'status': 'success',
            'available_balance': float(vw.available_balance or 0.0),
            'count': len(transactions_data),
            'transactions': transactions_data
        }, status=200)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)



@csrf_exempt
def add_subcategory_api(request):
    if not request.user.is_authenticated or not request.user.is_superuser:
        return JsonResponse({'success': False, 'error': 'Unauthorized'})
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            cat_id = data.get('category_id')
            name = data.get('name')
            status = data.get('status', 'active')
            if not cat_id or not name:
                return JsonResponse({'success': False, 'error': 'Category ID and Name are required'})
            
            category = Category.objects.get(id=cat_id)
            raw_gender = data.get('gender', 'women' if category.is_beauty else 'all')
            s_gender = raw_gender if raw_gender in ['women', 'men'] else ('women' if category.is_beauty else 'all')
            subcat = SubCategory.objects.create(category=category, name=name, gender=s_gender, status=status)
            return JsonResponse({'success': True, 'subcategory': {'id': subcat.id, 'name': subcat.name, 'status': subcat.status}})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)})
    return JsonResponse({'success': False, 'error': 'Invalid method'})

@csrf_exempt
def update_subcategory_api(request):
    if not request.user.is_authenticated or not request.user.is_superuser:
        return JsonResponse({'success': False, 'error': 'Unauthorized'})
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            subcat_id = data.get('id')
            if not subcat_id:
                return JsonResponse({'success': False, 'error': 'ID is required'})
            
            subcat = SubCategory.objects.get(id=subcat_id)
            if 'name' in data: subcat.name = data['name']
            if 'status' in data: subcat.status = data['status']
            if 'gender' in data: subcat.gender = data['gender']
            subcat.save()
            return JsonResponse({'success': True, 'subcategory': {'id': subcat.id, 'name': subcat.name, 'status': subcat.status}})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)})
    return JsonResponse({'success': False, 'error': 'Invalid method'})

@csrf_exempt
def delete_subcategory_api(request):
    if not request.user.is_authenticated or not request.user.is_superuser:
        return JsonResponse({'success': False, 'error': 'Unauthorized'})
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            subcat_id = data.get('id')
            SubCategory.objects.filter(id=subcat_id).delete()
            return JsonResponse({'success': True})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)})
    return JsonResponse({'success': False, 'error': 'Invalid method'})

@csrf_exempt
def add_category_field_api(request):
    return JsonResponse({'success': True, 'message': 'Dynamic category fields are deprecated.'})

@csrf_exempt
def update_category_field_api(request):
    return JsonResponse({'success': True, 'message': 'Dynamic category fields are deprecated.'})

@csrf_exempt
def delete_category_field_api(request):
    return JsonResponse({'success': True, 'message': 'Dynamic category fields are deprecated.'})

@csrf_exempt
def category_details_api(request, category_id):
    if not request.user.is_authenticated or not request.user.is_superuser:
        return JsonResponse({'success': False, 'error': 'Unauthorized'})
    try:
        category = Category.objects.get(id=category_id)
        subcats = list(category.subcategories.values('id', 'name', 'status'))
        cat_img = _build_absolute_image_url(request, category.image, category.image_url)
        return JsonResponse({
            'success': True,
            'category': {
                'id': category.id,
                'name': category.name,
                'service_type': category.service_type,
                'status': category.status,
                'icon_class': category.icon_class,
                'icon_color': category.icon_color,
                'image': cat_img,
                'image_url': cat_img,
            },
            'subcategories': subcats,
            'fields': []
        })
    except Category.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Category not found'})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})


@csrf_exempt
def user_profile_api(request):
    """
    API for a User (Customer) to get their profile.
    URL: /api/user/profile/
    Method: GET
    Header: Authorization: Bearer <token>
    """
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

    user, err = _get_user_from_bearer_token(request)
    if err:
        return JsonResponse({'status': 'error', 'message': err}, status=401)
    
    try:
        profile = user.user_profile
    except Exception:
        profile = UserProfile.objects.create(user=user)

    profile_img_url = ""
    if profile.profile_image:
        profile_img_url = _build_absolute_image_url(request, profile.profile_image)

    return JsonResponse({
        'status': 'success',
        'profile': {
            'user_id': user.id,
            'user_code': f'USR{user.id:03d}',
            'name': user.get_full_name() or user.first_name or user.username,
            'first_name': user.first_name,
            'last_name': user.last_name,
            'email': user.email,
            'phone_number': profile.phone_number or '',
            'city': profile.city or '',
            'state': profile.state or '',
            'role': user.role,
            'profile_image': profile_img_url,
        }
    })


@csrf_exempt
def user_update_profile_api(request):
    """
    API for a User (Customer) to update their profile.
    URL: /api/user/profile/update/
    Method: POST (multipart/form-data for image upload)
    Header: Authorization: Bearer <token>
    """
    if request.method not in ['POST', 'PUT']:
        return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

    user, err = _get_user_from_bearer_token(request)
    if err:
        return JsonResponse({'status': 'error', 'message': err}, status=401)
    
    data = _parse_api_request(request)
    
    try:
        profile = user.user_profile
    except Exception:
        profile = UserProfile.objects.create(user=user)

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
    
    profile_img_url = ""
    if profile.profile_image:
        profile_img_url = _build_absolute_image_url(request, profile.profile_image)

    return JsonResponse({
        'status': 'success',
        'message': 'Profile updated successfully',
        'profile': {
            'user_id': user.id,
            'user_code': f'USR{user.id:03d}',
            'name': user.get_full_name() or user.first_name or user.username,
            'first_name': user.first_name,
            'last_name': user.last_name,
            'email': user.email,
            'phone_number': profile.phone_number or '',
            'city': profile.city or '',
            'state': profile.state or '',
            'role': user.role,
            'profile_image': profile_img_url,
        }
    })


# CUSTOMER DASHBOARD & SERVICE PROVIDER KYC APIS

@csrf_exempt
def user_dashboard_api(request):
    """
    API for Customer Dashboard Data
    URL: /api/user/dashboard/
    Method: GET
    Header: Authorization: Bearer <token>
    """
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed. Use GET.'}, status=405)

    user, err = _get_user_from_bearer_token(request)
    if err:
        return JsonResponse({'status': 'error', 'message': err}, status=401)

    if user.role not in ('USER', 'CUSTOMER', 'ADMIN') and not user.is_superuser:
        return JsonResponse({'status': 'error', 'message': 'Access denied. Only customers can access user dashboard.'}, status=403)

    try:
        from django.db.models import Sum
        from .models import ServiceBooking, ProductOrder

        user_bookings = ServiceBooking.objects.filter(customer=user)
        user_orders = ProductOrder.objects.filter(customer=user)

        active_bookings_count = user_bookings.filter(status__in=['pending', 'assigned', 'accepted', 'heading', 'in_progress']).count()
        completed_bookings_count = user_bookings.filter(status='completed').count()
        active_orders_count = user_orders.exclude(order_status__in=['DELIVERED', 'CANCELLED', 'RETURNED']).count()
        completed_orders_count = user_orders.filter(order_status='DELIVERED').count()

        bookings_spent = user_bookings.filter(status='completed').aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')
        orders_spent = user_orders.filter(payment_status='PAID').aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')
        total_spent = float(bookings_spent + orders_spent)

        recent_bookings_qs = user_bookings.select_related('vendor', 'quick_service').order_by('-created_at')[:5]
        recent_bookings_data = []
        for b in recent_bookings_qs:
            vendor_name = (b.vendor.get_full_name() or b.vendor.username) if b.vendor else 'Unassigned'
            recent_bookings_data.append({
                'id': b.id,
                'booking_number': b.booking_number,
                'service_title': b.quick_service.title if b.quick_service else 'Service',
                'package_name': b.package_name,
                'vendor_name': vendor_name,
                'total_amount': float(b.total_amount),
                'scheduled_date': str(b.scheduled_date),
                'status': b.status,
                'payment_status': b.payment_status,
                'created_at': b.created_at.strftime("%Y-%m-%d %H:%M:%S")
            })

        return JsonResponse({
            'status': 'success',
            'data': {
                'active_bookings_count': active_bookings_count,
                'completed_bookings_count': completed_bookings_count,
                'active_orders_count': active_orders_count,
                'completed_orders_count': completed_orders_count,
                'total_spent': total_spent,
                'recent_bookings': recent_bookings_data,
            }
        })
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)




@csrf_exempt
def vendor_kyc_submit_api(request):
    """
    API for Vendor to Submit KYC Documents
    URL: /api/vendor/kyc/submit/
    Method: POST (multipart/form-data)
    Header: Authorization: Bearer <token>
    """
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed. Use POST.'}, status=405)

    user, err = _get_user_from_bearer_token(request)
    if err:
        return JsonResponse({'status': 'error', 'message': err}, status=401)

    if user.role not in PROVIDER_ROLES and not user.is_superuser:
        return JsonResponse({'status': 'error', 'message': 'Access denied. Only service providers can submit KYC.'}, status=403)

    try:
        from .models import VendorKYC

        data = _parse_api_request(request)
        id_type = (data.get('id_type') or request.POST.get('id_type') or '').strip().lower()
        id_number = (data.get('id_number') or request.POST.get('id_number') or '').strip()

        valid_id_types = ['aadhaar', 'pan', 'voter_id']
        if not id_type:
            return JsonResponse({'status': 'error', 'message': "Field 'id_type' is required (aadhaar, pan, voter_id)."}, status=400)
        if id_type not in valid_id_types:
            return JsonResponse({'status': 'error', 'message': f"Invalid 'id_type'. Must be one of: {', '.join(valid_id_types)}."}, status=400)
        if not id_number:
            return JsonResponse({'status': 'error', 'message': "Field 'id_number' is required."}, status=400)

        if id_type == 'aadhaar':
            clean_aadhaar = re.sub(r'\D', '', id_number)
            if len(clean_aadhaar) != 12:
                return JsonResponse({'status': 'error', 'message': "Aadhaar number must be exactly 12 digits."}, status=400)
            id_number = clean_aadhaar

        kyc = VendorKYC.objects.filter(vendor=user).first()

        # If new KYC submission, id_document_front is required
        if not kyc and 'id_document_front' not in request.FILES:
            return JsonResponse({'status': 'error', 'message': "File 'id_document_front' is required for initial KYC submission."}, status=400)

        if not kyc:
            kyc = VendorKYC(vendor=user)

        kyc.id_type = id_type
        kyc.id_number = id_number
        kyc.status = 'pending'
        kyc.admin_notes = ''
        kyc.submitted_at = timezone.now()
        kyc.reviewed_at = None
        kyc.reviewed_by = None

        if 'id_document_front' in request.FILES:
            kyc.id_document_front = request.FILES['id_document_front']
        if 'id_document_back' in request.FILES:
            kyc.id_document_back = request.FILES['id_document_back']
        if 'business_license' in request.FILES:
            kyc.business_license = request.FILES['business_license']
        if 'gst_certificate' in request.FILES:
            kyc.gst_certificate = request.FILES['gst_certificate']

        kyc.save()

        return JsonResponse({
            'status': 'success',
            'message': 'KYC documents submitted for review successfully',
            'data': {
                'kyc_id': kyc.id,
                'status': kyc.status
            }
        }, status=200 if kyc.id else 201)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@csrf_exempt
def vendor_kyc_status_api(request):
    """
    API for Vendor to Check KYC Verification Status
    URL: /api/vendor/kyc/status/
    Method: GET
    Header: Authorization: Bearer <token>
    """
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed. Use GET.'}, status=405)

    user, err = _get_user_from_bearer_token(request)
    if err:
        return JsonResponse({'status': 'error', 'message': err}, status=401)

    if user.role not in PROVIDER_ROLES and not user.is_superuser:
        return JsonResponse({'status': 'error', 'message': 'Access denied. Only service providers can view KYC status.'}, status=403)

    try:
        from .models import VendorKYC

        kyc = VendorKYC.objects.filter(vendor=user).first()
        if not kyc:
            return JsonResponse({
                'status': 'success',
                'data': {
                    'has_kyc': False,
                    'kyc_status': 'not_submitted',
                    'id_type': None,
                    'id_number': None,
                    'submitted_at': None,
                    'reviewed_at': None,
                    'admin_notes': None,
                    'id_document_front': '',
                    'id_document_back': '',
                    'business_license': '',
                    'gst_certificate': ''
                }
            })

        front_url = _build_absolute_image_url(request, kyc.id_document_front) if kyc.id_document_front else ''
        back_url = _build_absolute_image_url(request, kyc.id_document_back) if kyc.id_document_back else ''
        license_url = _build_absolute_image_url(request, kyc.business_license) if kyc.business_license else ''
        gst_url = _build_absolute_image_url(request, kyc.gst_certificate) if kyc.gst_certificate else ''

        return JsonResponse({
            'status': 'success',
            'data': {
                'has_kyc': True,
                'kyc_id': kyc.id,
                'kyc_status': kyc.status,
                'id_type': kyc.id_type,
                'id_number': kyc.id_number,
                'submitted_at': kyc.submitted_at.strftime("%Y-%m-%d %H:%M:%S") if kyc.submitted_at else None,
                'reviewed_at': kyc.reviewed_at.strftime("%Y-%m-%d %H:%M:%S") if kyc.reviewed_at else None,
                'admin_notes': kyc.admin_notes or '',
                'id_document_front': front_url,
                'id_document_back': back_url,
                'business_license': license_url,
                'gst_certificate': gst_url
            }
        })
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


# SERVICE PROVIDER PAYOUTS & DISPUTES APIS

@csrf_exempt
def vendor_payout_request_api(request):
    """
    API for Vendor to Request Wallet Payout / Withdrawal
    URL: /api/vendor/wallet/payout/request/
    Method: POST
    Header: Authorization: Bearer <token>
    """
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed. Use POST.'}, status=405)

    user, err = _get_user_from_bearer_token(request)
    if err:
        return JsonResponse({'status': 'error', 'message': err}, status=401)

    if user.role not in PROVIDER_ROLES and not user.is_superuser:
        return JsonResponse({'status': 'error', 'message': 'Access denied. Only service providers can request payouts.'}, status=403)

    try:
        from .wallet_services import request_payout
        from .models import PayoutRequest

        data = _parse_api_request(request)

        # Check for existing pending request
        if PayoutRequest.objects.filter(vendor=user, status='pending').exists():
            return JsonResponse({
                'status': 'error',
                'message': 'You already have a pending payout request currently under review.'
            }, status=400)

        raw_amount = data.get('amount') or request.POST.get('amount')
        if not raw_amount:
            return JsonResponse({'status': 'error', 'message': "Field 'amount' is required."}, status=400)

        try:
            amount = Decimal(str(raw_amount).strip())
            if amount <= Decimal('0.00'):
                return JsonResponse({'status': 'error', 'message': 'Payout amount must be greater than zero.'}, status=400)
        except Exception:
            return JsonResponse({'status': 'error', 'message': 'Invalid amount value.'}, status=400)

        payout_method = (data.get('payout_method') or request.POST.get('payout_method') or '').strip().lower()
        if payout_method not in ['bank', 'upi']:
            return JsonResponse({'status': 'error', 'message': "Field 'payout_method' must be 'bank' or 'upi'."}, status=400)

        account_holder_name = (data.get('account_holder_name') or request.POST.get('account_holder_name') or '').strip()
        account_number = (data.get('account_number') or request.POST.get('account_number') or '').strip()
        ifsc_code = (data.get('ifsc_code') or request.POST.get('ifsc_code') or '').strip()
        bank_name = (data.get('bank_name') or request.POST.get('bank_name') or '').strip()
        upi_id = (data.get('upi_id') or request.POST.get('upi_id') or '').strip()

        success, result = request_payout(
            vendor=user,
            amount=amount,
            payout_method=payout_method,
            account_holder_name=account_holder_name,
            account_number=account_number,
            ifsc_code=ifsc_code,
            bank_name=bank_name,
            upi_id=upi_id
        )

        if not success:
            return JsonResponse({'status': 'error', 'message': result}, status=400)

        payout = result
        return JsonResponse({
            'status': 'success',
            'message': 'Payout request submitted successfully',
            'data': {
                'request_id': payout.id,
                'amount': float(payout.amount),
                'payout_method': payout.payout_method,
                'status': payout.status
            }
        }, status=201)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@csrf_exempt
def vendor_payout_history_api(request):
    """
    API for Vendor to List Payout Request History
    URL: /api/vendor/wallet/payout/history/
    Method: GET
    Header: Authorization: Bearer <token>
    """
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed. Use GET.'}, status=405)

    user, err = _get_user_from_bearer_token(request)
    if err:
        return JsonResponse({'status': 'error', 'message': err}, status=401)

    if user.role not in PROVIDER_ROLES and not user.is_superuser:
        return JsonResponse({'status': 'error', 'message': 'Access denied. Only service providers can view payout history.'}, status=403)

    try:
        from .models import PayoutRequest

        payouts = PayoutRequest.objects.filter(vendor=user).order_by('-requested_at')
        data_list = []
        for p in payouts:
            data_list.append({
                'id': p.id,
                'amount': float(p.amount),
                'payout_method': p.payout_method,
                'account_number': p.account_number or '',
                'upi_id': p.upi_id or '',
                'status': p.status,
                'bank_reference_number': p.bank_reference_number or '',
                'admin_remarks': p.admin_remarks or '',
                'requested_at': p.requested_at.strftime("%Y-%m-%d %H:%M:%S"),
                'processed_at': p.processed_at.strftime("%Y-%m-%d %H:%M:%S") if p.processed_at else None
            })

        return JsonResponse({
            'status': 'success',
            'count': len(data_list),
            'data': data_list
        })
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@csrf_exempt
def dispute_create_api(request):
    """
    API to File / Raise a Dispute Ticket
    URL: /api/disputes/create/
    Method: POST (multipart/form-data)
    Header: Authorization: Bearer <token>
    """
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed. Use POST.'}, status=405)

    user, err = _get_user_from_bearer_token(request)
    if err:
        return JsonResponse({'status': 'error', 'message': err}, status=401)

    try:
        from .models import DisputeTicket, QuickService

        data = _parse_api_request(request)
        subject = (data.get('subject') or request.POST.get('subject') or '').strip()
        description = (data.get('description') or request.POST.get('description') or '').strip()
        category = (data.get('category') or request.POST.get('category') or 'quality').strip().lower()
        priority = (data.get('priority') or request.POST.get('priority') or 'medium').strip().lower()

        if not subject:
            return JsonResponse({'status': 'error', 'message': "Field 'subject' is required."}, status=400)
        if not description:
            return JsonResponse({'status': 'error', 'message': "Field 'description' is required."}, status=400)

        valid_categories = ['payment', 'quality', 'noshow', 'behavior', 'delay', 'platform', 'other']
        if category not in valid_categories:
            category = 'other'

        valid_priorities = ['low', 'medium', 'high', 'urgent']
        if priority not in valid_priorities:
            priority = 'medium'

        # Optional target objects
        against_user = None
        against_user_id = data.get('against_user_id') or request.POST.get('against_user_id')
        if against_user_id:
            against_user = User.objects.filter(id=against_user_id).first()

        quick_service = None
        qs_id = data.get('quick_service_id') or request.POST.get('quick_service_id')
        if qs_id:
            quick_service = QuickService.objects.filter(id=qs_id).first()
            if quick_service and not against_user:
                against_user = quick_service.vendor

        booking_id = data.get('booking_id') or request.POST.get('booking_id')
        if booking_id and not against_user:
            bk = ServiceBooking.objects.filter(id=booking_id).first()
            if bk:
                against_user = bk.vendor if user == bk.customer else bk.customer
                if not quick_service:
                    quick_service = bk.quick_service

        ticket = DisputeTicket(
            raised_by=user,
            against_user=against_user,
            quick_service=quick_service,
            category=category,
            priority=priority,
            subject=subject,
            description=description,
            status='open'
        )

        if 'evidence_image' in request.FILES:
            ticket.evidence_image = request.FILES['evidence_image']

        ticket.save()

        return JsonResponse({
            'status': 'success',
            'message': 'Dispute ticket created successfully',
            'data': {
                'ticket_id': ticket.ticket_id,
                'status': ticket.status
            }
        }, status=201)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@csrf_exempt
def dispute_list_api(request):
    """
    API to List User's Dispute Tickets
    URL: /api/disputes/
    Method: GET
    Header: Authorization: Bearer <token>
    """
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed. Use GET.'}, status=405)

    user, err = _get_user_from_bearer_token(request)
    if err:
        return JsonResponse({'status': 'error', 'message': err}, status=401)

    try:
        from .models import DisputeTicket

        if user.is_superuser or user.role == 'ADMIN':
            tickets = DisputeTicket.objects.all().select_related('raised_by', 'against_user', 'quick_service').order_by('-created_at')
        else:
            tickets = DisputeTicket.objects.filter(
                Q(raised_by=user) | Q(against_user=user)
            ).select_related('raised_by', 'against_user', 'quick_service').order_by('-created_at')

        tickets_list = []
        for t in tickets:
            tickets_list.append({
                'ticket_id': t.ticket_id,
                'subject': t.subject,
                'category': t.category,
                'status': t.status,
                'priority': t.priority,
                'related_item': t.related_item_label,
                'created_at': t.created_at.strftime("%Y-%m-%d %H:%M:%S")
            })

        return JsonResponse({
            'status': 'success',
            'count': len(tickets_list),
            'data': tickets_list
        })
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@csrf_exempt
def dispute_detail_api(request, ticket_id):
    """
    API for Dispute Ticket Detail and Conversation Thread
    URL: /api/disputes/<ticket_id>/
    Method: GET
    Header: Authorization: Bearer <token>
    """
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed. Use GET.'}, status=405)

    user, err = _get_user_from_bearer_token(request)
    if err:
        return JsonResponse({'status': 'error', 'message': err}, status=401)

    try:
        from .models import DisputeTicket

        ticket = DisputeTicket.objects.filter(ticket_id__iexact=str(ticket_id).strip()).select_related(
            'raised_by', 'against_user', 'quick_service'
        ).first()

        if not ticket:
            return JsonResponse({'status': 'error', 'message': 'Dispute ticket not found.'}, status=404)

        # Authorization: user must be participant or admin
        if not (user.is_superuser or user.role == 'ADMIN' or ticket.raised_by == user or ticket.against_user == user):
            return JsonResponse({'status': 'error', 'message': 'Access denied to this dispute ticket.'}, status=403)

        evidence_url = _build_absolute_image_url(request, ticket.evidence_image) if ticket.evidence_image else ''

        # Messages thread
        messages = []
        for m in ticket.messages.all().select_related('sender').order_by('created_at'):
            att_url = _build_absolute_image_url(request, m.attachment) if m.attachment else ''
            sender_name = m.sender.get_full_name() or m.sender.username
            messages.append({
                'id': m.id,
                'sender_id': m.sender.id,
                'sender_name': sender_name,
                'sender_role': m.sender.role,
                'is_me': (m.sender == user),
                'message': m.message,
                'attachment_url': att_url,
                'created_at': m.created_at.strftime("%Y-%m-%d %H:%M:%S")
            })

        against_user_data = None
        if ticket.against_user:
            against_user_data = {
                'id': ticket.against_user.id,
                'name': ticket.against_user.get_full_name() or ticket.against_user.username,
                'role': ticket.against_user.role
            }

        qs_data = None
        if ticket.quick_service:
            qs_data = {
                'id': ticket.quick_service.id,
                'title': ticket.quick_service.title
            }

        return JsonResponse({
            'status': 'success',
            'data': {
                'ticket_id': ticket.ticket_id,
                'subject': ticket.subject,
                'description': ticket.description,
                'category': ticket.category,
                'status': ticket.status,
                'priority': ticket.priority,
                'raised_by': {
                    'id': ticket.raised_by.id,
                    'name': ticket.raised_by.get_full_name() or ticket.raised_by.username,
                    'role': ticket.raised_by.role
                },
                'against_user': against_user_data,
                'related_quick_service': qs_data,
                'evidence_image_url': evidence_url,
                'resolution_notes': ticket.resolution_notes or '',
                'created_at': ticket.created_at.strftime("%Y-%m-%d %H:%M:%S"),
                'resolved_at': ticket.resolved_at.strftime("%Y-%m-%d %H:%M:%S") if ticket.resolved_at else None,
                'messages': messages
            }
        })
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@csrf_exempt
def dispute_message_api(request, ticket_id):
    """
    API to Post a Message / Reply to a Dispute Ticket
    URL: /api/disputes/<ticket_id>/message/
    Method: POST (multipart/form-data)
    Header: Authorization: Bearer <token>
    """
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed. Use POST.'}, status=405)

    user, err = _get_user_from_bearer_token(request)
    if err:
        return JsonResponse({'status': 'error', 'message': err}, status=401)

    try:
        from .models import DisputeTicket, DisputeMessage

        ticket = DisputeTicket.objects.filter(ticket_id__iexact=str(ticket_id).strip()).first()
        if not ticket:
            return JsonResponse({'status': 'error', 'message': 'Dispute ticket not found.'}, status=404)

        if not (user.is_superuser or user.role == 'ADMIN' or ticket.raised_by == user or ticket.against_user == user):
            return JsonResponse({'status': 'error', 'message': 'Access denied to post messages on this ticket.'}, status=403)

        data = _parse_api_request(request)
        msg_text = (data.get('message') or request.POST.get('message') or '').strip()
        if not msg_text and 'attachment' not in request.FILES:
            return JsonResponse({'status': 'error', 'message': "Field 'message' or an attachment is required."}, status=400)

        msg = DisputeMessage(
            ticket=ticket,
            sender=user,
            message=msg_text
        )
        if 'attachment' in request.FILES:
            msg.attachment = request.FILES['attachment']
        msg.save()

        # If ticket was closed, reopen if participant replies
        if ticket.status == 'closed' and not (user.is_superuser or user.role == 'ADMIN'):
            ticket.status = 'investigating'
            ticket.save(update_fields=['status'])

        return JsonResponse({
            'status': 'success',
            'message': 'Message added to dispute successfully',
            'data': {
                'message_id': msg.id,
                'created_at': msg.created_at.strftime("%Y-%m-%d %H:%M:%S")
            }
        }, status=201)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)






# PHASE 3 APIS: SERVICE PROVIDER EARNINGS SUMMARY

@csrf_exempt
def vendor_earnings_summary_api(request):
    """
    API for Service Provider Detailed Earnings Summary & Financial Breakdown
    URL: /api/vendor/earnings/
    Method: GET
    Header: Authorization: Bearer <token>
    """
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed. Use GET.'}, status=405)

    user, err = _get_user_from_bearer_token(request)
    if err:
        return JsonResponse({'status': 'error', 'message': err}, status=401)

    if user.role not in PROVIDER_ROLES and not user.is_superuser:
        return JsonResponse({'status': 'error', 'message': 'Access denied. Only service providers can view earnings.'}, status=403)

    try:
        from django.db.models import Sum, Count
        from datetime import datetime
        from .wallet_services import get_or_create_wallet
        from .models import PlatformRevenueLedger, ServiceBooking, WalletTransaction

        wallet = get_or_create_wallet(user)

        # Totals from PlatformRevenueLedger
        ledgers = PlatformRevenueLedger.objects.filter(vendor=user)
        ledger_totals = ledgers.aggregate(
            total_comm=Sum('platform_commission'),
            total_cgst=Sum('cgst_collected'),
            total_sgst=Sum('sgst_collected'),
            total_payout=Sum('vendor_payout')
        )

        total_commission_paid = float(ledger_totals['total_comm'] or Decimal('0.00'))
        total_tax_paid = float((ledger_totals['total_cgst'] or Decimal('0.00')) + (ledger_totals['total_sgst'] or Decimal('0.00')))

        wallet_earned = float(wallet.total_earned or Decimal('0.00'))
        ledger_earned = float(ledger_totals['total_payout'] or Decimal('0.00'))
        total_earned = max(wallet_earned, ledger_earned)

        completed_services_count = ServiceBooking.objects.filter(vendor=user, status='completed').count()
        average_booking_value = round(total_earned / completed_services_count, 2) if completed_services_count > 0 else 0.0

        # Monthly breakdown for last 6 months
        monthly_breakdown = []
        now = timezone.now()
        for i in range(5, -1, -1):
            m = now.month - i
            y = now.year
            while m <= 0:
                m += 12
                y -= 1

            month_start = datetime(y, m, 1, 0, 0, 0)
            if m == 12:
                month_end = datetime(y + 1, 1, 1, 0, 0, 0)
            else:
                month_end = datetime(y, m + 1, 1, 0, 0, 0)

            if timezone.is_aware(now):
                month_start = timezone.make_aware(month_start)
                month_end = timezone.make_aware(month_end)

            month_ledgers = ledgers.filter(settled_at__gte=month_start, settled_at__lt=month_end)
            m_totals = month_ledgers.aggregate(
                earned=Sum('vendor_payout'),
                commission=Sum('platform_commission'),
                count=Count('id')
            )

            m_earned = float(m_totals['earned'] or Decimal('0.00'))
            if m_earned == 0.0:
                w_txns = WalletTransaction.objects.filter(
                    wallet=wallet,
                    transaction_type='credit',
                    created_at__gte=month_start,
                    created_at__lt=month_end
                ).aggregate(total=Sum('amount'), count=Count('id'))
                m_earned = float(w_txns['total'] or Decimal('0.00'))
                m_count = w_txns['count'] or 0
            else:
                m_count = m_totals['count'] or 0

            monthly_breakdown.append({
                'month': month_start.strftime("%b %Y"),
                'year_month': month_start.strftime("%Y-%m"),
                'earned': m_earned,
                'bookings_count': m_count,
                'commission': float(m_totals['commission'] or Decimal('0.00'))
            })

        # Recent wallet transactions (last 5)
        recent_txns = []
        for t in WalletTransaction.objects.filter(wallet=wallet).order_by('-created_at')[:5]:
            recent_txns.append({
                'id': t.id,
                'amount': float(t.amount),
                'transaction_type': t.transaction_type,
                'description': t.description,
                'created_at': t.created_at.strftime("%Y-%m-%d %H:%M:%S")
            })

        return JsonResponse({
            'status': 'success',
            'data': {
                'available_balance': float(wallet.available_balance or Decimal('0.00')),
                'total_earned': total_earned,
                'total_withdrawn': float(wallet.total_withdrawn or Decimal('0.00')),
                'total_commission_paid': total_commission_paid,
                'total_tax_paid': total_tax_paid,
                'completed_bookings_count': completed_services_count,
                'completed_services_count': completed_services_count,
                'average_booking_value': average_booking_value,
                'monthly_breakdown': monthly_breakdown,
                'recent_transactions': recent_txns
            }
        })
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)









