"""Scoped React preview API. Explicit serializers; never exposes entire model rows.
Uses existing HTML handlers for eligible operations to preserve existing behavior.
Unresolved financial mutations remain blocked; documented dispatch uses existing JSON handlers with stricter portal guards.
"""
from functools import wraps
from decimal import Decimal, InvalidOperation
from django.contrib.auth import authenticate, login, logout
from django.contrib.messages import get_messages
from django.contrib.messages import constants as levels
from django.core.exceptions import ValidationError, ObjectDoesNotExist
from django.core.paginator import Page, Paginator
from django.db import transaction, IntegrityError
from django.db.models import Model, QuerySet
from django.http import JsonResponse, Http404
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST
from django.views.decorators.cache import never_cache
from django.middleware.csrf import get_token
from django import forms
from . import models as m

# Narrow preview access pending owner approval of staff/territory rules.
def allowed(user):
    return user.is_authenticated and user.is_active and user.is_superuser

def error(message, status=400):
    return JsonResponse({'status':'error','message':message}, status=status)

@never_cache
@require_GET
@ensure_csrf_cookie
def session(request):
    return JsonResponse({'status':'success','authenticated':allowed(request.user),
        'username':request.user.username if allowed(request.user) else None,
        'csrf_token':get_token(request)})

@never_cache
@require_POST
@csrf_protect
def sign_in(request):
    user=authenticate(request, username=request.POST.get('username'), password=request.POST.get('password'))
    if not user or not allowed(user):
        return error('Invalid credentials or preview access denied.',403)
    login(request,user)
    return JsonResponse({'status':'success','csrf_token':get_token(request)})

@never_cache
@require_POST
@csrf_protect
def sign_out(request):
    logout(request)
    return JsonResponse({'status':'success'})

FIELDS={
 'CustomUser':'id username first_name last_name email is_active role date_joined',
 'CustomerAddress':'id title address_line_1 address_line_2 city state pincode is_default',
 'ProductCategory':'id name slug description icon_class status product_count',
 'ProductSubCategory':'id category_id name slug status',
 'Product':'id title category_id subcategory_id brand description mrp_price sale_price stock_quantity sku unit status',
 'ProductOrder':'id order_number customer_name customer_phone delivery_address_text delivery_city delivery_state delivery_pincode items_subtotal coupon_discount delivery_fee total_amount payment_method payment_status order_status delivery_assignment_status created_at delivery_partner_id',
 'OrderItem':'id product_title product_image unit_price quantity total_price',
 'Coupon':'id code discount_type discount_value min_order_amount valid_until is_active usage_count',
 'ReturnRequest':'id order_id reason status refund_amount admin_notes created_at',
 'Category':'id name service_type status service_count',
 'QuickService':'id title category_id vendor_id base_price duration delivery_mode gender status description',
 'ServiceBooking':'id booking_number service_title package_name total_amount scheduled_date time_slot status payment_status payment_method service_address vendor_id rejection_reason created_at',
 'ServiceTimeSlot':'id label start_time end_time order is_active',
 'DeliveryPartnerProfile':'id user_id partner_code phone_number vehicle_type vehicle_number city current_status is_verified is_online total_deliveries rating total_earnings',
 'PayoutRequest':'id amount payout_method status requested_at processed_at',
 'GlobalSettings':'qs_commission_percent platform_commission_percent platform_flat_fee cgst_percent sgst_percent qs_flat_fee qs_cgst_percent qs_sgst_percent qs_tax_mode',
}
CONTEXT={
 'dashboard':'total_customers total_orders total_service_bookings total_revenue',
 'customers':'customers q status_filter total_count', 'customer_detail':'customer addresses orders bookings',
 'ecom_categories':'categories','ecom_category_form':'mode category', 'ecom_subcategory_form':'mode sub categories',
 'ecom_products':'products categories q selected_category stock_status total_count','ecom_product_form':'mode product categories subcategories',
 'ecom_orders':'orders status_filter q total_count','ecom_order_detail':'order items available_riders',
 'ecom_coupons':'coupons','ecom_coupon_form':'mode coupon','ecom_returns':'returns',
 'service_categories':'categories','service_category_form':'mode category','service_catalog':'services categories q selected_category',
 'service_catalog_form':'mode service categories providers','service_providers':'providers q status_filter',
 'service_bookings':'bookings status_filter available_providers','service_time_slots':'slots','service_time_slot_form':'mode slot',
 'delivery_partners':'partners q status_filter','delivery_assignments':'orders riders','delivery_tracking':'deliveries',
 'payments':'paid_orders paid_services q method','commissions':'settings_obj','payouts':'payouts q status_filter method_filter total_paid_out pending_count pending_amount rejected_count',
 'reports':'ecom_total services_total grand_total orders_count delivered_count bookings_count completed_bookings start_date end_date',
}

