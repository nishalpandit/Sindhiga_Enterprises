"""E-Commerce Vendor APIs using the unified Service Provider / Vendor login & VendorProfile (is_ecom_vendor=True)."""

import json
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import Q, Sum
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from .Api_views import _parse_api_request, _serialize_vendor_profile_data
from .customer_services import (
    PROVIDER_ROLES,
    abs_media_url,
    get_order_item_images,
    notify_customer,
    paginate_items,
)
from .models import (
    AuthToken,
    PayoutRequest,
    Product,
    ProductCategory,
    ProductImage,
    ProductSubCategory,
    SellerOrder,
    VendorProfile,
    VendorWallet,
    WalletTransaction,
)
from .seller_services import (
    effective_seller_commission_percent,
    generate_product_sku,
    partner_modes_list,
    settle_seller_sub_order_payout,
    sync_parent_order_from_sub_orders,
)


def _ecom_vendor_auth(request):
    """Authenticate existing Vendor/Provider Bearer or session user and require is_ecom_vendor=True."""
    auth_header = request.headers.get('Authorization') or request.META.get('HTTP_AUTHORIZATION', '')
    token_key = None
    if auth_header:
        parts = auth_header.strip().split()
        if len(parts) == 2 and parts[0].lower() in ('bearer', 'token'):
            token_key = parts[1].strip()
        elif len(parts) == 1:
            token_key = parts[0].strip()

    user = None
    if token_key:
        tok = AuthToken.objects.select_related('user').filter(key=token_key).first()
        if tok:
            user = tok.user
    elif request.user.is_authenticated:
        user = request.user

    if not user:
        return None, None, JsonResponse({'status': 'error', 'message': 'Authentication required.'}, status=401)
    if not user.is_active:
        return None, None, JsonResponse({'status': 'error', 'message': 'Vendor account is inactive or suspended.'}, status=403)
    if getattr(user, 'role', None) not in PROVIDER_ROLES and not user.is_superuser:
        return None, None, JsonResponse(
            {'status': 'error', 'message': 'Access denied. Vendor / Service Provider account required.'},
            status=403,
        )

    vp, _ = VendorProfile.objects.get_or_create(user=user)
    if not vp.is_ecom_vendor and not user.is_superuser:
        return None, None, JsonResponse(
            {
                'status': 'error',
                'message': 'E-Commerce Vendor option is not enabled on this account. Enable Vendor or Both in your profile.',
            },
            status=403,
        )
    return user, vp, None


def _serialize_vendor_product(p, request=None):
    cover = abs_media_url(request, p.image, p.image_url)
    gallery = [
        {'id': gi.id, 'url': abs_media_url(request, gi.image), 'order': gi.order}
        for gi in p.gallery_images.all()
        if gi.image
    ]
    return {
        'id': p.id,
        'title': p.title,
        'brand': p.brand or '',
        'sku': p.sku or '',
        'category_id': p.category_id,
        'category_name': p.category.name if p.category else '',
        'subcategory_id': p.subcategory_id,
        'subcategory_name': p.subcategory.name if p.subcategory else '',
        'mrp_price': float(p.mrp_price),
        'sale_price': float(p.sale_price),
        'discount_percent': p.discount_percent,
        'stock_quantity': p.stock_quantity,
        'unit': p.unit,
        'status': p.status,
        'approval_status': p.approval_status,
        'rejection_reason': p.rejection_reason or '',
        'reviewed_at': p.reviewed_at.strftime('%Y-%m-%d %H:%M') if p.reviewed_at else None,
        'description': p.description or '',
        'specifications': p.specifications or {},
        'image': cover,
        'gallery_images': gallery,
        'is_featured': p.is_featured,
        'created_at': p.created_at.strftime('%Y-%m-%d %H:%M'),
        'updated_at': p.updated_at.strftime('%Y-%m-%d %H:%M'),
    }


