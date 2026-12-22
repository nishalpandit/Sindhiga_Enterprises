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
from django.db.models import Model, Q, QuerySet
from django.http import JsonResponse, Http404
from django.utils import timezone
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
 'Product':'id seller_id title category_id subcategory_id brand description specifications mrp_price sale_price discount_percent stock_quantity sku unit status approval_status rejection_reason reviewed_at image_url is_featured created_at updated_at',
 'ProductOrder':'id order_number customer_name customer_phone delivery_address_text delivery_city delivery_state delivery_pincode items_subtotal coupon_discount delivery_fee total_amount payment_method payment_status transaction_id order_status delivery_assignment_status delivery_notes cancellation_reason created_at confirmed_at packed_at picked_up_at delivered_at updated_at delivery_partner_id',
 'OrderItem':'id seller_id product_title product_image unit_price quantity total_price',
 'Coupon':'id code discount_type discount_value min_order_amount valid_until is_active usage_count',
 'ReturnRequest':'id order_id reason status refund_amount admin_notes created_at',
 'Category':'id name service_type status service_count',
 'QuickService':'id title category_id vendor_id base_price duration delivery_mode gender status approval_status rejection_reason reviewed_at description brand_name parlour_name is_mono_pack locality service_radius_km tags image_url inclusions exclusions service_packages created_at',
 'ServiceBooking':'id booking_number service_title package_name total_amount scheduled_date scheduled_time time_slot status payment_status payment_method transaction_reference additional_charges additional_notes service_address customer_notes vendor_id rejection_reason completed_at created_at updated_at',
 'ServiceTimeSlot':'id label start_time end_time order is_active',
 'DeliveryPartnerProfile':'id user_id partner_code phone_number vehicle_type vehicle_number city current_status is_verified is_online total_deliveries rating total_earnings',
 'PayoutRequest':'id amount payout_method status requested_at processed_at',
 'GlobalSettings':'qs_commission_percent platform_commission_percent platform_flat_fee cgst_percent sgst_percent tax_calculation_mode qs_flat_fee qs_cgst_percent qs_sgst_percent qs_tax_mode gst_legal_name gstin gst_address gst_state gst_state_code ecom_cgst_percent ecom_sgst_percent ecom_commission_percent gst_price_inclusive',
}
CONTEXT={
 'dashboard':'total_customers total_orders total_service_bookings total_revenue ecom_revenue services_revenue kpi_trends monthly_trend weekly_volume custom_trend start_date end_date category_volume service_fulfillment',
 'customers':'customers q status_filter customer_summary total_count', 'customer_detail':'customer addresses orders bookings', 'customer_form':'mode customer',
 'ecom_categories':'categories','ecom_category_form':'mode category', 'ecom_subcategory_form':'mode sub categories',
 'ecom_products':'products categories q selected_category stock_status status_filter total_count inventory_summary','ecom_product_form':'mode product categories subcategories',
 'ecom_orders':'orders status_filter q total_count order_summary available_riders','ecom_order_detail':'order items available_riders',
 'ecom_coupons':'coupons','ecom_coupon_form':'mode coupon','ecom_returns':'returns return_summary status_filter q',
 'service_categories':'categories','service_category_form':'mode category','service_catalog':'services categories q selected_category status_filter catalog_summary',
 'service_catalog_form':'mode service categories providers','service_providers':'providers q status_filter provider_summary',
 'service_bookings':'bookings status_filter q booking_summary available_providers','service_booking_detail':'booking available_providers available_time_slots','service_time_slots':'slots','service_time_slot_form':'mode slot',
 'delivery_partners':'partners q status_filter','delivery_assignments':'orders riders','delivery_tracking':'deliveries',
 'payments':'transactions summary q source method payment_status start_date end_date','commissions':'settings_obj summary provider_earnings','payouts':'payouts q status_filter method_filter total_paid_out pending_count pending_amount rejected_count',
 'reports':'ecom_total services_total grand_total orders_count delivered_count cancelled_orders_count bookings_count completed_bookings cancelled_bookings_count avg_order_value avg_booking_value refunded_total new_customers_count revenue_series payment_breakdown order_status_breakdown booking_status_breakdown category_revenue top_products top_services top_providers start_date end_date',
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
    from .seller_services import partner_modes_list
    is_service_provider = bool(getattr(vendor, 'is_service_provider', True)) if vendor else True
    is_ecom_vendor = bool(getattr(vendor, 'is_ecom_vendor', False)) if vendor else False
    return {
        'vendor_code': getattr(vendor, 'vendor_code', None) if vendor else None,
        'company_name': getattr(vendor, 'company_name', None) if vendor else None,
        'location': getattr(vendor, 'location', None) if vendor else None,
        'city': getattr(vendor, 'city', None) if vendor else None,
        'address': getattr(vendor, 'address', None) if vendor else None,
        'experience': getattr(vendor, 'experience', None) if vendor else None,
        'about': getattr(vendor, 'about', None) if vendor else None,
        'rating': float(vendor.rating) if (vendor and getattr(vendor, 'rating', None) is not None) else None,
        'bookings_count': getattr(obj, 'bookings_count', None) if hasattr(obj, 'bookings_count') else obj.vendor_bookings.count(),
        'services_count': getattr(obj, 'services_count', None) if hasattr(obj, 'services_count') else obj.vendor_services.count(),
        'products_count': int(getattr(obj, 'products_count')) if hasattr(obj, 'products_count') else obj.seller_products.count(),
        'pending_products_count': obj.seller_products.filter(approval_status='pending').count(),
        'ecom_orders_count': int(getattr(obj, 'ecom_orders_count')) if hasattr(obj, 'ecom_orders_count') else obj.seller_sub_orders.count(),
        'is_service_provider': is_service_provider,
        'is_ecom_vendor': is_ecom_vendor,
        'partner_modes': partner_modes_list(vendor),
        'ecom_commission_percent': float(vendor.ecom_commission_percent) if (vendor and vendor.ecom_commission_percent is not None) else None,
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
            if profile:
                result['city']=getattr(profile,'city',None)
                result['state']=getattr(profile,'state',None)
                pimg=getattr(profile,'profile_image',None)
                result['profile_image']=pimg.url if (pimg and getattr(pimg,'name','')) else None
            if hasattr(obj,'orders_count'):
                result['orders_count']=int(getattr(obj,'orders_count') or 0)
            elif getattr(obj,'role',None) in ('CUSTOMER','USER'):
                result['orders_count']=obj.product_orders.count()
            if hasattr(obj,'bookings_count'):
                result['bookings_count']=int(getattr(obj,'bookings_count') or 0)
            elif getattr(obj,'role',None) in ('CUSTOMER','USER'):
                result['bookings_count']=obj.customer_bookings.count()
            if getattr(obj,'role',None) in ('SERVICE_PROVIDER','VENDOR') or vendor is not None:
                result.update(_serialize_provider_kyc(obj, vendor))
        if kind=='ProductCategory':
            result['subcategories']=serialize(obj.subcategories.all())
            if 'product_count' not in result: result['product_count']=obj.products.count()
        if kind=='Category': result['service_count']=m.QuickService.objects.filter(category=obj,delivery_mode__in=['home','both']).count()
        if kind in ('Product','QuickService','ProductSubCategory'): result['category_name']=str(obj.category) if obj.category_id else None
        if kind=='Product': result['subcategory_name']=obj.subcategory.name if obj.subcategory_id else None
        if kind=='QuickService':
            result['provider']=name(obj.vendor)
            vp=getattr(obj.vendor,'vendor_profile',None) if obj.vendor_id else None
            vp_img=(vp.image or vp.profile_image) if vp else None
            result['provider_image']=vp_img.url if (vp_img and getattr(vp_img,'name','')) else None
            result['provider_rating']=float(vp.rating) if (vp and vp.rating is not None) else None
            result['bookings_count']=getattr(obj,'bookings_count',None) if hasattr(obj,'bookings_count') else obj.bookings.count()
            imgs=[]
            if obj.image: imgs.append(obj.image.url)
            if obj.image_url and obj.image_url not in imgs: imgs.append(obj.image_url)
            gallery=[]
            for gi in obj.gallery_images.all():
                if gi.image:
                    url=gi.image.url
                    gallery.append({'id':gi.id,'url':url,'order':gi.order})
                    if url not in imgs: imgs.append(url)
            result['image']=imgs[0] if imgs else None
            result['images']=imgs
            result['gallery_images']=gallery
        if kind=='ServiceBooking':
            from .gst_invoice import build_booking_gst_invoice
            cust_profile=getattr(obj.customer,'user_profile',None) if obj.customer_id else None
            cust_img=getattr(cust_profile,'profile_image',None)
            vp=getattr(obj.vendor,'vendor_profile',None) if obj.vendor_id else None
            vp_img=(vp.image or vp.profile_image) if vp else None
            svc=obj.quick_service
            svc_img=svc.image.url if (svc and svc.image) else (svc.image_url if svc else None)
            result.update(
                customer=name(obj.customer),
                customer_phone=getattr(cust_profile,'phone_number',None),
                customer_city=getattr(cust_profile,'city',None),
                customer_image=cust_img.url if (cust_img and getattr(cust_img,'name','')) else None,
                provider=name(obj.vendor),
                provider_phone=getattr(vp,'mobile',None) if vp else None,
                provider_rating=float(vp.rating) if (vp and vp.rating is not None) else None,
                provider_image=vp_img.url if (vp_img and getattr(vp_img,'name','')) else None,
                service_image=svc_img,
                category_name=svc.category.name if (svc and svc.category_id) else None,
                gst_invoice=build_booking_gst_invoice(obj),
            )
        if kind=='ProductOrder':
            from .gst_invoice import build_order_gst_invoice
            result['delivery_partner']=name(obj.delivery_partner)
            cust_profile=getattr(obj.customer,'user_profile',None) if obj.customer_id else None
            cust_img=getattr(cust_profile,'profile_image',None)
            result['customer_image']=cust_img.url if (cust_img and getattr(cust_img,'name','')) else None
            result['customer_orders_count']=obj.customer.product_orders.count() if obj.customer_id else 0
            dp_profile=getattr(obj.delivery_partner,'delivery_profile',None) if obj.delivery_partner_id else None
            dp_img=getattr(dp_profile,'profile_image',None) if dp_profile else None
            if dp_profile and not (dp_img and getattr(dp_img,'name','')):
                dp_up=getattr(obj.delivery_partner,'user_profile',None)
                dp_img=getattr(dp_up,'profile_image',None)
            result['delivery_partner_image']=dp_img.url if (dp_img and getattr(dp_img,'name','')) else None
            result['delivery_partner_phone']=dp_profile.phone_number if dp_profile else None
            result['delivery_partner_rating']=float(dp_profile.rating) if dp_profile and dp_profile.rating is not None else None
            result['items']=serialize(obj.items.all())
            result['gst_invoice']=build_order_gst_invoice(obj)
            from .seller_services import seller_display_name
            result['sub_orders']=[
                {
                    'id': sub.id,
                    'sub_order_number': sub.sub_order_number,
                    'seller_id': sub.seller_id,
                    'seller_name': seller_display_name(sub.seller),
                    'status': sub.status,
                    'fulfillment_mode': sub.fulfillment_mode,
                    'courier_name': sub.courier_name,
                    'tracking_number': sub.tracking_number,
                    'tracking_url': sub.tracking_url,
                    'dispatch_notes': sub.dispatch_notes,
                    'delivery_partner_id': sub.delivery_partner_id,
                    'delivery_partner': name(sub.delivery_partner),
                    'items_subtotal': float(sub.items_subtotal),
                    'coupon_discount': float(sub.coupon_discount),
                    'commission_percent': float(sub.commission_percent),
                    'commission_amount': float(sub.commission_amount),
                    'net_seller_payout': float(sub.net_seller_payout),
                    'payout_credited': sub.payout_credited,
                    'items': serialize(list(sub.items.all())),
                }
                for sub in obj.sub_orders.select_related('seller', 'seller__seller_profile', 'delivery_partner').prefetch_related('items').order_by('id')
            ]
        if kind=='OrderItem':
            from .seller_services import seller_display_name
            result['seller_name']=seller_display_name(obj.seller)
            result['unit']=obj.product.unit if obj.product_id else '1 Unit'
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
        if kind=='DeliveryPartnerProfile':
            img_field = obj.profile_image
            if not (img_field and getattr(img_field, 'name', '')):
                up = getattr(obj.user, 'user_profile', None)
                img_field = getattr(up, 'profile_image', None)
            img_url = img_field.url if (img_field and getattr(img_field, 'name', '')) else None
            dl_doc = obj.driving_license_doc.url if (obj.driving_license_doc and getattr(obj.driving_license_doc, 'name', '')) else None
            id_doc = obj.id_proof_doc.url if (obj.id_proof_doc and getattr(obj.id_proof_doc, 'name', '')) else None
            result.update(
                name=name(obj.user),
                is_active=obj.user.is_active,
                role=obj.user.role,
                image=img_url,
                profile_image=img_url,
                driving_license_number=obj.driving_license_number,
                driving_license_doc=dl_doc,
                id_proof_doc=id_doc,
                created_at=obj.created_at,
            )
        if kind=='PayoutRequest': result['provider']=name(obj.vendor)
        if kind=='ReturnRequest':
            cust_profile=getattr(obj.customer,'user_profile',None) if obj.customer_id else None
            cust_img=getattr(cust_profile,'profile_image',None)
            cust_orders_count=obj.customer.product_orders.count() if obj.customer_id else 0
            result.update(
                order_number=obj.order.order_number,
                order_total=float(obj.order.total_amount),
                order_status=obj.order.order_status,
                customer=name(obj.customer) or obj.order.customer_name,
                customer_phone=obj.order.customer_phone or getattr(cust_profile,'phone_number',None),
                customer_image=cust_img.url if (cust_img and getattr(cust_img,'name','')) else None,
                customer_orders_count=cust_orders_count,
                items=serialize(obj.order.items.all()),
            )
        if kind=='Product':
            from .seller_services import seller_display_name
            result['seller_name']=seller_display_name(obj.seller)
            imgs=[]
            if obj.image: imgs.append(obj.image.url)
            if obj.image_url and obj.image_url not in imgs: imgs.append(obj.image_url)
            gallery=[]
            for gi in obj.gallery_images.all():
                if gi.image:
                    url=gi.image.url
                    gallery.append({'id':gi.id,'url':url,'order':gi.order})
                    if url not in imgs: imgs.append(url)
            result['image']=imgs[0] if imgs else None
            result['images']=imgs
            result['gallery_images']=gallery
        elif kind in ('ProductCategory','ProductSubCategory','Category'):
            result['image']=obj.image.url if obj.image else None
        elif kind=='ServiceTimeSlot':
            from .time_slots import format_slot_time, normalize_label_times
            result['start_time']=format_slot_time(obj.start_time)
            result['end_time']=format_slot_time(obj.end_time)
            result['label']=normalize_label_times(obj.label)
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
    if key=='delivery_assignments':
        result['riders']=_filter_items(result.get('riders',[]), lambda x: x.get('is_active') and x.get('is_verified') and x.get('role')=='DELIVERY_PARTNER')
    return JsonResponse({'status':'success','data':result})

# Keep existing source rules for ordinary operations; block R3-conflicted writes.
BLOCKED={
 'super_admin_payout_action':'Payout settlement policy is unresolved (B05).',
}
MUTATIONS={'toggle','delete','stock','pack','cancel','assign','verify','action','note'}

def validate_write(request,handler,kwargs):
    p=request.POST
    if handler.startswith('super_admin_service_category_') and 'cat_id' in kwargs:
        category=m.Category.objects.get(pk=kwargs['cat_id'])
        if category.service_type!='quick_service':
            raise ValidationError('A legacy or shared category cannot be changed in this preview.')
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
    if handler in ('super_admin_ecom_product_create', 'super_admin_ecom_product_edit'):
        raw_sku = (p.get('sku') or '').strip()
        if raw_sku:
            qs = m.Product.objects.filter(sku__iexact=raw_sku)
            if handler == 'super_admin_ecom_product_edit' and 'product_id' in kwargs:
                qs = qs.exclude(pk=kwargs['product_id'])
            if qs.exists():
                raise ValidationError(f'A product with SKU "{raw_sku.upper()}" already exists.')
    if handler.endswith('product_stock') and not p.get('stock_quantity','').strip():
        raise ValidationError('Stock quantity is required.')
    if handler.startswith('super_admin_service_time_slot_') and handler.endswith(('create','edit')):
        from .time_slots import normalize_and_validate_time_slot
        normalize_and_validate_time_slot(
            p.get('label', ''),
            p.get('start_time', ''),
            p.get('end_time', ''),
        )
    for key in ('price','mrp','base_price','discount_value','min_order_value','platform_flat_fee','qs_flat_fee'):
        if p.get(key):
            v=Decimal(p[key]);
            if not v.is_finite() or v<0 or v>Decimal('99999999.99') or v.as_tuple().exponent < -2: raise ValidationError(f'Invalid {key}.')
    for key in ('qs_commission_percent','platform_commission_percent','cgst_percent','sgst_percent','qs_cgst_percent','qs_sgst_percent','ecom_cgst_percent','ecom_sgst_percent','ecom_commission_percent'):
        if p.get(key):
            v=Decimal(p[key])
            if not v.is_finite() or v<0 or v>100 or v.as_tuple().exponent < -2: raise ValidationError(f'{key.replace(chr(95), chr(32))} must be between 0 and 100.')
    if handler=='super_admin_commissions':
        for mode_key in ('tax_calculation_mode','qs_tax_mode'):
            if p.get(mode_key) and p.get(mode_key) not in ('commission_only','total_invoice'):
                raise ValidationError(f'Invalid {mode_key}.')
    for key in ('stock_quantity','order'):
        if key in p:
            v=int(p[key]);
            if v<0 or v>2147483647: raise ValidationError(f'Invalid {key}.')
    for key in ('image','main_image'):
        if key in request.FILES:
            f=request.FILES[key]
            if f.size>10*1024*1024: raise ValidationError('Image must be at most 10 MB.')
            forms.ImageField().clean(f); f.seek(0)
    for gf in request.FILES.getlist('gallery_images') + request.FILES.getlist('images'):
        if gf.size>10*1024*1024: raise ValidationError('Each gallery image must be at most 10 MB.')
        forms.ImageField().clean(gf); gf.seek(0)
    if handler=='super_admin_customer_edit':
        if not p.get('first_name','').strip(): raise ValidationError('First name is required.')
        email_raw=p.get('email','').strip()
        if email_raw and m.CustomUser.objects.filter(email__iexact=email_raw).exclude(pk=kwargs['user_id']).exists():
            raise ValidationError(f'Email "{email_raw}" is already registered to another account.')
    if 'ecom_coupon_' in handler and handler.endswith(('create','edit')):
        if p.get('discount_type') not in ('percentage','fixed'): raise ValidationError('Invalid discount type.')
        discount=Decimal(p.get('discount_value','0') or '0')
        if discount<=0 or (p.get('discount_type')=='percentage' and discount>100): raise ValidationError('Invalid coupon discount.')
    if 'ecom_product_' in handler and handler.endswith(('create','edit')):
        if not p.get('title','').strip(): raise ValidationError('Product title is required.')
        if not p.get('category'): raise ValidationError('Product category is required.')
        if p.get('subcategory') and not m.ProductSubCategory.objects.filter(pk=p['subcategory'],category_id=p['category']).exists(): raise ValidationError('Subcategory does not belong to category.')
        mrp_raw=p.get('mrp','').strip()
        if mrp_raw and Decimal(mrp_raw)>0 and Decimal(mrp_raw)<Decimal(p['price']): raise ValidationError('MRP must be greater than or equal to selling price.')
        sku_raw=p.get('sku','').strip()
        if sku_raw:
            dup=m.Product.objects.filter(sku__iexact=sku_raw)
            if 'product_id' in kwargs: dup=dup.exclude(pk=kwargs['product_id'])
            if dup.exists(): raise ValidationError(f'A product with SKU "{sku_raw}" already exists.')
        if p.get('status') and p.get('status') not in ('active','draft','out_of_stock'): raise ValidationError('Invalid product status.')
    if 'service_category_' in handler and handler.endswith(('create','edit')) and p.get('service_type')!='quick_service':
        raise ValidationError('Only home-service categories are approved.')
    if 'service_catalog_' in handler and handler.endswith(('create','edit')):
        if not p.get('category') or not m.Category.objects.filter(pk=p['category'],service_type__in=['quick_service','both']).exists(): raise ValidationError('Choose an approved service category.')
        if p.get('vendor') and not m.CustomUser.objects.filter(pk=p['vendor'],role__in=['SERVICE_PROVIDER','VENDOR'],is_active=True).exists(): raise ValidationError('Choose an active service provider.')
        if p.get('status') not in ('active','paused','draft'): raise ValidationError('Invalid service status.')
        if p.get('delivery_mode') and p.get('delivery_mode') not in ('home','parlour','both'): raise ValidationError('Invalid delivery mode.')
        if p.get('gender') and p.get('gender') not in ('all','women','men'): raise ValidationError('Invalid target audience.')
        if p.get('service_radius_km','').strip():
            r=Decimal(p['service_radius_km'])
            if not r.is_finite() or r<0 or r>1000: raise ValidationError('Service radius must be between 0 and 1000 km.')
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
        if booking.status not in ('pending','rejected','assigned'):
            return error('Only a pending, rejected, or assigned booking can be assigned or reassigned.',409)
        provider_id=request.POST.get('provider_id')
        provider_user = m.CustomUser.objects.select_related('vendor_profile').filter(pk=provider_id,role__in=('SERVICE_PROVIDER','VENDOR'),is_active=True).first() if provider_id else None
        if not provider_user:
            return error('Select an active service provider.',400)
        from .customer_services import is_provider_kyc_verified
        if not is_provider_kyc_verified(provider_user):
            return error('Cannot assign an unverified provider. KYC verification must be approved first.',400)
        # The existing JSON handler also accepts vendor_id; reject an ambiguous payload.
        if request.POST.get('vendor_id'):
            return error('Provide only provider_id.',400)
        from .customer_services import (
            distance_within_radius,
            effective_service_radius,
            resolve_booking_customer_coords,
            resolve_provider_coords,
            resolve_service_coords,
        )
        cust_lat, cust_lng = resolve_booking_customer_coords(booking)
        if cust_lat is None and booking.quick_service:
            cust_lat, cust_lng = resolve_service_coords(booking.quick_service, allow_text_fallback=False)
        prov_lat, prov_lng = resolve_provider_coords(provider_user, allow_text_fallback=False)
        if cust_lat is not None and cust_lng is not None and prov_lat is not None and prov_lng is not None:
            allowed_km = effective_service_radius(booking.quick_service)
            ok, dist = distance_within_radius(cust_lat, cust_lng, prov_lat, prov_lng, max_radius_km=allowed_km)
            if not ok:
                return error(f'Selected provider is {dist} km away, outside the {allowed_km:.0f} km service radius.', 400)
        return admin_assign_service_provider_api(request, **kwargs)
    order=m.ProductOrder.objects.select_for_update().get(pk=kwargs['order_id'])
    if order.order_status not in ('PACKED','ASSIGNED'):
        return error('Only a packed or awaiting-pickup assigned order can be assigned or reassigned.',409)
    partner_id=request.POST.get('partner_id')
    if not partner_id or not m.DeliveryPartnerProfile.objects.filter(user_id=partner_id,user__role='DELIVERY_PARTNER',user__is_active=True,is_verified=True).exists():
        return error('Select an active, verified delivery partner.',400)
    if request.POST.get('delivery_partner_id'):
        return error('Provide only partner_id.',400)
    return admin_assign_delivery_partner_api(request, **kwargs)


def commission_read():
    from django.db.models import Count, Q, Sum
    settings_obj, _ = m.GlobalSettings.objects.get_or_create(pk=1)
    qs_comm = float(settings_obj.get_qs_commission_percent())
    qs_flat = float(settings_obj.get_qs_flat_fee())
    qs_cgst = float(settings_obj.get_qs_cgst_percent())
    qs_sgst = float(settings_obj.get_qs_sgst_percent())
    qs_mode = settings_obj.get_qs_tax_mode()
    plat_comm = float(settings_obj.platform_commission_percent or 10.0)
    plat_flat = float(settings_obj.platform_flat_fee or 0.0)

    paid_bookings = m.ServiceBooking.objects.filter(payment_status__iexact='paid')
    paid_orders = m.ProductOrder.objects.filter(payment_status__iexact='paid')

    svc_gross = float(paid_bookings.aggregate(s=Sum('total_amount'))['s'] or 0)
    svc_cnt = paid_bookings.count()
    ecom_gross = float(paid_orders.aggregate(s=Sum('total_amount'))['s'] or 0)
    ecom_cnt = paid_orders.count()

    # Calculate service commission, tax & net provider earnings per booking
    total_svc_comm = 0.0
    total_svc_tax = 0.0
    total_prov_net = 0.0
    for b in paid_bookings.only('total_amount'):
        amt = float(b.total_amount or 0)
        comm = (amt * (qs_comm / 100.0)) + qs_flat
        taxable = comm if qs_mode == 'commission_only' else amt
        tax = taxable * ((qs_cgst + qs_sgst) / 100.0)
        net = max(0.0, amt - comm - tax)
        total_svc_comm += comm
        total_svc_tax += tax
        total_prov_net += net

    ecom_comm_pct = float(settings_obj.ecom_commission_percent if settings_obj.ecom_commission_percent is not None else plat_comm)
    seller_subs_qs = m.SellerOrder.objects.filter(seller__isnull=False).exclude(status='CANCELLED')
    seller_comm_total = float(seller_subs_qs.filter(order__payment_status__iexact='paid').aggregate(s=Sum('commission_amount'))['s'] or 0)
    ecom_commission = seller_comm_total if seller_comm_total > 0 else ((ecom_gross * (ecom_comm_pct / 100.0)) + (ecom_cnt * plat_flat))

    seller_rows = []
    for row in (
        m.SellerOrder.objects.filter(seller__isnull=False)
        .values('seller_id', 'seller__seller_profile__store_name', 'seller__first_name', 'seller__username')
        .annotate(
            total_orders=Count('id'),
            delivered_orders=Count('id', filter=Q(status='DELIVERED')),
            gross_amount=Sum('items_subtotal', filter=Q(status='DELIVERED')),
            commission_cut=Sum('commission_amount', filter=Q(status='DELIVERED')),
            net_earnings=Sum('net_seller_payout', filter=Q(status='DELIVERED')),
        )
        .order_by('-gross_amount', '-delivered_orders')
    ):
        seller_rows.append({
            'id': row['seller_id'],
            'name': row['seller__seller_profile__store_name'] or row['seller__first_name'] or row['seller__username'],
            'total_orders': int(row['total_orders'] or 0),
            'delivered_orders': int(row['delivered_orders'] or 0),
            'gross_amount': round(float(row['gross_amount'] or 0), 2),
            'commission_cut': round(float(row['commission_cut'] or 0), 2),
            'net_earnings': round(float(row['net_earnings'] or 0), 2),
        })

    provider_rows = []
    for row in (
        m.ServiceBooking.objects.filter(vendor__isnull=False)
        .values('vendor_id', 'vendor__first_name', 'vendor__last_name', 'vendor__username')
        .annotate(
            total_bookings=Count('id'),
            completed_bookings=Count('id', filter=Q(status='completed')),
            gross_amount=Sum('total_amount', filter=Q(payment_status__iexact='paid')),
            paid_count=Count('id', filter=Q(payment_status__iexact='paid')),
        )
        .order_by('-gross_amount', '-completed_bookings')
    ):
        gross = float(row['gross_amount'] or 0)
        p_cnt = int(row['paid_count'] or 0)
        comm = round((gross * (qs_comm / 100.0)) + (p_cnt * qs_flat), 2) if gross > 0 else 0.0
        taxable = comm if qs_mode == 'commission_only' else gross
        tax = round(taxable * ((qs_cgst + qs_sgst) / 100.0), 2) if gross > 0 else 0.0
        net = round(max(0.0, gross - comm - tax), 2)
        name_str = f"{row['vendor__first_name'] or ''} {row['vendor__last_name'] or ''}".strip() or row['vendor__username']
        provider_rows.append({
            'id': row['vendor_id'],
            'name': name_str,
            'total_bookings': int(row['total_bookings'] or 0),
            'completed_bookings': int(row['completed_bookings'] or 0),
            'gross_amount': round(gross, 2),
            'commission_cut': comm,
            'tax_amount': tax,
            'net_earnings': net,
        })

    return JsonResponse({
        'status': 'success',
        'data': {
            'settings_obj': serialize(settings_obj),
            'summary': {
                'service_gross': round(svc_gross, 2),
                'service_count': svc_cnt,
                'service_commission': round(total_svc_comm, 2),
                'service_tax': round(total_svc_tax, 2),
                'provider_net_earnings': round(total_prov_net, 2),
                'ecom_gross': round(ecom_gross, 2),
                'ecom_count': ecom_cnt,
                'ecom_commission': round(ecom_commission, 2),
            },
            'provider_earnings': provider_rows,
            'seller_earnings': seller_rows,
        },
    })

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
                if handler in ('super_admin_reports', 'super_admin_payments', 'super_admin_ecom_orders'):
                    start=forms.DateField(required=False).clean(request.GET.get('start_date'))
                    end=forms.DateField(required=False).clean(request.GET.get('end_date'))
                    if start and end and start>end: raise ValidationError('End date must not precede start date.')
                if handler=='super_admin_delivery_tracking':
                    # Include existing declared delivery stages; no transition changes.
                    deliveries_qs=m.ProductOrder.objects.filter(order_status__in=['PACKED','ASSIGNED','PICKED_UP','OUT_FOR_DELIVERY','DELIVERED']).select_related('customer','delivery_partner').order_by('-updated_at')
                    deliveries=Paginator(deliveries_qs,10).get_page(request.GET.get('page'))
                    return render_context('superadmin/delivery_tracking.html',{'deliveries':deliveries})
                if handler=='super_admin_service_category_edit' and not m.Category.objects.filter(pk=kwargs['cat_id'],service_type__in=['quick_service','both']).exists(): return error('Approved service category not found.',404)
                if handler=='super_admin_service_catalog_edit' and not m.QuickService.objects.filter(pk=kwargs['service_id']).exists(): return error('Service not found.',404)
                return view(request,**kwargs)
            if handler in BLOCKED: return error(BLOCKED[handler],409)
            if handler=='super_admin_ecom_return_action' and kwargs.get('action') not in ('approve','reject','refund','note'):
                return error('Invalid return action.',400)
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
                    act=kwargs.get('action')
                    if act=='refund' and ret.status=='REFUNDED': return error('Return has already been refunded.',409)
                    if act in ('approve','reject') and ret.status=='REFUNDED': return error('Refunded return cannot be modified.',409)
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


def _portal_guard(request, allowed_methods):
    if not allowed(request.user):
        return error('Superuser preview access required.', 403)
    if request.method not in allowed_methods:
        return error('Method not allowed.', 405)
    return None


def _recompute_product_rating(product):
    from django.db.models import Avg, Count
    if not product:
        return
    agg = product.reviews.aggregate(avg=Avg('rating'), count=Count('id'))
    cnt = int(agg['count'] or 0)
    product.rating = Decimal(str(round(agg['avg'], 1))) if agg['avg'] is not None else Decimal('0.0')
    product.reviews_count = cnt
    product.save(update_fields=['rating', 'reviews_count'])


def _recompute_vendor_rating(vendor):
    from django.db.models import Avg
    if not vendor:
        return
    profile = getattr(vendor, 'vendor_profile', None)
    if not profile:
        return
    avg = m.ServiceReview.objects.filter(vendor=vendor, status='published').aggregate(avg=Avg('rating'))['avg']
    profile.rating = Decimal(str(round(avg, 1))) if avg is not None else Decimal('0.0')
    profile.save(update_fields=['rating'])


# ── Support Tickets, Feedback & Complaints Portal APIs ────────────────────────

def _serialize_portal_ticket(ticket, include_thread=False):
    cust = ticket.customer
    prof = getattr(cust, 'user_profile', None) if cust else None
    out = {
        'id': ticket.id,
        'ticket_number': ticket.ticket_number,
        'ticket_type': ticket.ticket_type,
        'ticket_type_display': ticket.get_ticket_type_display(),
        'category': ticket.category,
        'category_display': ticket.get_category_display(),
        'customer_id': ticket.customer_id,
        'customer_name': name(cust) if cust else 'Customer',
        'customer_email': getattr(cust, 'email', '') or '',
        'customer_phone': getattr(prof, 'phone_number', '') or '',
        'order_id': ticket.order_id,
        'order_number': ticket.order.order_number if ticket.order else None,
        'booking_id': ticket.booking_id,
        'booking_number': ticket.booking.booking_number if ticket.booking else None,
        'subject': ticket.subject,
        'message': ticket.message,
        'rating': ticket.rating,
        'attachment': ticket.attachment.url if (ticket.attachment and getattr(ticket.attachment, 'name', '')) else None,
        'status': ticket.status,
        'status_display': ticket.get_status_display(),
        'admin_response': ticket.admin_response or '',
        'resolved_by': name(ticket.resolved_by) if ticket.resolved_by else None,
        'resolved_at': ticket.resolved_at,
        'created_at': ticket.created_at,
        'updated_at': ticket.updated_at,
    }
    if include_thread:
        out['thread'] = [
            {
                'id': msg.id,
                'sender_id': msg.sender_id,
                'sender_name': name(msg.sender),
                'sender_role': msg.sender.role,
                'message': msg.message,
                'attachment': msg.attachment.url if (msg.attachment and getattr(msg.attachment, 'name', '')) else None,
                'created_at': msg.created_at,
            }
            for msg in ticket.messages.select_related('sender').all()
        ]
    return out


@never_cache
@csrf_protect
def portal_support_tickets(request):
    from django.db.models import Q
    guard = _portal_guard(request, ('GET',))
    if guard:
        return guard

    base_qs = m.SupportFeedbackTicket.objects.select_related(
        'customer', 'customer__user_profile', 'order', 'booking', 'resolved_by'
    )
    summary = {
        'all': base_qs.count(),
        'open': base_qs.filter(status='open').count(),
        'in_progress': base_qs.filter(status='in_progress').count(),
        'resolved': base_qs.filter(status__in=['resolved', 'closed']).count(),
        'support': base_qs.filter(ticket_type='support').count(),
        'complaint': base_qs.filter(ticket_type='complaint').count(),
        'feedback': base_qs.filter(ticket_type='feedback').count(),
    }

    qs = base_qs
    ticket_type = (request.GET.get('ticket_type') or '').strip().lower()
    if ticket_type in ('support', 'complaint', 'feedback'):
        qs = qs.filter(ticket_type=ticket_type)

    status_filter = (request.GET.get('status') or '').strip().lower()
    if status_filter in ('open', 'in_progress', 'resolved', 'closed'):
        qs = qs.filter(status=status_filter)

    q_text = (request.GET.get('q') or '').strip()
    if q_text:
        qs = qs.filter(
            Q(ticket_number__icontains=q_text)
            | Q(subject__icontains=q_text)
            | Q(message__icontains=q_text)
            | Q(customer__first_name__icontains=q_text)
            | Q(customer__last_name__icontains=q_text)
            | Q(customer__username__icontains=q_text)
            | Q(customer__email__icontains=q_text)
            | Q(customer__user_profile__phone_number__icontains=q_text)
        )

    page_obj = Paginator(qs.order_by('-created_at'), 12).get_page(request.GET.get('page'))
    return JsonResponse({
        'status': 'success',
        'data': {
            'summary': summary,
            'tickets': {
                'items': [_serialize_portal_ticket(t) for t in page_obj.object_list],
                'page': page_obj.number,
                'pages': page_obj.paginator.num_pages,
                'total': page_obj.paginator.count,
            },
            'type_filter': ticket_type,
            'status_filter': status_filter,
            'q': q_text,
        },
    })


@never_cache
@csrf_protect
def portal_support_ticket_detail(request, ticket_number):
    guard = _portal_guard(request, ('GET',))
    if guard:
        return guard

    ticket = m.SupportFeedbackTicket.objects.select_related(
        'customer', 'customer__user_profile', 'order', 'booking', 'resolved_by'
    ).filter(ticket_number__iexact=str(ticket_number).strip()).first()
    if not ticket:
        return error('Ticket not found.', 404)

    return JsonResponse({
        'status': 'success',
        'data': {'ticket': _serialize_portal_ticket(ticket, include_thread=True)},
    })


@never_cache
@csrf_protect
def portal_support_ticket_respond(request, ticket_number):
    from django.utils import timezone
    from .customer_services import notify_customer

    guard = _portal_guard(request, ('POST',))
    if guard:
        return guard

    with transaction.atomic():
        ticket = m.SupportFeedbackTicket.objects.select_for_update().select_related('customer').filter(
            ticket_number__iexact=str(ticket_number).strip()
        ).first()
        if not ticket:
            return error('Ticket not found.', 404)

        new_status = (request.POST.get('status') or ticket.status).strip().lower()
        if new_status not in ('open', 'in_progress', 'resolved', 'closed'):
            return error('Invalid ticket status.', 400)

        admin_response = (request.POST.get('admin_response') or request.POST.get('message') or '').strip()
        if not admin_response and new_status == ticket.status:
            return error('Provide a response message or update the ticket status.', 400)

        ticket.status = new_status
        if admin_response:
            ticket.admin_response = admin_response
            m.SupportTicketMessage.objects.create(ticket=ticket, sender=request.user, message=admin_response)
        if new_status in ('resolved', 'closed'):
            ticket.resolved_by = request.user
            ticket.resolved_at = timezone.now()
        else:
            ticket.resolved_by = None
            ticket.resolved_at = None
        ticket.save()

        notify_customer(
            user=ticket.customer,
            title=f'Support Update: {ticket.ticket_number}',
            message=admin_response or f'Your ticket status is now {ticket.get_status_display()}.',
            notification_type='support',
            reference_id=ticket.ticket_number,
            data={'ticket_number': ticket.ticket_number, 'status': ticket.status},
        )

    return JsonResponse({
        'status': 'success',
        'message': f'Ticket {ticket.ticket_number} updated ({ticket.get_status_display()}).',
        'data': {'ticket': _serialize_portal_ticket(ticket, include_thread=True)},
    })


# ── Promotional Banners Portal APIs ───────────────────────────────────────────

def _banner_target_label(banner):
    if not banner.target_id or banner.target_type == 'none':
        return None
    tid = banner.target_id
    if banner.target_type == 'category':
        obj_t = m.ProductCategory.objects.filter(pk=tid).values_list('name', flat=True).first()
        return obj_t
    if banner.target_type == 'product':
        obj_t = m.Product.objects.filter(pk=tid).values_list('title', flat=True).first()
        return obj_t
    if banner.target_type == 'service_category':
        obj_t = m.Category.objects.filter(pk=tid).values_list('name', flat=True).first()
        return obj_t
    if banner.target_type == 'service':
        obj_t = m.QuickService.objects.filter(pk=tid).values_list('title', flat=True).first()
        return obj_t
    if banner.target_type == 'coupon':
        obj_t = m.Coupon.objects.filter(pk=tid).values_list('code', flat=True).first()
        return obj_t
    return None


def _serialize_portal_banner(banner):
    img_url = ''
    if banner.image and getattr(banner.image, 'name', ''):
        img_url = banner.image.url
    elif banner.image_url:
        img_url = banner.image_url
    return {
        'id': banner.id,
        'title': banner.title,
        'subtitle': banner.subtitle or '',
        'badge_text': banner.badge_text or '',
        'banner_type': banner.banner_type,
        'banner_type_display': banner.get_banner_type_display(),
        'image': img_url,
        'image_url': banner.image_url or '',
        'target_type': banner.target_type,
        'target_id': banner.target_id,
        'target_label': _banner_target_label(banner),
        'coupon_id': banner.coupon_id,
        'coupon_code': banner.coupon.code if banner.coupon else None,
        'order': banner.order,
        'is_active': banner.is_active,
        'valid_from': banner.valid_from,
        'valid_until': banner.valid_until.strftime('%Y-%m-%d') if banner.valid_until else '',
        'created_at': banner.created_at,
    }


def _apply_banner_form(request, banner=None):
    from django.utils import timezone
    title = (request.POST.get('title') or '').strip()
    if not title:
        raise ValidationError('Banner title is required.')

    banner_type = (request.POST.get('banner_type') or 'general').strip().lower()
    if banner_type not in ('general', 'ecommerce', 'service'):
        raise ValidationError('Invalid banner type.')

    target_type = (request.POST.get('target_type') or 'none').strip().lower()
    if target_type not in ('none', 'category', 'product', 'service_category', 'service', 'coupon'):
        raise ValidationError('Invalid target type.')

    target_id_raw = (request.POST.get('target_id') or '').strip()
    target_id = None
    if target_type != 'none' and target_id_raw:
        try:
            target_id = int(target_id_raw)
        except ValueError:
            raise ValidationError('Selected target is invalid.')

    coupon_obj = None
    coupon_id_raw = (request.POST.get('coupon_id') or '').strip()
    if coupon_id_raw:
        coupon_obj = m.Coupon.objects.filter(pk=coupon_id_raw).first()
        if not coupon_obj:
            raise ValidationError('Selected coupon was not found.')

    order_raw = (request.POST.get('order') or '0').strip()
    try:
        order_val = max(0, int(order_raw))
    except ValueError:
        raise ValidationError('Sort order must be a non-negative integer.')

    valid_until = None
    valid_until_raw = (request.POST.get('valid_until') or '').strip()
    if valid_until_raw:
        parsed_date = forms.DateField().clean(valid_until_raw)
        valid_until = timezone.datetime.combine(parsed_date, timezone.datetime.max.time().replace(microsecond=0))

    if 'image' in request.FILES:
        f = request.FILES['image']
        if f.size > 10 * 1024 * 1024:
            raise ValidationError('Banner image must be at most 10 MB.')
        forms.ImageField().clean(f)
        f.seek(0)

    has_uploaded_file = 'image' in request.FILES
    next_image_url = (
        (request.POST.get('image_url') or '').strip()
        if 'image_url' in request.POST
        else ((banner.image_url or '').strip() if banner else '')
    )
    has_existing_file = bool(banner and banner.image and getattr(banner.image, 'name', ''))
    if not (has_uploaded_file or next_image_url or has_existing_file):
        raise ValidationError('Banner image is required. Upload an image file or provide an image URL.')

    obj_b = banner or m.PromotionalBanner()
    obj_b.title = title
    obj_b.subtitle = (request.POST.get('subtitle') or '').strip()
    obj_b.badge_text = (request.POST.get('badge_text') or '').strip()
    obj_b.banner_type = banner_type
    obj_b.target_type = target_type
    obj_b.target_id = target_id
    obj_b.coupon = coupon_obj
    obj_b.order = order_val
    obj_b.valid_until = valid_until
    obj_b.is_active = str(request.POST.get('is_active', '')).lower() in ('on', 'true', '1', 'yes')
    if 'image_url' in request.POST:
        obj_b.image_url = next_image_url
    if has_uploaded_file:
        obj_b.image = request.FILES['image']
    obj_b.save()
    return obj_b


@never_cache
@csrf_protect
def portal_banners(request):
    from django.db.models import Q
    guard = _portal_guard(request, ('GET',))
    if guard:
        return guard

    base_qs = m.PromotionalBanner.objects.select_related('coupon')
    summary = {
        'all': base_qs.count(),
        'active': base_qs.filter(is_active=True).count(),
        'inactive': base_qs.filter(is_active=False).count(),
    }

    qs = base_qs
    banner_type = (request.GET.get('banner_type') or '').strip().lower()
    if banner_type in ('general', 'ecommerce', 'service'):
        qs = qs.filter(banner_type=banner_type)

    status_filter = (request.GET.get('status') or '').strip().lower()
    if status_filter == 'active':
        qs = qs.filter(is_active=True)
    elif status_filter == 'inactive':
        qs = qs.filter(is_active=False)

    q_text = (request.GET.get('q') or '').strip()
    if q_text:
        qs = qs.filter(Q(title__icontains=q_text) | Q(subtitle__icontains=q_text) | Q(badge_text__icontains=q_text))

    page_obj = Paginator(qs.order_by('order', '-created_at'), 12).get_page(request.GET.get('page'))
    coupons = [
        {'id': c_obj.id, 'code': c_obj.code, 'description': c_obj.description or ''}
        for c_obj in m.Coupon.objects.filter(is_active=True).order_by('code')
    ]
    target_options = {
        'category': [
            {'id': c_obj.id, 'label': c_obj.name}
            for c_obj in m.ProductCategory.objects.order_by('name')
        ],
        'product': [
            {'id': p_obj.id, 'label': f"{p_obj.title} ({p_obj.sku})" if p_obj.sku else p_obj.title}
            for p_obj in m.Product.objects.order_by('title')
        ],
        'service_category': [
            {'id': sc_obj.id, 'label': sc_obj.name}
            for sc_obj in m.Category.objects.filter(service_type__in=['quick_service', 'both']).order_by('name')
        ],
        'service': [
            {'id': qs_obj.id, 'label': qs_obj.title}
            for qs_obj in m.QuickService.objects.order_by('title')
        ],
        'coupon': [
            {'id': c_obj.id, 'label': f"{c_obj.code} — {c_obj.description}" if c_obj.description else c_obj.code}
            for c_obj in m.Coupon.objects.order_by('code')
        ],
    }
    return JsonResponse({
        'status': 'success',
        'data': {
            'summary': summary,
            'banners': {
                'items': [_serialize_portal_banner(b) for b in page_obj.object_list],
                'page': page_obj.number,
                'pages': page_obj.paginator.num_pages,
                'total': page_obj.paginator.count,
            },
            'coupons': coupons,
            'target_options': target_options,
            'banner_type': banner_type,
            'status_filter': status_filter,
            'q': q_text,
        },
    })


@never_cache
@csrf_protect
def portal_banner_create(request):
    guard = _portal_guard(request, ('POST',))
    if guard:
        return guard
    try:
        with transaction.atomic():
            banner = _apply_banner_form(request)
        return JsonResponse({
            'status': 'success',
            'message': f'Banner "{banner.title}" created.',
            'data': {'banner': _serialize_portal_banner(banner)},
        })
    except ValidationError as exc:
        return error(' '.join(exc.messages), 400)


@never_cache
@csrf_protect
def portal_banner_edit(request, banner_id):
    guard = _portal_guard(request, ('POST',))
    if guard:
        return guard
    banner = m.PromotionalBanner.objects.filter(pk=banner_id).first()
    if not banner:
        return error('Banner not found.', 404)
    try:
        with transaction.atomic():
            banner = _apply_banner_form(request, banner=banner)
        return JsonResponse({
            'status': 'success',
            'message': f'Banner "{banner.title}" updated.',
            'data': {'banner': _serialize_portal_banner(banner)},
        })
    except ValidationError as exc:
        return error(' '.join(exc.messages), 400)


@never_cache
@csrf_protect
def portal_banner_toggle(request, banner_id):
    guard = _portal_guard(request, ('POST',))
    if guard:
        return guard
    banner = m.PromotionalBanner.objects.filter(pk=banner_id).first()
    if not banner:
        return error('Banner not found.', 404)
    banner.is_active = not banner.is_active
    banner.save(update_fields=['is_active'])
    state = 'activated' if banner.is_active else 'deactivated'
    return JsonResponse({
        'status': 'success',
        'message': f'Banner "{banner.title}" {state}.',
    })


@never_cache
@csrf_protect
def portal_banner_delete(request, banner_id):
    guard = _portal_guard(request, ('POST',))
    if guard:
        return guard
    banner = m.PromotionalBanner.objects.filter(pk=banner_id).first()
    if not banner:
        return error('Banner not found.', 404)
    title = banner.title
    banner.delete()
    return JsonResponse({'status': 'success', 'message': f'Banner "{title}" deleted.'})


# ── Customer Reviews Portal APIs (Product & Home Service) ─────────────────────

@never_cache
@csrf_protect
def portal_reviews(request):
    from django.db.models import Q
    guard = _portal_guard(request, ('GET',))
    if guard:
        return guard

    kind = (request.GET.get('kind') or 'all').strip().lower()
    if kind not in ('all', 'product', 'service'):
        kind = 'all'
    status_filter = (request.GET.get('status') or '').strip().lower()
    rating_filter = (request.GET.get('rating') or '').strip()
    q_text = (request.GET.get('q') or '').strip()

    all_prod_qs = m.ProductReview.objects.select_related('product', 'customer')
    all_srv_qs = m.ServiceReview.objects.select_related('quick_service', 'vendor', 'customer', 'booking')

    prod_total = all_prod_qs.count()
    srv_total = all_srv_qs.count()
    srv_published = all_srv_qs.filter(status='published').count()
    srv_hidden = all_srv_qs.filter(status='hidden').count()

    rows_out = []
    if kind in ('all', 'product') and status_filter not in ('hidden', 'pending'):
        p_qs = all_prod_qs
        if rating_filter.isdigit():
            p_qs = p_qs.filter(rating=int(rating_filter))
        if q_text:
            p_qs = p_qs.filter(
                Q(product__title__icontains=q_text)
                | Q(review_text__icontains=q_text)
                | Q(customer__first_name__icontains=q_text)
                | Q(customer__last_name__icontains=q_text)
                | Q(customer__username__icontains=q_text)
            )
        for pr in p_qs:
            rows_out.append({
                'uid': f'product-{pr.id}',
                'id': pr.id,
                'kind': 'product',
                'target_id': pr.product_id,
                'target_title': pr.product.title if pr.product else 'Product',
                'customer_id': pr.customer_id,
                'customer_name': name(pr.customer),
                'provider_name': None,
                'booking_number': None,
                'rating': pr.rating,
                'title': '',
                'comment': pr.review_text or '',
                'image': None,
                'status': 'published',
                'created_at': pr.created_at,
            })

    if kind in ('all', 'service'):
        s_qs = all_srv_qs
        if status_filter in ('published', 'pending', 'hidden'):
            s_qs = s_qs.filter(status=status_filter)
        if rating_filter.isdigit():
            s_qs = s_qs.filter(rating=int(rating_filter))
        if q_text:
            s_qs = s_qs.filter(
                Q(quick_service__title__icontains=q_text)
                | Q(review_title__icontains=q_text)
                | Q(comment__icontains=q_text)
                | Q(customer__first_name__icontains=q_text)
                | Q(customer__last_name__icontains=q_text)
                | Q(customer__username__icontains=q_text)
                | Q(vendor__first_name__icontains=q_text)
                | Q(vendor__username__icontains=q_text)
            )
        for sr in s_qs:
            rows_out.append({
                'uid': f'service-{sr.id}',
                'id': sr.id,
                'kind': 'service',
                'target_id': sr.quick_service_id,
                'target_title': sr.quick_service.title if sr.quick_service else 'Home Service',
                'customer_id': sr.customer_id,
                'customer_name': name(sr.customer),
                'provider_name': name(sr.vendor),
                'booking_number': sr.booking.booking_number if sr.booking else None,
                'rating': sr.rating,
                'title': sr.review_title or '',
                'comment': sr.comment or '',
                'image': sr.review_image.url if (sr.review_image and getattr(sr.review_image, 'name', '')) else None,
                'status': sr.status,
                'created_at': sr.created_at,
            })

    rows_out.sort(key=lambda r: r['created_at'], reverse=True)
    avg_rating = round(sum(r['rating'] for r in rows_out) / len(rows_out), 1) if rows_out else 0.0

    page_obj = Paginator(rows_out, 15).get_page(request.GET.get('page'))
    return JsonResponse({
        'status': 'success',
        'data': {
            'summary': {
                'all': prod_total + srv_total,
                'product': prod_total,
                'service': srv_total,
                'published_service': srv_published,
                'hidden_service': srv_hidden,
                'avg_rating': avg_rating,
            },
            'reviews': {
                'items': list(page_obj.object_list),
                'page': page_obj.number,
                'pages': page_obj.paginator.num_pages,
                'total': page_obj.paginator.count,
            },
            'kind': kind,
            'status_filter': status_filter,
            'rating_filter': rating_filter,
            'q': q_text,
        },
    })


@never_cache
@csrf_protect
def portal_service_review_status(request, review_id):
    guard = _portal_guard(request, ('POST',))
    if guard:
        return guard
    review = m.ServiceReview.objects.select_related('vendor').filter(pk=review_id).first()
    if not review:
        return error('Service review not found.', 404)

    new_status = (request.POST.get('status') or '').strip().lower()
    if new_status not in ('published', 'pending', 'hidden'):
        return error('Invalid review status.', 400)

    with transaction.atomic():
        review.status = new_status
        review.save(update_fields=['status'])
        _recompute_vendor_rating(review.vendor)

    return JsonResponse({
        'status': 'success',
        'message': f'Service review marked as {review.get_status_display()}.',
    })


@never_cache
@csrf_protect
def portal_service_review_delete(request, review_id):
    guard = _portal_guard(request, ('POST',))
    if guard:
        return guard
    review = m.ServiceReview.objects.select_related('vendor').filter(pk=review_id).first()
    if not review:
        return error('Service review not found.', 404)
    vendor = review.vendor
    with transaction.atomic():
        review.delete()
        _recompute_vendor_rating(vendor)
    return JsonResponse({'status': 'success', 'message': 'Service review deleted.'})


@never_cache
@csrf_protect
def portal_product_review_delete(request, review_id):
    guard = _portal_guard(request, ('POST',))
    if guard:
        return guard
    review = m.ProductReview.objects.select_related('product').filter(pk=review_id).first()
    if not review:
        return error('Product review not found.', 404)
    product = review.product
    with transaction.atomic():
        review.delete()
        _recompute_product_rating(product)
    return JsonResponse({'status': 'success', 'message': 'Product review deleted.'})


@never_cache
@csrf_protect
def portal_ecom_order_unassign(request, order_id):
    """Unassign a delivery partner from an order before pickup and revert status to PACKED."""
    guard = _portal_guard(request, ('POST',))
    if guard:
        return guard
    with transaction.atomic():
        order = m.ProductOrder.objects.select_for_update().filter(pk=order_id).first()
        if not order:
            return error('Order not found.', 404)
        if order.order_status not in ('PACKED', 'ASSIGNED') or order.delivery_partner_id is None:
            return error('Only an assigned order awaiting pickup can be unassigned.', 409)
        order.delivery_partner = None
        order.delivery_assignment_status = 'PENDING'
        order.order_status = 'PACKED'
        order.save(update_fields=['delivery_partner', 'delivery_assignment_status', 'order_status', 'updated_at'])
    return JsonResponse({
        'status': 'success',
        'message': f'Delivery partner removed from {order.order_number}. Order returned to Packed.',
    })


@never_cache
@csrf_protect
def portal_service_booking_unassign(request, booking_id):
    """Unassign a service provider before work starts and revert booking status to pending."""
    guard = _portal_guard(request, ('POST',))
    if guard:
        return guard
    with transaction.atomic():
        booking = m.ServiceBooking.objects.select_for_update().filter(pk=booking_id).first()
        if not booking:
            return error('Service booking not found.', 404)
        if booking.vendor_id is None or booking.status in ('heading', 'in_progress', 'completed', 'cancelled'):
            return error('Only an assigned or accepted booking before dispatch can be unassigned.', 409)
        booking.vendor = None
        booking.status = 'pending'
        booking.save(update_fields=['vendor', 'status', 'updated_at'])
    return JsonResponse({
        'status': 'success',
        'message': f'Service provider unassigned from {booking.booking_number}.',
    })


@never_cache
@csrf_protect
def portal_service_booking_reschedule(request, booking_id):
    """Reschedule a service booking's date and time slot cleanly."""
    from datetime import date
    from django.utils import timezone
    from .customer_services import notify_customer
    from .sindhiga_services_views import _parse_slot_start_time

    guard = _portal_guard(request, ('POST',))
    if guard:
        return guard
    with transaction.atomic():
        booking = m.ServiceBooking.objects.select_for_update().select_related('customer').filter(pk=booking_id).first()
        if not booking:
            return error('Service booking not found.', 404)
        if booking.status in ('in_progress', 'completed', 'cancelled'):
            return error(f"Cannot reschedule a booking in '{booking.status}' status.", 409)

        raw_date = (request.POST.get('scheduled_date') or '').strip()
        if not raw_date:
            return error('Scheduled date is required.', 400)
        try:
            new_date = date.fromisoformat(raw_date)
        except ValueError:
            return error('Scheduled date must use YYYY-MM-DD format.', 400)

        today = timezone.now().date()
        if new_date < today:
            return error('Cannot reschedule a service booking to a past date.', 400)

        slot_id_raw = (request.POST.get('time_slot_id') or '').strip()
        slot_label = (request.POST.get('time_slot') or '').strip()
        slot_obj = None
        if slot_id_raw:
            slot_obj = m.ServiceTimeSlot.objects.filter(pk=slot_id_raw, is_active=True).first()
            if not slot_obj:
                return error('Selected time slot was not found.', 400)
            slot_label = slot_obj.label
        elif not slot_label:
            return error('Select or enter a time slot.', 400)

        parsed_start = _parse_slot_start_time(slot_label, slot_obj)
        booking.scheduled_date = new_date
        booking.time_slot = slot_label
        booking.scheduled_time = parsed_start
        booking.save(update_fields=['scheduled_date', 'time_slot', 'scheduled_time', 'updated_at'])

    notify_customer(
        user=booking.customer,
        title=f'Booking Rescheduled: {booking.booking_number}',
        message=f'Your service booking {booking.booking_number} was rescheduled to {new_date.isoformat()} ({slot_label}).',
        notification_type='booking',
        reference_id=booking.booking_number,
        data={'booking_id': booking.id, 'scheduled_date': new_date.isoformat(), 'time_slot': slot_label},
    )
    return JsonResponse({
        'status': 'success',
        'message': f'{booking.booking_number} rescheduled to {new_date.isoformat()} ({slot_label}).',
    })


@never_cache
@csrf_protect
def portal_ecom_product_approve(request, product_id):
    """Approve a seller-submitted product and publish it to the catalog."""
    guard = _portal_guard(request, ('POST',))
    if guard:
        return guard
    prod = m.Product.objects.filter(pk=product_id).first()
    if not prod:
        return error('Product not found.', 404)
    prod.approval_status = 'approved'
    prod.rejection_reason = ''
    prod.reviewed_at = timezone.now()
    prod.status = 'active' if prod.stock_quantity > 0 else 'out_of_stock'
    prod.save(update_fields=['approval_status', 'rejection_reason', 'reviewed_at', 'status', 'updated_at'])
    return JsonResponse({
        'status': 'success',
        'message': f'Product "{prod.title}" approved and published.',
    })


@never_cache
@csrf_protect
def portal_ecom_product_reject(request, product_id):
    """Reject a seller-submitted product with an admin reason."""
    guard = _portal_guard(request, ('POST',))
    if guard:
        return guard
    prod = m.Product.objects.filter(pk=product_id).first()
    if not prod:
        return error('Product not found.', 404)
    reason = (request.POST.get('reason') or 'Product listing did not meet catalog requirements.').strip()
    prod.approval_status = 'rejected'
    prod.status = 'rejected'
    prod.rejection_reason = reason
    prod.reviewed_at = timezone.now()
    prod.save(update_fields=['approval_status', 'status', 'rejection_reason', 'reviewed_at', 'updated_at'])
    return JsonResponse({
        'status': 'success',
        'message': f'Product "{prod.title}" rejected.',
    })


@never_cache
@csrf_protect
def portal_provider_modes(request, user_id):
    """Allow Admin to toggle Service Provider and/or E-Commerce Vendor capability modes on a partner account."""
    from .seller_services import parse_vendor_modes, partner_modes_list
    guard = _portal_guard(request, ('POST',))
    if guard:
        return guard
    partner = m.CustomUser.objects.filter(pk=user_id, role__in=['SERVICE_PROVIDER', 'VENDOR']).select_related('vendor_profile').first()
    if not partner:
        return error('Partner account not found.', 404)
    vp = getattr(partner, 'vendor_profile', None)
    if not vp:
        vp = m.VendorProfile.objects.create(
            user=partner,
            company_name=partner.get_full_name() or partner.username,
            mobile=partner.username if partner.username.isdigit() else '',
            location=getattr(partner, 'assigned_city', None) or '',
            is_service_provider=True,
            is_ecom_vendor=False,
        )

    is_sp, is_ev, err = parse_vendor_modes(
        request.POST,
        default_service=vp.is_service_provider,
        default_ecom=vp.is_ecom_vendor,
    )
    if err:
        return error(err, 400)
    vp.is_service_provider = is_sp
    vp.is_ecom_vendor = is_ev
    update_fields = ['is_service_provider', 'is_ecom_vendor']

    comm_raw = (request.POST.get('ecom_commission_percent') or '').strip()
    if comm_raw == '':
        if 'ecom_commission_percent' in request.POST:
            vp.ecom_commission_percent = None
            update_fields.append('ecom_commission_percent')
    else:
        try:
            comm_val = Decimal(comm_raw)
        except Exception:
            return error('Invalid e-commerce commission percentage.', 400)
        if comm_val < 0 or comm_val > 100:
            return error('Commission percentage must be between 0 and 100.', 400)
        vp.ecom_commission_percent = comm_val
        update_fields.append('ecom_commission_percent')

    vp.save(update_fields=update_fields)
    modes = partner_modes_list(vp)
    label = ' & '.join(
        'Service Provider' if mode == 'service_provider' else 'E-Commerce Vendor'
        for mode in modes
    )
    return JsonResponse({
        'status': 'success',
        'message': f'{vp.company_name or partner.username} enabled as {label}.',
        'is_service_provider': vp.is_service_provider,
        'is_ecom_vendor': vp.is_ecom_vendor,
        'partner_modes': modes,
    })


@never_cache
@csrf_protect
def portal_ecom_suborder_dispatch(request, sub_order_id):
    """Allow Admin to update 3rd-party courier tracking or assign a platform delivery partner fallback on a SellerOrder."""
    from .seller_services import settle_seller_sub_order_payout, sync_parent_order_from_sub_orders
    guard = _portal_guard(request, ('POST',))
    if guard:
        return guard
    with transaction.atomic():
        sub = m.SellerOrder.objects.select_for_update().select_related('order').filter(pk=sub_order_id).first()
        if not sub:
            return error('Seller sub-order not found.', 404)
        mode = (request.POST.get('fulfillment_mode') or sub.fulfillment_mode or 'third_party').strip()
        if mode not in ('third_party', 'self_delivery', 'platform_delivery'):
            return error('Invalid fulfillment mode.', 400)
        sub.fulfillment_mode = mode
        if 'courier_name' in request.POST:
            sub.courier_name = (request.POST.get('courier_name') or '').strip()
        if 'tracking_number' in request.POST:
            sub.tracking_number = (request.POST.get('tracking_number') or '').strip()
        if 'tracking_url' in request.POST:
            sub.tracking_url = (request.POST.get('tracking_url') or '').strip()
        if 'dispatch_notes' in request.POST:
            sub.dispatch_notes = (request.POST.get('dispatch_notes') or '').strip()
        partner_id = (request.POST.get('partner_id') or '').strip()
        if partner_id.isdigit():
            dp = m.DeliveryPartnerProfile.objects.filter(
                user_id=int(partner_id),
                user__role='DELIVERY_PARTNER',
                user__is_active=True,
                is_verified=True,
            ).select_related('user').first()
            if not dp:
                return error('Select an active, verified delivery partner.', 400)
            sub.delivery_partner = dp.user
            sub.fulfillment_mode = 'platform_delivery'

        new_status = (request.POST.get('status') or '').strip().upper()
        now = timezone.now()
        if new_status in ('CONFIRMED', 'PACKED', 'SHIPPED', 'OUT_FOR_DELIVERY', 'DELIVERED', 'CANCELLED'):
            sub.status = new_status
            if new_status == 'PACKED' and not sub.packed_at:
                sub.packed_at = now
            elif new_status == 'SHIPPED' and not sub.shipped_at:
                sub.shipped_at = now
            elif new_status == 'DELIVERED' and not sub.delivered_at:
                sub.delivered_at = now
            elif new_status == 'CANCELLED' and not sub.cancelled_at:
                sub.cancelled_at = now
        sub.save()
        if sub.status == 'DELIVERED':
            settle_seller_sub_order_payout(sub.id)
        sync_parent_order_from_sub_orders(sub.order)

    return JsonResponse({'status': 'success', 'message': f'Sub-order {sub.sub_order_number} updated.'})


@never_cache
@csrf_protect
def portal_service_approve(request, service_id):
    """Approve a provider-submitted service and publish it for customers."""
    guard = _portal_guard(request, ('POST',))
    if guard:
        return guard
    svc = m.QuickService.objects.filter(pk=service_id).first()
    if not svc:
        return error('Service not found.', 404)
    svc.approval_status = 'approved'
    svc.status = 'active'
    svc.rejection_reason = ''
    svc.reviewed_at = timezone.now()
    svc.save(update_fields=['approval_status', 'status', 'rejection_reason', 'reviewed_at'])
    return JsonResponse({
        'status': 'success',
        'message': f'Service "{svc.title}" approved and published.',
    })


@never_cache
@csrf_protect
def portal_service_reject(request, service_id):
    """Reject a provider-submitted service with an optional admin reason."""
    guard = _portal_guard(request, ('POST',))
    if guard:
        return guard
    svc = m.QuickService.objects.filter(pk=service_id).first()
    if not svc:
        return error('Service not found.', 404)
    reason = (request.POST.get('reason') or 'Service did not meet listing requirements.').strip()
    svc.approval_status = 'rejected'
    svc.status = 'rejected'
    svc.rejection_reason = reason
    svc.reviewed_at = timezone.now()
    svc.save(update_fields=['approval_status', 'status', 'rejection_reason', 'reviewed_at'])
    return JsonResponse({
        'status': 'success',
        'message': f'Service "{svc.title}" rejected.',
    })


def _serialize_pincode_row(row):
    return {
        'id': row.id,
        'pincode': row.pincode,
        'city': row.city,
        'state': row.state,
        'products_available': bool(row.products_available),
        'services_available': bool(row.services_available),
        'is_active': bool(row.is_active),
        'coming_soon_message': row.coming_soon_message or '',
        'created_at': row.created_at,
        'updated_at': row.updated_at,
    }


def _parse_flag(raw, default=False):
    if raw is None or raw == '':
        return default
    return str(raw).strip().lower() in ('true', '1', 'yes', 'on')


@never_cache
def portal_pincodes(request):
    """List, search, and filter serviceable pincodes with summary counters."""
    guard = _portal_guard(request, ('GET',))
    if guard:
        return guard
    q = (request.GET.get('q') or '').strip()
    status_filter = (request.GET.get('status') or '').strip().lower()

    all_qs = m.ServiceablePincode.objects.all().order_by('pincode')
    summary = {
        'all': all_qs.count(),
        'active': all_qs.filter(is_active=True).count(),
        'inactive': all_qs.filter(is_active=False).count(),
        'products': all_qs.filter(is_active=True, products_available=True).count(),
        'services': all_qs.filter(is_active=True, services_available=True).count(),
    }

    qs = all_qs
    if q:
        qs = qs.filter(Q(pincode__icontains=q) | Q(city__icontains=q) | Q(state__icontains=q))
    if status_filter == 'active':
        qs = qs.filter(is_active=True)
    elif status_filter == 'inactive':
        qs = qs.filter(is_active=False)
    elif status_filter == 'products':
        qs = qs.filter(is_active=True, products_available=True)
    elif status_filter == 'services':
        qs = qs.filter(is_active=True, services_available=True)

    page = Paginator(qs, 20).get_page(request.GET.get('page'))
    return JsonResponse({
        'status': 'success',
        'data': {
            'pincodes': {
                'items': [_serialize_pincode_row(r) for r in page.object_list],
                'page': page.number,
                'pages': page.paginator.num_pages,
                'total': page.paginator.count,
            },
            'summary': summary,
        },
    })


@never_cache
@csrf_protect
def portal_pincode_create(request):
    """Add a new serviceable pincode."""
    from .customer_services import normalize_pincode
    guard = _portal_guard(request, ('POST',))
    if guard:
        return guard
    pin = normalize_pincode(request.POST.get('pincode'))
    if not pin or len(pin) < 5 or len(pin) > 10:
        return error('Enter a valid numeric pincode (5 to 10 digits).', 400)
    if m.ServiceablePincode.objects.filter(pincode=pin).exists():
        return error(f'Pincode {pin} already exists.', 400)

    row = m.ServiceablePincode.objects.create(
        pincode=pin,
        city=(request.POST.get('city') or '').strip(),
        state=(request.POST.get('state') or '').strip(),
        products_available=_parse_flag(request.POST.get('products_available'), default=True),
        services_available=_parse_flag(request.POST.get('services_available'), default=True),
        is_active=_parse_flag(request.POST.get('is_active'), default=True),
        coming_soon_message=(request.POST.get('coming_soon_message') or '').strip(),
    )
    return JsonResponse({'status': 'success', 'message': f'Pincode {row.pincode} added.', 'pincode': _serialize_pincode_row(row)}, status=201)


@never_cache
@csrf_protect
def portal_pincode_edit(request, pincode_id):
    """Edit an existing serviceable pincode."""
    from .customer_services import normalize_pincode
    guard = _portal_guard(request, ('POST',))
    if guard:
        return guard
    row = m.ServiceablePincode.objects.filter(pk=pincode_id).first()
    if not row:
        return error('Pincode not found.', 404)
    if 'pincode' in request.POST:
        pin = normalize_pincode(request.POST.get('pincode'))
        if not pin or len(pin) < 5 or len(pin) > 10:
            return error('Enter a valid numeric pincode (5 to 10 digits).', 400)
        if m.ServiceablePincode.objects.filter(pincode=pin).exclude(pk=row.id).exists():
            return error(f'Pincode {pin} already exists.', 400)
        row.pincode = pin
    if 'city' in request.POST:
        row.city = (request.POST.get('city') or '').strip()
    if 'state' in request.POST:
        row.state = (request.POST.get('state') or '').strip()
    if 'products_available' in request.POST:
        row.products_available = _parse_flag(request.POST.get('products_available'), default=row.products_available)
    if 'services_available' in request.POST:
        row.services_available = _parse_flag(request.POST.get('services_available'), default=row.services_available)
    if 'is_active' in request.POST:
        row.is_active = _parse_flag(request.POST.get('is_active'), default=row.is_active)
    if 'coming_soon_message' in request.POST:
        row.coming_soon_message = (request.POST.get('coming_soon_message') or '').strip()
    row.save()
    return JsonResponse({'status': 'success', 'message': f'Pincode {row.pincode} updated.', 'pincode': _serialize_pincode_row(row)})


@never_cache
@csrf_protect
def portal_pincode_toggle(request, pincode_id):
    """Toggle active status for a serviceable pincode."""
    guard = _portal_guard(request, ('POST',))
    if guard:
        return guard
    row = m.ServiceablePincode.objects.filter(pk=pincode_id).first()
    if not row:
        return error('Pincode not found.', 404)
    row.is_active = not row.is_active
    row.save(update_fields=['is_active', 'updated_at'])
    state = 'activated' if row.is_active else 'deactivated (Coming Soon)'
    return JsonResponse({'status': 'success', 'message': f'Pincode {row.pincode} {state}.'})


@never_cache
@csrf_protect
def portal_pincode_delete(request, pincode_id):
    """Delete a serviceable pincode."""
    guard = _portal_guard(request, ('POST',))
    if guard:
        return guard
    row = m.ServiceablePincode.objects.filter(pk=pincode_id).first()
    if not row:
        return error('Pincode not found.', 404)
    pin = row.pincode
    row.delete()
    return JsonResponse({'status': 'success', 'message': f'Pincode {pin} deleted.'})