def name(user):
    return (user.get_full_name() or user.username) if user else None

_IMG_EXTS = ('.jpg', '.jpeg', '.png', '.webp', '.gif', '.bmp')

def _serialize_provider_kyc(obj, vendor):
    """Return profile and KYC metadata/document URLs for a service provider user."""
    kyc = getattr(obj, 'kyc_document', None)
    docs = []
    if kyc:
        for key, label in (
            ('id_document_front', 'ID document (front)'),
            ('id_document_back', 'ID document (back)'),
            ('business_license', 'Business license'),
            ('gst_certificate', 'GST certificate'),
        ):
            field = getattr(kyc, key, None)
            if field and getattr(field, 'name', ''):
                fname = field.name.lower()
                docs.append({
                    'key': key,
                    'label': label,
                    'url': field.url,
                    'is_image': fname.endswith(_IMG_EXTS),
                })
    img_field = (vendor.image or vendor.profile_image) if vendor else None
    if not (img_field and getattr(img_field, 'name', '')):
        user_profile = getattr(obj, 'user_profile', None)
        img_field = getattr(user_profile, 'profile_image', None)
    img_url = img_field.url if (img_field and getattr(img_field, 'name', '')) else None
    kyc_status = kyc.status if kyc else 'not_submitted'
    return {
        'vendor_code': getattr(vendor, 'vendor_code', None) if vendor else None,
        'company_name': getattr(vendor, 'company_name', None) if vendor else None,
        'location': getattr(vendor, 'location', None) if vendor else None,
        'city': getattr(vendor, 'city', None) if vendor else None,
        'address': getattr(vendor, 'address', None) if vendor else None,
        'experience': getattr(vendor, 'experience', None) if vendor else None,
        'about': getattr(vendor, 'about', None) if vendor else None,
        'is_online': bool(getattr(vendor, 'is_online', False)) if vendor else None,
        'image': img_url,
        'profile_image': img_url,
        'kyc_id': kyc.id if kyc else None,
        'kyc_status': kyc_status,
        'is_verified': kyc_status == 'approved',
        'id_type': kyc.get_id_type_display() if kyc else None,
        'id_number': kyc.id_number if kyc else None,
        'kyc_admin_notes': kyc.admin_notes if kyc else None,
        'kyc_submitted_at': kyc.submitted_at if kyc else None,
        'kyc_reviewed_at': kyc.reviewed_at if kyc else None,
        'kyc_documents': docs,
    }

def serialize(obj):
    if isinstance(obj, Page):
        return {'items':serialize(list(obj.object_list)), 'page':obj.number,'pages':obj.paginator.num_pages,'total':obj.paginator.count}
    if isinstance(obj,(QuerySet,list,tuple)):
        return [serialize(x) for x in obj]
    if isinstance(obj, Model):
        kind=type(obj).__name__
        result={f:getattr(obj,f) for f in FIELDS.get(kind,'').split() if hasattr(obj,f)}
        if kind=='CustomUser':
            result['name']=name(obj)
            profile=getattr(obj,'user_profile',None)
            vendor=getattr(obj,'vendor_profile',None)
            result['phone']=getattr(profile,'phone_number',None) or getattr(vendor,'mobile',None)
            if getattr(obj,'role',None) in ('SERVICE_PROVIDER','VENDOR') or vendor is not None:
                result.update(_serialize_provider_kyc(obj, vendor))
        if kind=='ProductCategory':
            result['subcategories']=serialize(obj.subcategories.all())
            if 'product_count' not in result: result['product_count']=obj.products.count()
        if kind=='Category': result['service_count']=m.QuickService.objects.filter(category=obj,delivery_mode__in=['home','both']).count()
        if kind in ('Product','QuickService','ProductSubCategory'): result['category_name']=str(obj.category) if obj.category_id else None
        if kind=='QuickService': result['provider']=name(obj.vendor)
        if kind=='ServiceBooking': result.update(customer=name(obj.customer), provider=name(obj.vendor))
        if kind=='ProductOrder': result['delivery_partner']=name(obj.delivery_partner)
        if kind=='OrderItem':
            imgs=[]
            candidates=([obj.product_image] if obj.product_image else [])
            if obj.product:
                if obj.product.image: candidates.append(obj.product.image.url)
                if obj.product.image_url: candidates.append(obj.product.image_url)
                candidates.extend(gi.image.url for gi in obj.product.gallery_images.all() if gi.image)
            for candidate in candidates:
                if candidate and candidate not in imgs:
                    imgs.append(candidate)
            result['product_image']=imgs[0] if imgs else None
            result['product_images']=imgs
        if kind=='DeliveryPartnerProfile': result.update(name=name(obj.user), is_active=obj.user.is_active, role=obj.user.role)
        if kind=='PayoutRequest': result['provider']=name(obj.vendor)
        if kind=='ReturnRequest': result.update(order_number=obj.order.order_number,customer=name(obj.customer),items=serialize(obj.order.items.all()))
        if kind in ('Product','ProductCategory','ProductSubCategory','Category','QuickService'):
            result['image']=obj.image.url if obj.image else None
        return result
    return obj