def _serialize_vendor_sub_order(sub, request=None):
    order = sub.order
    items = []
    for it in sub.items.select_related('product').prefetch_related('product__gallery_images').all():
        imgs = get_order_item_images(it, request=request)
        items.append({
            'id': it.id,
            'product_id': it.product_id,
            'product_title': it.product_title,
            'product_image': imgs[0] if imgs else '',
            'unit_price': float(it.unit_price),
            'quantity': it.quantity,
            'total_price': float(it.total_price),
        })
    return {
        'sub_order_id': sub.id,
        'sub_order_number': sub.sub_order_number,
        'order_id': order.id,
        'order_number': order.order_number,
        'status': sub.status,
        'status_display': sub.get_status_display(),
        'parent_order_status': order.order_status,
        'payment_method': order.payment_method,
        'payment_status': order.payment_status,
        'customer_name': order.customer_name,
        'customer_phone': order.customer_phone,
        'shipping_address': {
            'address': order.delivery_address_text,
            'city': order.delivery_city,
            'state': order.delivery_state,
            'pincode': order.delivery_pincode,
        },
        'items_subtotal': float(sub.items_subtotal),
        'coupon_discount': float(sub.coupon_discount),
        'commission_percent': float(sub.commission_percent),
        'commission_amount': float(sub.commission_amount),
        'net_seller_payout': float(sub.net_seller_payout),
        'payout_credited': sub.payout_credited,
        'fulfillment_mode': sub.fulfillment_mode,
        'courier_name': sub.courier_name,
        'tracking_number': sub.tracking_number,
        'tracking_url': sub.tracking_url,
        'dispatch_notes': sub.dispatch_notes,
        'delivery_partner': (
            {
                'id': sub.delivery_partner_id,
                'name': sub.delivery_partner.get_full_name() or sub.delivery_partner.username,
            }
            if sub.delivery_partner_id
            else None
        ),
        'items': items,
        'packed_at': sub.packed_at.strftime('%Y-%m-%d %H:%M') if sub.packed_at else None,
        'shipped_at': sub.shipped_at.strftime('%Y-%m-%d %H:%M') if sub.shipped_at else None,
        'delivered_at': sub.delivered_at.strftime('%Y-%m-%d %H:%M') if sub.delivered_at else None,
        'created_at': sub.created_at.strftime('%Y-%m-%d %H:%M'),
    }


def seller_dashboard_api(request):
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required.'}, status=405)
    user, vp, err = _ecom_vendor_auth(request)
    if err:
        return err
    wallet, _ = VendorWallet.objects.get_or_create(vendor=user)

    prods = Product.objects.filter(seller=user)
    subs = SellerOrder.objects.filter(seller=user)
    delivered_rev = subs.filter(status='DELIVERED').aggregate(s=Sum('net_seller_payout'))['s'] or Decimal('0.00')

    return JsonResponse({
        'status': 'success',
        'vendor': _serialize_vendor_profile_data(user, request=request),
        'partner_modes': partner_modes_list(vp),
        'summary': {
            'products': {
                'total': prods.count(),
                'active': prods.filter(status='active', approval_status='approved').count(),
                'pending_approval': prods.filter(approval_status='pending').count(),
                'rejected': prods.filter(approval_status='rejected').count(),
                'out_of_stock': prods.filter(status='out_of_stock').count(),
            },
            'orders': {
                'total': subs.count(),
                'pending': subs.filter(status='PENDING').count(),
                'confirmed': subs.filter(status='CONFIRMED').count(),
                'packed': subs.filter(status='PACKED').count(),
                'shipped': subs.filter(status__in=('SHIPPED', 'OUT_FOR_DELIVERY')).count(),
                'delivered': subs.filter(status='DELIVERED').count(),
                'cancelled': subs.filter(status='CANCELLED').count(),
            },
            'wallet': {
                'available_balance': float(wallet.available_balance),
                'total_earned': float(wallet.total_earned),
                'total_withdrawn': float(wallet.total_withdrawn),
                'delivered_payout_total': float(delivered_rev),
                'commission_percent': float(effective_seller_commission_percent(user)),
            },
        },
    })


def seller_categories_api(request):
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required.'}, status=405)
    _, _, err = _ecom_vendor_auth(request)
    if err:
        return err
    cats = ProductCategory.objects.filter(status='active').prefetch_related('subcategories').order_by('order', 'name')
    out = []
    for c in cats:
        out.append({
            'id': c.id,
            'name': c.name,
            'image': abs_media_url(request, c.image) if c.image else '',
            'subcategories': [
                {'id': s.id, 'name': s.name}
                for s in c.subcategories.filter(status='active').order_by('order', 'name')
            ],
        })
    return JsonResponse({'status': 'success', 'categories': out})