def _filter_items(val, pred):
    if isinstance(val, dict) and 'items' in val:
        return {**val, 'items': [x for x in val['items'] if pred(x)]}
    if isinstance(val, list):
        return [x for x in val if pred(x)]
    return val

def render_context(template, context):
    key=template.rsplit('/',1)[-1].removesuffix('.html')
    if key not in CONTEXT: return error('Page is not in the approved scope.',404)
    result={k:serialize(context[k]) for k in CONTEXT[key].split() if k in context}
    # Legacy job-only categories are not part of the approved home-service catalog.
    if key.startswith('service_') and 'categories' in result:
        result['categories']=_filter_items(result['categories'], lambda x: x.get('service_type')!='job')
    if key=='service_categories':
        result['categories']=_filter_items(result.get('categories',[]), lambda x: x.get('service_type') in ('quick_service','both'))
    if key=='service_catalog':
        result['services']=_filter_items(result['services'], lambda x: x.get('delivery_mode') in ('home','both'))
    if key=='delivery_assignments':
        result['riders']=_filter_items(result.get('riders',[]), lambda x: x.get('is_active') and x.get('is_verified') and x.get('role')=='DELIVERY_PARTNER')
    return JsonResponse({'status':'success','data':result})

# Keep existing source rules for ordinary operations; block R3-conflicted writes.
BLOCKED={
 'super_admin_payout_action':'Payout settlement policy is unresolved (B05).',
 'super_admin_commissions':'Commission calculation policy is unresolved (B04).',
 'super_admin_ecom_order_cancel':'Cancellation, payment and stock restoration policy requires verification (B01/B08).',
 'super_admin_service_booking_cancel':'Booking cancellation settlement policy requires verification.',
}
MUTATIONS={'toggle','delete','stock','pack','cancel','assign','verify','action'}