@csrf_exempt
def seller_products_api(request):
    user, vp, err = _ecom_vendor_auth(request)
    if err:
        return err

    if request.method == 'GET':
        qs = Product.objects.filter(seller=user).select_related('category', 'subcategory').prefetch_related('gallery_images')
        status_f = (request.GET.get('status') or '').strip()
        if status_f:
            qs = qs.filter(status=status_f)
        appr_f = (request.GET.get('approval_status') or '').strip()
        if appr_f:
            qs = qs.filter(approval_status=appr_f)
        q = (request.GET.get('search') or request.GET.get('q') or '').strip()
        if q:
            qs = qs.filter(Q(title__icontains=q) | Q(sku__icontains=q) | Q(brand__icontains=q))
        page_qs, meta = paginate_items(qs.order_by('-created_at'), request)
        return JsonResponse({
            'status': 'success',
            'pagination': meta,
            'products': [_serialize_vendor_product(p, request=request) for p in page_qs],
        })

    if request.method == 'POST':
        data = _parse_api_request(request)
        title = (data.get('title') or '').strip()
        cat_id = data.get('category_id') or data.get('category')
        sub_id = data.get('subcategory_id') or data.get('subcategory')
        if not title or not cat_id:
            return JsonResponse({'status': 'error', 'message': 'title and category_id are required.'}, status=400)

        cat = ProductCategory.objects.filter(pk=cat_id).first()
        if not cat:
            return JsonResponse({'status': 'error', 'message': 'Selected category not found.'}, status=404)
        sub = ProductSubCategory.objects.filter(pk=sub_id, category=cat).first() if sub_id else None

        try:
            sale_price = Decimal(str(data.get('sale_price') or data.get('price') or ''))
            mrp_raw = data.get('mrp_price') or data.get('mrp')
            mrp_price = Decimal(str(mrp_raw)) if mrp_raw not in (None, '') else sale_price
            stock_qty = int(data.get('stock_quantity', 10))
        except (InvalidOperation, ValueError, TypeError):
            return JsonResponse({'status': 'error', 'message': 'Invalid price, MRP, or stock quantity.'}, status=400)

        if sale_price <= Decimal('0.00') or mrp_price < sale_price or stock_qty < 0:
            return JsonResponse(
                {'status': 'error', 'message': 'sale_price must be > 0, mrp_price >= sale_price, and stock_quantity >= 0.'},
                status=400,
            )

        store_fallback = vp.company_name or user.get_full_name() or user.username
        brand = (data.get('brand') or '').strip() or store_fallback
        raw_sku = (data.get('sku') or '').strip().upper()
        if raw_sku and Product.objects.filter(sku__iexact=raw_sku).exists():
            return JsonResponse({'status': 'error', 'message': f'SKU "{raw_sku}" already exists.'}, status=400)
        sku = raw_sku or generate_product_sku(title, brand, cat)

        specs = data.get('specifications')
        if isinstance(specs, str):
            try:
                specs = json.loads(specs) if specs.strip() else {}
            except Exception:
                specs = {}
        elif not isinstance(specs, dict):
            specs = {}

        prod = Product.objects.create(
            seller=user,
            title=title,
            category=cat,
            subcategory=sub,
            brand=brand,
            description=(data.get('description') or '').strip(),
            specifications=specs,
            mrp_price=mrp_price,
            sale_price=sale_price,
            stock_quantity=stock_qty,
            sku=sku,
            unit=(data.get('unit') or '1 Unit').strip() or '1 Unit',
            image=request.FILES.get('image') or request.FILES.get('main_image'),
            image_url=(data.get('image_url') or '').strip() or None,
            status='pending_approval',
            approval_status='pending',
        )
        for idx, gf in enumerate(request.FILES.getlist('gallery_images')):
            ProductImage.objects.create(product=prod, image=gf, order=idx)

        return JsonResponse({
            'status': 'success',
            'message': 'Product submitted for admin approval.',
            'product': _serialize_vendor_product(prod, request=request),
        }, status=201)

    return JsonResponse({'status': 'error', 'message': 'GET or POST required.'}, status=405)