def validate_write(request,handler,kwargs):
    p=request.POST
    if handler.startswith('super_admin_service_category_') and 'cat_id' in kwargs:
        category=m.Category.objects.get(pk=kwargs['cat_id'])
        if category.service_type!='quick_service':
            raise ValidationError('A legacy or shared category cannot be changed in this preview.')
    if handler.startswith('super_admin_service_catalog_') and 'service_id' in kwargs:
        service=m.QuickService.objects.get(pk=kwargs['service_id'])
        if service.delivery_mode!='home':
            raise ValidationError('A non-home-only service requires scope verification before editing.')
    # Reject malformed or missing fields before delegating to the existing handler.
    required_fields = {
        'ecom_category': ('name',), 'ecom_subcategory': ('category','name'),
        'ecom_product': ('title','category','price','stock_quantity'),
        'ecom_coupon': ('code','discount_type','discount_value'),
        'service_category': ('name',), 'service_catalog': ('title','category','base_price'),
        'service_time_slot': ('label','start_time','end_time'),
    }
    for prefix, required in required_fields.items():
        if handler in (f'super_admin_{prefix}_create', f'super_admin_{prefix}_edit'):
            for field in required:
                if not p.get(field, '').strip(): raise ValidationError(f'{field.replace(chr(95), chr(32))} is required.')
    if handler.endswith('product_stock') and not p.get('stock_quantity','').strip():
        raise ValidationError('Stock quantity is required.')
    if handler.startswith('super_admin_service_time_slot_') and handler.endswith(('create','edit')):
        # TimeSlot uses strings and the legacy form accepts AM/PM text.
        field=forms.TimeField(input_formats=['%I:%M %p','%H:%M','%H:%M:%S'])
        field.clean(p.get('start_time'))
        field.clean(p.get('end_time'))
    for key in ('price','mrp','base_price','discount_value','min_order_value'):
        if p.get(key):
            v=Decimal(p[key]);
            if not v.is_finite() or v<0 or v>Decimal('99999999.99') or v.as_tuple().exponent < -2: raise ValidationError(f'Invalid {key}.')
    for key in ('stock_quantity','order'):
        if key in p:
            v=int(p[key]);
            if v<0 or v>2147483647: raise ValidationError(f'Invalid {key}.')
    for key in ('image','main_image'):
        if key in request.FILES:
            f=request.FILES[key]
            if f.size>10*1024*1024: raise ValidationError('Image must be at most 10 MB.')
            forms.ImageField().clean(f); f.seek(0)
    if 'ecom_coupon_' in handler and handler.endswith(('create','edit')):
        if p.get('discount_type') not in ('percentage','fixed'): raise ValidationError('Invalid discount type.')
        discount=Decimal(p.get('discount_value','0') or '0')
        if discount<=0 or (p.get('discount_type')=='percentage' and discount>100): raise ValidationError('Invalid coupon discount.')
    if 'ecom_product_' in handler and handler.endswith(('create','edit')):
        if not p.get('title','').strip(): raise ValidationError('Product title is required.')
        if not p.get('category'): raise ValidationError('Product category is required.')
        if p.get('subcategory') and not m.ProductSubCategory.objects.filter(pk=p['subcategory'],category_id=p['category']).exists(): raise ValidationError('Subcategory does not belong to category.')
    if 'service_category_' in handler and handler.endswith(('create','edit')) and p.get('service_type')!='quick_service':
        raise ValidationError('Only home-service categories are approved.')
    if 'service_catalog_' in handler and handler.endswith(('create','edit')):
        if not p.get('category') or not m.Category.objects.filter(pk=p['category'],service_type__in=['quick_service','both']).exists(): raise ValidationError('Choose an approved service category.')
        if p.get('vendor') and not m.CustomUser.objects.filter(pk=p['vendor'],role__in=['SERVICE_PROVIDER','VENDOR'],is_active=True).exists(): raise ValidationError('Choose an active service provider.')
        if p.get('status') not in ('active','paused','draft'): raise ValidationError('Invalid service status.')
        if p.get('delivery_mode')!='home' or p.get('gender')!='all': raise ValidationError('Only existing home-service form values are supported.')
    if handler.endswith('order_pack'):
        o=m.ProductOrder.objects.select_for_update().get(pk=kwargs['order_id'])
        if o.order_status not in ('PENDING','CONFIRMED'): raise ValidationError('Order is not eligible for packing.')

def dispatch(request, handler, kwargs):
    """Only source-supported initial/rejected assignments, inside caller's atomic block.

    Reuse the existing JSON mutation bodies; no new fee, availability schedule,
    territory or assignment state is invented. CSRF and session authorization
    are enforced by the enclosing portal endpoint.
    """
    from .sindhiga_admin_views import admin_assign_service_provider_api, admin_assign_delivery_partner_api
    if request.headers.get('Authorization') or request.GET.get('token') or request.POST.get('token'):
        return error('Use the authenticated administrator session for dispatch.',400)
    if request.content_type not in ('application/x-www-form-urlencoded','multipart/form-data'):
        return error('Submit a form with the selected account.',400)
    if handler=='super_admin_service_booking_assign':
        booking=m.ServiceBooking.objects.select_for_update().get(pk=kwargs['booking_id'])
        if booking.status not in ('pending','rejected') or booking.vendor_id is not None:
            return error('Only an unassigned pending or rejected booking can be assigned.',409)
        provider_id=request.POST.get('provider_id')
        if not provider_id or not m.CustomUser.objects.filter(pk=provider_id,role__in=('SERVICE_PROVIDER','VENDOR'),is_active=True).exists():
            return error('Select an active service provider.',400)
        # The existing JSON handler also accepts vendor_id; reject an ambiguous payload.
        if request.POST.get('vendor_id'):
            return error('Provide only provider_id.',400)
        return admin_assign_service_provider_api(request, **kwargs)
    order=m.ProductOrder.objects.select_for_update().get(pk=kwargs['order_id'])
    if order.order_status!='PACKED' or order.delivery_partner_id is not None:
        return error('Only an unassigned packed order can be dispatched.',409)
    partner_id=request.POST.get('partner_id')
    if not partner_id or not m.DeliveryPartnerProfile.objects.filter(user_id=partner_id,user__role='DELIVERY_PARTNER',user__is_active=True,is_verified=True).exists():
        return error('Select an active, verified delivery partner.',400)
    if request.POST.get('delivery_partner_id'):
        return error('Provide only partner_id.',400)
    return admin_assign_delivery_partner_api(request, **kwargs)