@csrf_exempt
def seller_product_detail_api(request, product_id):
    user, _, err = _ecom_vendor_auth(request)
    if err:
        return err
    prod = Product.objects.filter(pk=product_id, seller=user).select_related('category', 'subcategory').prefetch_related('gallery_images').first()
    if not prod:
        return JsonResponse({'status': 'error', 'message': 'Product not found.'}, status=404)

    if request.method == 'GET':
        return JsonResponse({'status': 'success', 'product': _serialize_vendor_product(prod, request=request)})

    if request.method in ('POST', 'PUT', 'PATCH'):
        data = _parse_api_request(request)
        if 'title' in data and str(data['title']).strip():
            prod.title = str(data['title']).strip()
        if 'category_id' in data or 'category' in data:
            cid = data.get('category_id') or data.get('category')
            cat = ProductCategory.objects.filter(pk=cid).first()
            if not cat:
                return JsonResponse({'status': 'error', 'message': 'Category not found.'}, status=404)
            prod.category = cat
        if 'subcategory_id' in data or 'subcategory' in data:
            sid = data.get('subcategory_id') or data.get('subcategory')
            prod.subcategory = ProductSubCategory.objects.filter(pk=sid, category=prod.category).first() if sid else None

        try:
            if 'sale_price' in data or 'price' in data:
                prod.sale_price = Decimal(str(data.get('sale_price') or data.get('price')))
            if 'mrp_price' in data or 'mrp' in data:
                prod.mrp_price = Decimal(str(data.get('mrp_price') or data.get('mrp')))
            if 'stock_quantity' in data:
                prod.stock_quantity = int(data['stock_quantity'])
        except (InvalidOperation, ValueError, TypeError):
            return JsonResponse({'status': 'error', 'message': 'Invalid price, MRP, or stock quantity.'}, status=400)

        if prod.sale_price <= Decimal('0.00') or prod.mrp_price < prod.sale_price or prod.stock_quantity < 0:
            return JsonResponse({'status': 'error', 'message': 'Invalid pricing or stock bounds.'}, status=400)

        if 'brand' in data:
            prod.brand = (data['brand'] or '').strip() or prod.brand
        if 'sku' in data and str(data['sku']).strip():
            new_sku = str(data['sku']).strip().upper()
            if Product.objects.filter(sku__iexact=new_sku).exclude(pk=prod.id).exists():
                return JsonResponse({'status': 'error', 'message': f'SKU "{new_sku}" already exists.'}, status=400)
            prod.sku = new_sku
        if 'unit' in data and str(data['unit']).strip():
            prod.unit = str(data['unit']).strip()
        if 'description' in data:
            prod.description = str(data['description'] or '').strip()
        if 'image' in request.FILES or 'main_image' in request.FILES:
            prod.image = request.FILES.get('image') or request.FILES.get('main_image')
        for offset, gf in enumerate(request.FILES.getlist('gallery_images')):
            ProductImage.objects.create(product=prod, image=gf, order=prod.gallery_images.count() + offset + 1)

        prod.status = 'pending_approval'
        prod.approval_status = 'pending'
        prod.rejection_reason = ''
        prod.save()
        return JsonResponse({
            'status': 'success',
            'message': 'Product updated and submitted for admin approval.',
            'product': _serialize_vendor_product(prod, request=request),
        })

    if request.method == 'DELETE':
        title = prod.title
        prod.delete()
        return JsonResponse({'status': 'success', 'message': f'Product "{title}" deleted.'})

    return JsonResponse({'status': 'error', 'message': 'Method not allowed.'}, status=405)


@csrf_exempt
def seller_product_stock_api(request, product_id):
    """Update inventory stock on an existing vendor product without resetting admin approval."""
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'POST method required.'}, status=405)
    user, _, err = _ecom_vendor_auth(request)
    if err:
        return err
    prod = Product.objects.filter(pk=product_id, seller=user).first()
    if not prod:
        return JsonResponse({'status': 'error', 'message': 'Product not found.'}, status=404)

    data = _parse_api_request(request)
    try:
        qty = int(data.get('stock_quantity', ''))
    except (ValueError, TypeError):
        return JsonResponse({'status': 'error', 'message': 'Valid integer stock_quantity required.'}, status=400)
    if qty < 0:
        return JsonResponse({'status': 'error', 'message': 'stock_quantity must be >= 0.'}, status=400)

    prod.stock_quantity = qty
    if prod.approval_status == 'approved':
        if qty == 0 and prod.status == 'active':
            prod.status = 'out_of_stock'
        elif qty > 0 and prod.status == 'out_of_stock':
            prod.status = 'active'
    prod.save(update_fields=['stock_quantity', 'status', 'updated_at'])
    return JsonResponse({
        'status': 'success',
        'message': f'Stock updated to {qty}.',
        'product': _serialize_vendor_product(prod, request=request),
    })


def seller_orders_api(request):
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required.'}, status=405)
    user, _, err = _ecom_vendor_auth(request)
    if err:
        return err

    qs = (
        SellerOrder.objects.filter(seller=user)
        .select_related('order', 'seller', 'delivery_partner')
        .prefetch_related('items', 'items__product')
        .order_by('-created_at')
    )
    st = (request.GET.get('status') or '').strip().upper()
    if st:
        qs = qs.filter(status=st)
    q = (request.GET.get('search') or request.GET.get('q') or '').strip()
    if q:
        qs = qs.filter(
            Q(sub_order_number__icontains=q)
            | Q(order__order_number__icontains=q)
            | Q(order__customer_name__icontains=q)
            | Q(tracking_number__icontains=q)
        )
    page_qs, meta = paginate_items(qs, request)
    return JsonResponse({
        'status': 'success',
        'pagination': meta,
        'orders': [_serialize_vendor_sub_order(s, request=request) for s in page_qs],
    })


def seller_order_detail_api(request, sub_order_id):
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required.'}, status=405)
    user, _, err = _ecom_vendor_auth(request)
    if err:
        return err
    sub = (
        SellerOrder.objects.filter(pk=sub_order_id, seller=user)
        .select_related('order', 'seller', 'delivery_partner')
        .prefetch_related('items', 'items__product')
        .first()
    )
    if not sub:
        return JsonResponse({'status': 'error', 'message': 'Vendor sub-order not found.'}, status=404)
    return JsonResponse({'status': 'success', 'order': _serialize_vendor_sub_order(sub, request=request)})


@csrf_exempt
@transaction.atomic
def seller_order_update_status_api(request, sub_order_id):
    """Advance SellerOrder status & attach 3rd-party courier tracking / self-delivery / platform fallback."""
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'POST method required.'}, status=405)
    user, _, err = _ecom_vendor_auth(request)
    if err:
        return err

    sub = SellerOrder.objects.select_for_update().select_related('order').filter(pk=sub_order_id, seller=user).first()
    if not sub:
        return JsonResponse({'status': 'error', 'message': 'Vendor sub-order not found.'}, status=404)

    data = _parse_api_request(request)
    target = (data.get('status') or '').strip().upper()
    valid_transitions = {
        'PENDING': ('CONFIRMED', 'PACKED', 'CANCELLED'),
        'CONFIRMED': ('PACKED', 'SHIPPED', 'CANCELLED'),
        'PACKED': ('SHIPPED', 'OUT_FOR_DELIVERY'),
        'SHIPPED': ('OUT_FOR_DELIVERY', 'DELIVERED'),
        'OUT_FOR_DELIVERY': ('DELIVERED',),
    }

    if target not in valid_transitions.get(sub.status, ()):
        return JsonResponse(
            {'status': 'error', 'message': f"Cannot transition sub-order from '{sub.status}' to '{target}'."},
            status=400,
        )

    fulfillment_mode = (data.get('fulfillment_mode') or sub.fulfillment_mode or 'third_party').strip()
    if fulfillment_mode not in ('third_party', 'self_delivery', 'platform_delivery'):
        return JsonResponse({'status': 'error', 'message': 'Invalid fulfillment_mode.'}, status=400)
    sub.fulfillment_mode = fulfillment_mode

    if 'courier_name' in data:
        sub.courier_name = str(data.get('courier_name') or '').strip()
    if 'tracking_number' in data:
        sub.tracking_number = str(data.get('tracking_number') or '').strip()
    if 'tracking_url' in data:
        sub.tracking_url = str(data.get('tracking_url') or '').strip()
    if 'dispatch_notes' in data:
        sub.dispatch_notes = str(data.get('dispatch_notes') or '').strip()

    if target == 'SHIPPED' and fulfillment_mode == 'third_party':
        if not sub.courier_name or not sub.tracking_number:
            return JsonResponse(
                {'status': 'error', 'message': 'courier_name and tracking_number are required for 3rd-party shipping.'},
                status=400,
            )

    now = timezone.now()
    sub.status = target
    if target == 'PACKED' and not sub.packed_at:
        sub.packed_at = now
    elif target == 'SHIPPED' and not sub.shipped_at:
        if not sub.packed_at:
            sub.packed_at = now
        sub.shipped_at = now
    elif target == 'DELIVERED':
        if not sub.shipped_at:
            sub.shipped_at = now
        sub.delivered_at = now
    elif target == 'CANCELLED':
        sub.cancelled_at = now
        for it in sub.items.select_related('product').all():
            if it.product_id:
                p = Product.objects.select_for_update().filter(pk=it.product_id).first()
                if p:
                    p.stock_quantity += it.quantity
                    if p.status == 'out_of_stock' and p.stock_quantity > 0:
                        p.status = 'active'
                    p.save(update_fields=['stock_quantity', 'status'])

    sub.save()

    if target == 'DELIVERED':
        settle_seller_sub_order_payout(sub.id)
    sync_parent_order_from_sub_orders(sub.order)

    if target in ('SHIPPED', 'OUT_FOR_DELIVERY', 'DELIVERED'):
        track_info = f" via {sub.courier_name} (Tracking: {sub.tracking_number})" if sub.courier_name and sub.tracking_number else ""
        notify_customer(
            user=sub.order.customer,
            title=f"Order Update: {sub.order.order_number}",
            message=f"Items in {sub.sub_order_number} marked as {sub.get_status_display()}{track_info}.",
            notification_type='order',
            reference_id=sub.order.order_number,
            data={'order_id': sub.order_id, 'sub_order_id': sub.id, 'status': target},
        )

    return JsonResponse({
        'status': 'success',
        'message': f'{sub.sub_order_number} updated to {target}.',
        'order': _serialize_vendor_sub_order(sub, request=request),
    })