# The old commission GET creates a settings row; this preview reads only.
def commission_read():
    return JsonResponse({'status':'success','data':{'settings_obj':serialize(m.GlobalSettings.objects.filter(pk=1).first())}})

def endpoint(view, handler):
    last=handler.rsplit('_',1)[-1]
    write_only=last in MUTATIONS
    form=last in ('create','edit') or handler=='super_admin_commissions'
    methods=('POST',) if write_only else ('GET','POST') if form else ('GET',)
    @wraps(view)
    @never_cache
    @csrf_protect
    def wrapped(request,**kwargs):
        if not allowed(request.user): return error('Superuser preview access required.',403)
        if request.method not in methods: return error('Method not allowed.',405)
        request.react_admin_api=True
        try:
            if request.method=='GET':
                if handler=='super_admin_commissions': return commission_read()
                if handler=='super_admin_reports':
                    start=forms.DateField(required=False).clean(request.GET.get('start_date'))
                    end=forms.DateField(required=False).clean(request.GET.get('end_date'))
                    if start and end and start>end: raise ValidationError('End date must not precede start date.')
                if handler=='super_admin_delivery_tracking':
                    # Include existing declared delivery stages; no transition changes.
                    deliveries_qs=m.ProductOrder.objects.filter(order_status__in=['PACKED','ASSIGNED','PICKED_UP','OUT_FOR_DELIVERY','DELIVERED']).select_related('customer','delivery_partner').order_by('-updated_at')
                    deliveries=Paginator(deliveries_qs,10).get_page(request.GET.get('page'))
                    return render_context('superadmin/delivery_tracking.html',{'deliveries':deliveries})
                if handler=='super_admin_service_category_edit' and not m.Category.objects.filter(pk=kwargs['cat_id'],service_type__in=['quick_service','both']).exists(): return error('Approved service category not found.',404)
                if handler=='super_admin_service_catalog_edit' and not m.QuickService.objects.filter(pk=kwargs['service_id'],delivery_mode__in=['home','both']).exists(): return error('Approved home service not found.',404)
                return view(request,**kwargs)
            if handler in BLOCKED: return error(BLOCKED[handler],409)
            if handler=='super_admin_ecom_return_action' and kwargs.get('action')!='approve':
                return error('Return rejection and refund effects require owner confirmation (B01).',409)
            # Consume only previous messages before calling old handler.
            list(get_messages(request))
            with transaction.atomic():
                validate_write(request,handler,kwargs)
                if handler in ('super_admin_service_booking_assign','super_admin_delivery_assign'):
                    response=dispatch(request,handler,kwargs)
                    if response.status_code>=400: transaction.set_rollback(True)
                    return response
                if handler=='super_admin_ecom_return_action':
                    ret=m.ReturnRequest.objects.select_for_update().get(pk=kwargs['return_id'])
                    if ret.status!='REQUESTED': return error('Only a requested return can be approved.',409)
                result=view(request,**kwargs)
                feedback=list(get_messages(request))
                failures=[str(x) for x in feedback if x.level>=levels.ERROR]
                if failures:
                    transaction.set_rollback(True)
                    return error(' '.join(failures))
                if result.status_code>=400:
                    transaction.set_rollback(True)
                    return error('Operation failed.',result.status_code)
                if not feedback:
                    transaction.set_rollback(True)
                    return error('No change was confirmed.',409)
                return JsonResponse({'status':'success','message':' '.join(str(x) for x in feedback)})
        except (Http404,ObjectDoesNotExist): return error('Record not found.',404)
        except ValidationError as exc: return error(' '.join(exc.messages),400)
        except (InvalidOperation,ValueError,TypeError): return error('Invalid request. Check required fields and values.',400)
        except IntegrityError: return error('Duplicate or related record prevents this operation.',409)
    return wrapped