def seller_earnings_api(request):
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required.'}, status=405)
    user, _, err = _ecom_vendor_auth(request)
    if err:
        return err
    wallet, _ = VendorWallet.objects.get_or_create(vendor=user)
    txns = [
        {
            'id': t.id,
            'amount': float(t.amount),
            'transaction_type': t.transaction_type,
            'description': t.description,
            'created_at': t.created_at.strftime('%Y-%m-%d %H:%M'),
        }
        for t in WalletTransaction.objects.filter(wallet=wallet).order_by('-created_at')[:30]
    ]
    return JsonResponse({
        'status': 'success',
        'earnings': {
            'available_balance': float(wallet.available_balance),
            'total_earned': float(wallet.total_earned),
            'total_withdrawn': float(wallet.total_withdrawn),
            'commission_percent': float(effective_seller_commission_percent(user)),
            'transactions': txns,
        },
    })


@csrf_exempt
@transaction.atomic
def seller_payouts_api(request):
    user, _, err = _ecom_vendor_auth(request)
    if err:
        return err
    wallet, _ = VendorWallet.objects.select_for_update().get_or_create(vendor=user)

    if request.method == 'GET':
        rows = [
            {
                'id': pr.id,
                'amount': float(pr.amount),
                'payout_method': pr.payout_method,
                'status': pr.status,
                'admin_notes': pr.admin_remarks or '',
                'requested_at': pr.requested_at.strftime('%Y-%m-%d %H:%M'),
                'processed_at': pr.processed_at.strftime('%Y-%m-%d %H:%M') if pr.processed_at else None,
            }
            for pr in PayoutRequest.objects.filter(vendor=user).order_by('-requested_at')[:30]
        ]
        return JsonResponse({'status': 'success', 'payouts': rows, 'available_balance': float(wallet.available_balance)})

    if request.method == 'POST':
        data = _parse_api_request(request)
        try:
            amt = Decimal(str(data.get('amount') or ''))
        except (InvalidOperation, ValueError, TypeError):
            return JsonResponse({'status': 'error', 'message': 'Valid payout amount required.'}, status=400)
        method = (data.get('payout_method') or 'bank').strip().lower()
        if method not in ('bank', 'upi'):
            return JsonResponse({'status': 'error', 'message': "payout_method must be 'bank' or 'upi'."}, status=400)
        if amt <= Decimal('0.00') or amt > wallet.available_balance:
            return JsonResponse(
                {'status': 'error', 'message': f'Amount must be between 0.01 and ₹{wallet.available_balance:.2f}.'},
                status=400,
            )

        pr = PayoutRequest.objects.create(
            vendor=user,
            amount=amt,
            payout_method=method,
            account_holder_name=(data.get('account_holder_name') or user.get_full_name() or '').strip(),
            account_number=(data.get('account_number') or '').strip(),
            ifsc_code=(data.get('ifsc_code') or '').strip().upper(),
            upi_id=(data.get('upi_id') or '').strip(),
        )
        wallet.available_balance -= amt
        wallet.total_withdrawn += amt
        wallet.save(update_fields=['available_balance', 'total_withdrawn', 'updated_at'])
        WalletTransaction.objects.create(
            wallet=wallet,
            transaction_type='debit',
            amount=amt,
            description=f'Vendor e-commerce payout request #{pr.id} ({method.upper()})',
        )
        return JsonResponse({
            'status': 'success',
            'message': f'Payout request of ₹{amt:.2f} submitted.',
            'payout_id': pr.id,
            'available_balance': float(wallet.available_balance),
        }, status=201)

    return JsonResponse({'status': 'error', 'message': 'GET or POST required.'}, status=405)
