import json
from decimal import Decimal
from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.utils import timezone
from django.db import transaction
from django.db.models import Q, Avg, Count, Min, Max

from .models import (
    CustomUser, AuthToken, CustomerAddress,
    ProductCategory, ProductSubCategory, Product, ProductImage,
    Cart, Wishlist, Coupon, ProductOrder, SellerOrder, OrderItem, ReturnRequest, ProductReview
)
from .seller_services import (
    approved_catalog_q,
    seller_display_name,
    split_order_into_seller_orders,
)
from .gst_invoice import (
    build_order_gst_invoice,
    compact_gst_summary,
    render_gst_invoice_html,
)
from .customer_services import (
    abs_media_url,
    credit_customer_wallet,
    debit_customer_wallet,
    get_customer_phone,
    get_order_item_images,
    notify_customer,
    paginate_items,
)


def _auth_user(request):
    """Robust helper for mobile Bearer token, header, param, and session auth."""
    auth_header = request.headers.get('Authorization') or request.META.get('HTTP_AUTHORIZATION', '')
    token_key = None
    if auth_header:
        parts = auth_header.strip().split()
        if len(parts) == 2 and parts[0].lower() in ['bearer', 'token']:
            token_key = parts[1]
        elif len(parts) == 1:
            token_key = parts[0]

    if not token_key:
        token_key = request.GET.get('token') or request.POST.get('token')

    if not token_key:
        try:
            if request.body:
                body_json = json.loads(request.body.decode('utf-8'))
                token_key = body_json.get('token') or body_json.get('bearer_token')
        except Exception:
            pass

    if token_key:
        token_obj = AuthToken.objects.filter(key=token_key).select_related('user').first()
        if token_obj and token_obj.user.is_active:
            return token_obj.user
        return None

    if hasattr(request, 'user') and request.user and request.user.is_authenticated and request.user.is_active:
        return request.user
    return None


def _get_payload(request):
    """Extracts payload regardless of JSON, multipart form data, or URL-encoded."""
    data = {}
    content_type = (request.content_type or '').lower()
    if 'application/json' in content_type:
        try:
            if request.body:
                parsed = json.loads(request.body.decode('utf-8'))
                if isinstance(parsed, dict):
                    data = parsed
        except Exception:
            pass
    if not data:
        data = {k: v for k, v in request.POST.items()}
    if not data and request.method == 'GET':
        data = {k: v for k, v in request.GET.items()}
    return data


def _parse_positive_int(raw, default=None):
    try:
        return int(raw)
    except (ValueError, TypeError):
        return default


def _get_customer_order(order_id, user):
    if str(order_id).isdigit():
        return ProductOrder.objects.filter(id=int(order_id), customer=user).first()
    return ProductOrder.objects.filter(order_number=str(order_id).strip(), customer=user).first()


def _serialize_order_items(order, request=None):
    items = []
    for it in order.items.select_related('product', 'seller', 'seller__seller_profile', 'seller_order').prefetch_related('product__gallery_images').all():
        imgs = get_order_item_images(it, request=request)
        items.append({
            'id': it.id,
            'product_id': it.product_id,
            'product_title': it.product_title,
            'product_image': imgs[0] if imgs else '',
            'product_images': imgs,
            'seller_id': it.seller_id,
            'seller_name': seller_display_name(it.seller),
            'sub_order_number': it.seller_order.sub_order_number if it.seller_order_id else None,
            'unit_price': float(it.unit_price),
            'quantity': it.quantity,
            'total_price': float(it.total_price),
        })
    return items


def _serialize_sub_orders(order, items):
    items_by_sub = {}
    for it in items:
        key = it.get('sub_order_number') or ''
        items_by_sub.setdefault(key, []).append(it)
    out = []
    for sub in order.sub_orders.select_related('seller', 'seller__vendor_profile', 'delivery_partner').order_by('id'):
        out.append({
            'sub_order_id': sub.id,
            'sub_order_number': sub.sub_order_number,
            'seller_id': sub.seller_id,
            'seller_name': seller_display_name(sub.seller),
            'status': sub.status,
            'status_display': sub.get_status_display(),
            'fulfillment_mode': sub.fulfillment_mode,
            'courier_name': sub.courier_name,
            'tracking_number': sub.tracking_number,
            'tracking_url': sub.tracking_url,
            'dispatch_notes': sub.dispatch_notes,
            'items_subtotal': float(sub.items_subtotal),
            'coupon_discount': float(sub.coupon_discount),
            'items': items_by_sub.get(sub.sub_order_number, []),
        })
    return out


def _order_timeline(order):
    timeline = [
        {'step': 'Placed', 'status': 'PENDING', 'done': True, 'timestamp': order.created_at.strftime('%Y-%m-%d %H:%M')},
        {'step': 'Confirmed', 'status': 'CONFIRMED', 'done': order.confirmed_at is not None or order.order_status in ('CONFIRMED', 'PACKED', 'ASSIGNED', 'PICKED_UP', 'OUT_FOR_DELIVERY', 'DELIVERED', 'RETURN_REQUESTED', 'RETURNED'), 'timestamp': order.confirmed_at.strftime('%Y-%m-%d %H:%M') if order.confirmed_at else None},
        {'step': 'Packed', 'status': 'PACKED', 'done': order.packed_at is not None or order.order_status in ('PACKED', 'ASSIGNED', 'PICKED_UP', 'OUT_FOR_DELIVERY', 'DELIVERED', 'RETURN_REQUESTED', 'RETURNED'), 'timestamp': order.packed_at.strftime('%Y-%m-%d %H:%M') if order.packed_at else None},
        {'step': 'Picked Up', 'status': 'PICKED_UP', 'done': order.picked_up_at is not None or order.order_status in ('PICKED_UP', 'OUT_FOR_DELIVERY', 'DELIVERED', 'RETURN_REQUESTED', 'RETURNED'), 'timestamp': order.picked_up_at.strftime('%Y-%m-%d %H:%M') if order.picked_up_at else None},
        {'step': 'Out for Delivery', 'status': 'OUT_FOR_DELIVERY', 'done': order.order_status in ('OUT_FOR_DELIVERY', 'DELIVERED', 'RETURN_REQUESTED', 'RETURNED'), 'timestamp': None},
        {'step': 'Delivered', 'status': 'DELIVERED', 'done': order.delivered_at is not None or order.order_status in ('DELIVERED', 'RETURN_REQUESTED', 'RETURNED'), 'timestamp': order.delivered_at.strftime('%Y-%m-%d %H:%M') if order.delivered_at else None},
    ]
    if order.order_status == 'CANCELLED':
        timeline.append({'step': 'Cancelled', 'status': 'CANCELLED', 'done': True, 'timestamp': order.updated_at.strftime('%Y-%m-%d %H:%M')})
    elif order.order_status in ('RETURN_REQUESTED', 'RETURNED'):
        ret = order.return_requests.order_by('-created_at').first()
        timeline.append({
            'step': 'Return Requested',
            'status': 'RETURN_REQUESTED',
            'done': True,
            'timestamp': ret.created_at.strftime('%Y-%m-%d %H:%M') if ret else None,
        })
        if order.order_status == 'RETURNED':
            timeline.append({
                'step': 'Returned & Refunded',
                'status': 'RETURNED',
                'done': True,
                'timestamp': ret.updated_at.strftime('%Y-%m-%d %H:%M') if ret else None,
            })
    return timeline


def _serialize_order_detail(order, request=None):
    items = _serialize_order_items(order, request=request)
    partner_info = None
    if order.delivery_partner:
        dp = getattr(order.delivery_partner, 'delivery_profile', None)
        partner_info = {
            'id': order.delivery_partner_id,
            'name': order.delivery_partner.get_full_name() or order.delivery_partner.username,
            'phone': dp.phone_number if dp else '',
            'vehicle': f"{dp.vehicle_type} ({dp.vehicle_number})" if dp and dp.vehicle_number else 'Delivery Executive',
            'rating': float(dp.rating) if dp else 5.0,
        }

    ret = order.return_requests.order_by('-created_at').first()
    return_summary = None
    if ret:
        return_summary = {
            'return_id': ret.id,
            'status': ret.status,
            'status_display': ret.get_status_display(),
            'reason': ret.reason,
            'refund_amount': float(ret.refund_amount),
            'admin_notes': ret.admin_notes or '',
            'created_at': ret.created_at.strftime('%Y-%m-%d %H:%M'),
            'updated_at': ret.updated_at.strftime('%Y-%m-%d %H:%M'),
        }

    order_invoice = build_order_gst_invoice(order)
    return {
        'order_id': order.id,
        'order_number': order.order_number,
        'order_status': order.order_status,
        'status_display': order.get_order_status_display(),
        'delivery_otp': order.delivery_otp,
        'customer_name': order.customer_name,
        'customer_phone': order.customer_phone,
        'delivery_address': f"{order.delivery_address_text}, {order.delivery_city}, {order.delivery_state} - {order.delivery_pincode}",
        'items_subtotal': float(order.items_subtotal),
        'coupon_code': order.coupon.code if order.coupon else None,
        'coupon_discount': float(order.coupon_discount),
        'delivery_fee': float(order.delivery_fee),
        'total_amount': float(order.total_amount),
        'payment_method': order.payment_method,
        'payment_status': order.payment_status,
        'transaction_id': order.transaction_id or '',
        'items': items,
        'sub_orders': _serialize_sub_orders(order, items),
        'delivery_partner': partner_info,
        'delivery_assignment_status': order.delivery_assignment_status,
        'timeline': _order_timeline(order),
        'return_request': return_summary,
        'gst_summary': compact_gst_summary(order_invoice),
        'invoice_available': True,
        'can_cancel': (
            order.order_status in ('PENDING', 'CONFIRMED')
            and not order.sub_orders.filter(status__in=('PACKED', 'SHIPPED', 'OUT_FOR_DELIVERY', 'DELIVERED')).exists()
        ),
        'can_return': order.order_status == 'DELIVERED',
        'can_confirm_payment': order.payment_method == 'ONLINE' and order.payment_status == 'PENDING' and order.order_status != 'CANCELLED',
        'created_at': order.created_at.strftime('%Y-%m-%d %H:%M'),
    }


# PRODUCT CATALOG APIS

def categories_list_api(request):
    """List all active product categories and subcategories with product counts."""
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required'}, status=405)

    categories = ProductCategory.objects.filter(status='active').order_by('order', 'name')
    result = []
    for cat in categories:
        subs = cat.subcategories.filter(status='active').order_by('order', 'name')
        sub_list = []
        for s in subs:
            p_count = Product.objects.filter(subcategory=s, status__in=['active', 'out_of_stock']).count()
            sub_list.append({
                'id': s.id,
                'name': s.name,
                'slug': s.slug,
                'image': abs_media_url(request, s.image) or None,
                'products_count': p_count,
            })
        cat_p_count = Product.objects.filter(category=cat, status__in=['active', 'out_of_stock']).count()
        result.append({
            'id': cat.id,
            'name': cat.name,
            'slug': cat.slug,
            'description': cat.description or '',
            'icon_class': cat.icon_class,
            'image': abs_media_url(request, cat.image) or None,
            'products_count': cat_p_count,
            'subcategories': sub_list,
        })
    return JsonResponse({'status': 'success', 'categories': result})


def products_list_api(request):
    """
    Filterable, searchable, paginated products list.
    Query params:
    - category_id, subcategory_id, search/q, brand
    - min_price, max_price, min_rating
    - in_stock ('true'/'false'), featured ('true')
    - sort: 'price_low_high', 'price_high_low', 'rating', 'discount', 'newest'
    - page, page_size
    """
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required'}, status=405)

    qs = Product.objects.filter(
        status__in=['active', 'out_of_stock']
    ).filter(approved_catalog_q()).select_related('category', 'subcategory', 'seller', 'seller__seller_profile')

    cat_id = request.GET.get('category_id')
    if cat_id:
        qs = qs.filter(category_id=cat_id)

    sub_id = request.GET.get('subcategory_id')
    if sub_id:
        qs = qs.filter(subcategory_id=sub_id)

    search = (request.GET.get('search') or request.GET.get('q') or '').strip()
    if search:
        qs = qs.filter(
            Q(title__icontains=search)
            | Q(brand__icontains=search)
            | Q(description__icontains=search)
            | Q(sku__icontains=search)
        )

    brand = (request.GET.get('brand') or '').strip()
    if brand:
        qs = qs.filter(brand__iexact=brand)

    min_p = request.GET.get('min_price')
    if min_p:
        try:
            qs = qs.filter(sale_price__gte=Decimal(min_p))
        except Exception:
            pass

    max_p = request.GET.get('max_price')
    if max_p:
        try:
            qs = qs.filter(sale_price__lte=Decimal(max_p))
        except Exception:
            pass

    min_rating = request.GET.get('min_rating')
    if min_rating:
        try:
            qs = qs.filter(rating__gte=Decimal(min_rating))
        except Exception:
            pass

    if str(request.GET.get('in_stock', '')).lower() == 'true':
        qs = qs.filter(status='active', stock_quantity__gt=0)

    if str(request.GET.get('featured') or request.GET.get('is_featured') or '').lower() == 'true':
        qs = qs.filter(is_featured=True)

    sort = (request.GET.get('sort') or 'newest').strip()
    if sort in ('price_low_high', 'price_asc'):
        qs = qs.order_by('sale_price', '-id')
    elif sort in ('price_high_low', 'price_desc'):
        qs = qs.order_by('-sale_price', '-id')
    elif sort == 'rating':
        qs = qs.order_by('-rating', '-reviews_count', '-id')
    else:
        qs = qs.order_by('-created_at', '-id')

    brands = sorted(
        {b for b in Product.objects.filter(status__in=['active', 'out_of_stock']).filter(approved_catalog_q()).exclude(brand__isnull=True).exclude(brand='').values_list('brand', flat=True)}
    )
    price_agg = Product.objects.filter(status__in=['active', 'out_of_stock']).filter(approved_catalog_q()).aggregate(
        min_price=Min('sale_price'),
        max_price=Max('sale_price'),
    )

    page_qs, page_meta = paginate_items(qs, request, default_page_size=20, max_page_size=50)

    products = []
    for p in page_qs:
        img_url = abs_media_url(request, p.image, p.image_url)
        products.append({
            'id': p.id,
            'title': p.title,
            'brand': p.brand or '',
            'seller_id': p.seller_id,
            'seller_name': seller_display_name(p.seller),
            'category_id': p.category_id,
            'category_name': p.category.name if p.category else '',
            'subcategory_id': p.subcategory_id,
            'subcategory_name': p.subcategory.name if p.subcategory else '',
            'mrp_price': float(p.mrp_price),
            'sale_price': float(p.sale_price),
            'discount_percent': p.discount_percent,
            'unit': p.unit,
            'stock_quantity': p.stock_quantity,
            'in_stock': p.in_stock,
            'rating': float(p.rating),
            'reviews_count': p.reviews_count,
            'image': img_url,
            'sku': p.sku or '',
            'is_featured': p.is_featured,
        })

    return JsonResponse({
        'status': 'success',
        'count': len(products),
        'pagination': page_meta,
        'filters': {
            'brands': brands,
            'min_price': float(price_agg['min_price'] or 0),
            'max_price': float(price_agg['max_price'] or 0),
        },
        'products': products,
    })


def product_detail_api(request, product_id):
    """Detailed view for a single product including specifications, gallery, wishlist state, and reviews."""
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required'}, status=405)

    p = (
        Product.objects.filter(id=product_id, status__in=['active', 'out_of_stock'])
        .filter(approved_catalog_q())
        .select_related('category', 'subcategory', 'seller', 'seller__seller_profile')
        .first()
    )
    if not p:
        return JsonResponse({'status': 'error', 'message': 'Product not found'}, status=404)

    primary_img = abs_media_url(request, p.image, p.image_url)
    gallery = [abs_media_url(request, img.image) for img in p.gallery_images.all() if img.image]
    if primary_img and primary_img not in gallery:
        gallery.insert(0, primary_img)

    reviews = []
    for r in p.reviews.select_related('customer').all()[:10]:
        reviews.append({
            'id': r.id,
            'customer_name': r.customer.get_full_name() or r.customer.username,
            'rating': r.rating,
            'review_text': r.review_text or '',
            'created_at': r.created_at.strftime('%Y-%m-%d'),
        })

    breakdown = {str(star): 0 for star in range(1, 6)}
    for row in p.reviews.values('rating').annotate(c=Count('id')):
        key = str(row['rating'])
        if key in breakdown:
            breakdown[key] = row['c']

    user = _auth_user(request)
    in_wishlist = Wishlist.objects.filter(user=user, product=p).exists() if user else False
    can_review = (
        OrderItem.objects.filter(order__customer=user, product=p, order__order_status='DELIVERED').exists()
        if user
        else False
    )

    related_qs = Product.objects.filter(subcategory=p.subcategory, status='active').filter(approved_catalog_q()).exclude(id=p.id)[:4]
    related = []
    for rel in related_qs:
        related.append({
            'id': rel.id,
            'title': rel.title,
            'sale_price': float(rel.sale_price),
            'mrp_price': float(rel.mrp_price),
            'discount_percent': rel.discount_percent,
            'image': abs_media_url(request, rel.image, rel.image_url),
            'rating': float(rel.rating),
        })

    return JsonResponse({
        'status': 'success',
        'product': {
            'id': p.id,
            'title': p.title,
            'brand': p.brand or '',
            'seller_id': p.seller_id,
            'seller_name': seller_display_name(p.seller),
            'category_id': p.category_id,
            'category_name': p.category.name if p.category else '',
            'subcategory_id': p.subcategory_id,
            'subcategory_name': p.subcategory.name if p.subcategory else '',
            'mrp_price': float(p.mrp_price),
            'sale_price': float(p.sale_price),
            'discount_percent': p.discount_percent,
            'unit': p.unit,
            'stock_quantity': p.stock_quantity,
            'in_stock': p.in_stock,
            'rating': float(p.rating),
            'reviews_count': p.reviews_count,
            'rating_breakdown': breakdown,
            'description': p.description or '',
            'specifications': p.specifications or {},
            'sku': p.sku or '',
            'image': primary_img,
            'gallery': gallery,
            'in_wishlist': in_wishlist,
            'can_review': can_review,
            'reviews': reviews,
            'related_products': related,
        },
    })


# CART & WISHLIST APIS

@csrf_exempt
def cart_get_api(request):
    """View customer's cart with subtotal and delivery fee calculation."""
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    items = Cart.objects.filter(user=user).select_related('product')
    item_list = []
    subtotal = Decimal('0.00')

    for item in items:
        p = item.product
        item_total = p.sale_price * item.quantity
        subtotal += item_total
        item_list.append({
            'cart_item_id': item.id,
            'product_id': p.id,
            'title': p.title,
            'brand': p.brand or '',
            'unit': p.unit,
            'unit_price': float(p.sale_price),
            'mrp_price': float(p.mrp_price),
            'quantity': item.quantity,
            'stock_quantity': p.stock_quantity,
            'in_stock': p.in_stock,
            'total_price': float(item_total),
            'image': abs_media_url(request, p.image, p.image_url),
        })

    delivery_fee = Decimal('0.00') if subtotal >= Decimal('499.00') or subtotal == 0 else Decimal('40.00')
    grand_total = subtotal + delivery_fee

    return JsonResponse({
        'status': 'success',
        'items': item_list,
        'item_count': sum(i['quantity'] for i in item_list),
        'subtotal': float(subtotal),
        'delivery_fee': float(delivery_fee),
        'free_delivery_threshold': 499.00,
        'grand_total': float(grand_total),
    })


@csrf_exempt
def cart_add_api(request):
    """Add a product to cart or increment quantity."""
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'POST method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    data = _get_payload(request)
    product_id = data.get('product_id')
    quantity = _parse_positive_int(data.get('quantity', 1))

    if not product_id or quantity is None or quantity <= 0:
        return JsonResponse({'status': 'error', 'message': 'Valid product_id and positive integer quantity required'}, status=400)

    product = Product.objects.filter(id=product_id, status='active').filter(approved_catalog_q()).first()
    if not product:
        return JsonResponse({'status': 'error', 'message': 'Product not found or unavailable'}, status=404)

    if product.stock_quantity < quantity:
        return JsonResponse({'status': 'error', 'message': f'Only {product.stock_quantity} units available in stock'}, status=400)

    cart_item, created = Cart.objects.get_or_create(user=user, product=product, defaults={'quantity': quantity})
    if not created:
        new_qty = cart_item.quantity + quantity
        if new_qty > product.stock_quantity:
            return JsonResponse({'status': 'error', 'message': f'Cannot add more. Stock limit: {product.stock_quantity}'}, status=400)
        cart_item.quantity = new_qty
        cart_item.save()

    return JsonResponse({
        'status': 'success',
        'message': f'Added {product.title} to cart',
        'cart_item_id': cart_item.id,
        'current_quantity': cart_item.quantity,
    })


@csrf_exempt
def cart_update_api(request):
    """Update quantity of a specific cart item."""
    if request.method not in ['POST', 'PUT', 'PATCH']:
        return JsonResponse({'status': 'error', 'message': 'POST/PUT method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    data = _get_payload(request)
    product_id = data.get('product_id')
    cart_item_id = data.get('cart_item_id')
    quantity = _parse_positive_int(data.get('quantity'))
    if quantity is None:
        return JsonResponse({'status': 'error', 'message': 'Valid integer quantity is required'}, status=400)

    item = None
    if cart_item_id:
        item = Cart.objects.filter(id=cart_item_id, user=user).first()
    elif product_id:
        item = Cart.objects.filter(product_id=product_id, user=user).first()

    if not item:
        return JsonResponse({'status': 'error', 'message': 'Cart item not found'}, status=404)

    if quantity <= 0:
        item.delete()
        return JsonResponse({'status': 'success', 'message': 'Item removed from cart', 'removed': True})

    if quantity > item.product.stock_quantity:
        return JsonResponse({'status': 'error', 'message': f'Only {item.product.stock_quantity} units available'}, status=400)

    item.quantity = quantity
    item.save()
    return JsonResponse({
        'status': 'success',
        'message': 'Quantity updated',
        'cart_item_id': item.id,
        'quantity': item.quantity,
        'total_price': float(item.total_price),
    })


@csrf_exempt
def cart_remove_api(request):
    """Remove a product from cart."""
    if request.method not in ['POST', 'DELETE']:
        return JsonResponse({'status': 'error', 'message': 'POST/DELETE method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    data = _get_payload(request)
    product_id = data.get('product_id') or request.GET.get('product_id')
    cart_item_id = data.get('cart_item_id') or request.GET.get('cart_item_id')

    if cart_item_id:
        Cart.objects.filter(id=cart_item_id, user=user).delete()
    elif product_id:
        Cart.objects.filter(product_id=product_id, user=user).delete()
    else:
        return JsonResponse({'status': 'error', 'message': 'cart_item_id or product_id required'}, status=400)

    return JsonResponse({'status': 'success', 'message': 'Item removed from cart'})


@csrf_exempt
def cart_clear_api(request):
    """Clear all items from customer's cart."""
    if request.method not in ['POST', 'DELETE']:
        return JsonResponse({'status': 'error', 'message': 'POST method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    Cart.objects.filter(user=user).delete()
    return JsonResponse({'status': 'success', 'message': 'Cart emptied successfully'})


@csrf_exempt
def wishlist_toggle_api(request):
    """Toggle a product in customer's wishlist."""
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'POST method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    data = _get_payload(request)
    product_id = data.get('product_id')
    if not product_id:
        return JsonResponse({'status': 'error', 'message': 'product_id required'}, status=400)

    product = Product.objects.filter(id=product_id).exclude(status='draft').first()
    if not product:
        return JsonResponse({'status': 'error', 'message': 'Product not found'}, status=404)

    item = Wishlist.objects.filter(user=user, product=product).first()
    if item:
        item.delete()
        return JsonResponse({'status': 'success', 'is_in_wishlist': False, 'message': 'Removed from wishlist'})
    Wishlist.objects.create(user=user, product=product)
    return JsonResponse({'status': 'success', 'is_in_wishlist': True, 'message': 'Added to wishlist'})


def wishlist_list_api(request):
    """View customer's wishlist items."""
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    items = Wishlist.objects.filter(user=user).select_related('product')
    results = []
    for item in items:
        p = item.product
        results.append({
            'wishlist_id': item.id,
            'product_id': p.id,
            'title': p.title,
            'brand': p.brand or '',
            'sale_price': float(p.sale_price),
            'mrp_price': float(p.mrp_price),
            'discount_percent': p.discount_percent,
            'in_stock': p.in_stock,
            'image': abs_media_url(request, p.image, p.image_url),
        })
    return JsonResponse({'status': 'success', 'wishlist': results})


@csrf_exempt
@transaction.atomic
def wishlist_move_to_cart_api(request):
    """Move an active, in-stock product from customer wishlist to cart."""
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'POST method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    data = _get_payload(request)
    product_id = data.get('product_id')
    if not product_id:
        return JsonResponse({'status': 'error', 'message': 'product_id required'}, status=400)

    wish_item = Wishlist.objects.filter(user=user, product_id=product_id).select_related('product').first()
    if not wish_item:
        return JsonResponse({'status': 'error', 'message': 'Wishlist item not found'}, status=404)

    product = wish_item.product
    if product.status != 'active' or product.stock_quantity < 1:
        return JsonResponse({'status': 'error', 'message': 'Product is currently out of stock'}, status=400)

    cart_item, created = Cart.objects.get_or_create(user=user, product=product, defaults={'quantity': 1})
    if not created:
        if cart_item.quantity + 1 > product.stock_quantity:
            return JsonResponse({'status': 'error', 'message': f'Only {product.stock_quantity} units available'}, status=400)
        cart_item.quantity += 1
        cart_item.save()

    wish_item.delete()
    return JsonResponse({
        'status': 'success',
        'message': f'Moved {product.title} to cart',
        'cart_item_id': cart_item.id,
        'quantity': cart_item.quantity,
    })


# COUPONS & OFFERS

def coupons_list_api(request):
    """List all available active promotional coupons."""
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required'}, status=405)

    now = timezone.now()
    coupons = Coupon.objects.filter(
        is_active=True
    ).filter(
        Q(valid_from__isnull=True) | Q(valid_from__lte=now)
    ).filter(
        Q(valid_until__isnull=True) | Q(valid_until__gte=now)
    )
    result = []
    for c in coupons:
        if c.usage_count >= c.usage_limit:
            continue
        result.append({
            'code': c.code,
            'description': c.description or '',
            'discount_type': c.discount_type,
            'discount_value': float(c.discount_value),
            'min_order_amount': float(c.min_order_amount),
            'max_discount_amount': float(c.max_discount_amount) if c.max_discount_amount else None,
            'valid_until': c.valid_until.strftime('%Y-%m-%d %H:%M') if c.valid_until else 'No expiry',
        })
    return JsonResponse({'status': 'success', 'coupons': result})


@csrf_exempt
def coupon_apply_api(request):
    """Validate and compute discount for a promo code (falls back to authenticated cart subtotal)."""
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'POST method required'}, status=405)

    data = _get_payload(request)
    code = str(data.get('code', '')).strip().upper()
    if not code:
        return JsonResponse({'status': 'error', 'message': 'Coupon code is required.'}, status=400)

    raw_amount = data.get('order_amount')
    if raw_amount is not None and str(raw_amount).strip() != '':
        try:
            amount = Decimal(str(raw_amount))
        except Exception:
            return JsonResponse({'status': 'error', 'message': 'Invalid order_amount.'}, status=400)
    else:
        user = _auth_user(request)
        if user:
            amount = sum(
                (it.product.sale_price * it.quantity for it in Cart.objects.filter(user=user).select_related('product')),
                Decimal('0.00'),
            )
        else:
            amount = Decimal('0.00')

    coupon = Coupon.objects.filter(code__iexact=code).first()
    if not coupon:
        return JsonResponse({'status': 'error', 'message': 'Invalid coupon code.'}, status=400)

    valid, reason = coupon.is_valid_for_amount(amount)
    if not valid:
        return JsonResponse({'status': 'error', 'message': reason}, status=400)

    discount = coupon.calculate_discount(amount)
    final_amount = max(Decimal('0.00'), amount - Decimal(str(discount)))

    return JsonResponse({
        'status': 'success',
        'code': coupon.code,
        'discount_type': coupon.discount_type,
        'discount_amount': float(discount),
        'original_amount': float(amount),
        'final_amount': float(final_amount),
        'message': f"Coupon '{coupon.code}' applied successfully!",
    })


# CHECKOUT, PAYMENT & ORDER MANAGEMENT APIS

@csrf_exempt
@transaction.atomic
def checkout_order_api(request):
    """
    Places an e-commerce order from items in customer's cart.
    Supports COD, ONLINE (with transaction_id or follow-up payment confirm), and WALLET.
    """
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'POST method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    cart_items = list(Cart.objects.filter(user=user).select_related('product'))
    if not cart_items:
        return JsonResponse({'status': 'error', 'message': 'Your cart is empty.'}, status=400)

    data = _get_payload(request)
    address_id = data.get('address_id')
    address_obj = None

    if address_id:
        address_obj = CustomerAddress.objects.filter(id=address_id, user=user).first()
        if not address_obj:
            return JsonResponse({'status': 'error', 'message': 'Selected shipping address not found.'}, status=404)
    else:
        address_obj = CustomerAddress.objects.filter(user=user, is_default=True).first() or CustomerAddress.objects.filter(user=user).first()

    customer_name = str(data.get('customer_name') or user.get_full_name() or user.username).strip()
    customer_phone = str(data.get('customer_phone') or get_customer_phone(user) or '').strip()

    if address_obj:
        addr_text = f"{address_obj.address_line_1}, {address_obj.address_line_2 or ''}".strip(', ')
        city = address_obj.city
        state = address_obj.state
        pincode = address_obj.pincode
    else:
        addr_text = str(data.get('address_text', '')).strip()
        if not addr_text:
            return JsonResponse({'status': 'error', 'message': 'Please add or select a delivery address before checkout.'}, status=400)
        city = str(data.get('city', 'Ranchi')).strip() or 'Ranchi'
        state = str(data.get('state', 'Jharkhand')).strip() or 'Jharkhand'
        pincode = str(data.get('pincode', '834001')).strip() or '834001'

    payment_method = str(data.get('payment_method', 'COD')).strip().upper()
    if payment_method not in ('COD', 'ONLINE', 'WALLET'):
        return JsonResponse({'status': 'error', 'message': "payment_method must be 'COD', 'ONLINE', or 'WALLET'."}, status=400)

    # Lock inventory rows to avoid overselling under concurrent requests
    locked_products = {
        p.id: p
        for p in Product.objects.select_for_update().filter(id__in=[item.product_id for item in cart_items])
    }

    subtotal = Decimal('0.00')
    for item in cart_items:
        p = locked_products.get(item.product_id)
        if not p or p.status != 'active' or p.approval_status != 'approved' or (p.seller_id and not p.seller.is_active):
            return JsonResponse({'status': 'error', 'message': f"Product '{item.product.title}' is unavailable."}, status=400)
        if item.quantity > p.stock_quantity:
            return JsonResponse({
                'status': 'error',
                'message': f"Insufficient stock for '{p.title}'. Only {p.stock_quantity} left.",
            }, status=400)
        subtotal += p.sale_price * item.quantity

    coupon_code = str(data.get('coupon_code', '')).strip().upper()
    coupon_obj = None
    coupon_discount = Decimal('0.00')
    if coupon_code:
        coupon = Coupon.objects.select_for_update().filter(code__iexact=coupon_code).first()
        if not coupon:
            return JsonResponse({'status': 'error', 'message': 'Invalid coupon code.'}, status=400)
        valid, reason = coupon.is_valid_for_amount(subtotal)
        if not valid:
            return JsonResponse({'status': 'error', 'message': reason}, status=400)
        coupon_obj = coupon
        coupon_discount = Decimal(str(coupon.calculate_discount(subtotal)))
        coupon.usage_count += 1
        coupon.save(update_fields=['usage_count'])

    delivery_fee = Decimal('0.00') if subtotal >= Decimal('499.00') else Decimal('40.00')
    total_amount = max(Decimal('0.00'), subtotal - coupon_discount + delivery_fee)

    transaction_id = str(data.get('transaction_id') or '').strip()
    is_paid_online = payment_method == 'ONLINE' and (
        bool(transaction_id) or str(data.get('payment_verified', '')).lower() == 'true'
    )
    is_zero_total = total_amount == Decimal('0.00')
    payment_status = 'PAID' if (is_paid_online or is_zero_total) else 'PENDING'

    order = ProductOrder.objects.create(
        customer=user,
        shipping_address=address_obj,
        customer_name=customer_name,
        customer_phone=customer_phone or '9876543210',
        delivery_address_text=addr_text,
        delivery_city=city,
        delivery_state=state,
        delivery_pincode=pincode,
        items_subtotal=subtotal,
        coupon=coupon_obj,
        coupon_discount=coupon_discount,
        delivery_fee=delivery_fee,
        total_amount=total_amount,
        payment_method=payment_method,
        payment_status=payment_status,
        transaction_id=transaction_id or None,
        order_status='CONFIRMED' if (is_paid_online or is_zero_total) else 'PENDING',
        confirmed_at=timezone.now() if (is_paid_online or is_zero_total) else None,
        delivery_notes=str(data.get('delivery_notes', '')).strip(),
    )

    if payment_method == 'WALLET':
        if total_amount > Decimal('0.00'):
            ok, res = debit_customer_wallet(
                user=user,
                amount=total_amount,
                source='order_payment',
                reference_id=order.order_number,
                order=order,
                description=f"Payment for order {order.order_number}",
                notify=False,
            )
            if not ok:
                transaction.set_rollback(True)
                return JsonResponse({'status': 'error', 'message': res}, status=400)
            order.transaction_id = f"WALLET-{res.id}"
        else:
            order.transaction_id = 'WALLET-FREE'
        order.payment_status = 'PAID'
        order.order_status = 'CONFIRMED'
        order.confirmed_at = timezone.now()
        order.save(update_fields=['payment_status', 'transaction_id', 'order_status', 'confirmed_at'])

    item_product_pairs = []
    for item in cart_items:
        p = locked_products[item.product_id]
        img = abs_media_url(request, p.image, p.image_url)
        oi = OrderItem.objects.create(
            order=order,
            seller=p.seller,
            product=p,
            product_title=p.title,
            product_image=img,
            unit_price=p.sale_price,
            quantity=item.quantity,
            total_price=p.sale_price * item.quantity,
        )
        item_product_pairs.append((oi, p))
        p.stock_quantity -= item.quantity
        if p.stock_quantity <= 0:
            p.status = 'out_of_stock'
        p.save(update_fields=['stock_quantity', 'status'])

    split_order_into_seller_orders(order, item_product_pairs, coupon_discount=coupon_discount)

    Cart.objects.filter(user=user).delete()

    notify_customer(
        user=user,
        title=f"Order Placed: {order.order_number}",
        message=f"Your order of ₹{order.total_amount:.2f} ({order.payment_method}) has been received.",
        notification_type='order',
        reference_id=order.order_number,
        data={'order_id': order.id, 'order_number': order.order_number, 'order_status': order.order_status},
    )

    confirmation = _serialize_order_detail(order, request=request)
    return JsonResponse({
        'status': 'success',
        'message': 'Order placed successfully!',
        'order_id': order.id,
        'order_number': order.order_number,
        'delivery_otp': order.delivery_otp,
        'total_amount': float(order.total_amount),
        'payment_method': order.payment_method,
        'payment_status': order.payment_status,
        'order_status': order.order_status,
        'created_at': order.created_at.strftime('%Y-%m-%d %H:%M'),
        'order': confirmation,
    }, status=201)


@csrf_exempt
@transaction.atomic
def order_payment_confirm_api(request, order_id):
    """Confirm ONLINE or WALLET payment for an existing pending-payment order."""
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'POST method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    order = _get_customer_order(order_id, user)
    if not order:
        return JsonResponse({'status': 'error', 'message': 'Order not found'}, status=404)
    order = ProductOrder.objects.select_for_update().get(id=order.id)

    if order.order_status == 'CANCELLED':
        return JsonResponse({'status': 'error', 'message': 'Cannot pay for a cancelled order.'}, status=400)
    if order.payment_status == 'PAID':
        return JsonResponse({
            'status': 'success',
            'message': 'Order payment is already completed.',
            'payment_status': order.payment_status,
            'transaction_id': order.transaction_id or '',
        })

    data = _get_payload(request)
    method = str(data.get('payment_method') or order.payment_method or 'ONLINE').strip().upper()
    if method == 'WALLET':
        if order.total_amount > Decimal('0.00'):
            ok, res = debit_customer_wallet(
                user=user,
                amount=order.total_amount,
                source='order_payment',
                reference_id=order.order_number,
                order=order,
                description=f"Wallet payment for order {order.order_number}",
            )
            if not ok:
                return JsonResponse({'status': 'error', 'message': res}, status=400)
            order.transaction_id = f"WALLET-{res.id}"
        else:
            order.transaction_id = 'WALLET-FREE'
        order.payment_method = 'WALLET'
    else:
        txn_id = str(data.get('transaction_id') or '').strip()
        if not txn_id:
            return JsonResponse({'status': 'error', 'message': 'transaction_id is required to confirm online payment.'}, status=400)
        order.payment_method = 'ONLINE'
        order.transaction_id = txn_id

    order.payment_status = 'PAID'
    if order.order_status == 'PENDING':
        order.order_status = 'CONFIRMED'
        order.confirmed_at = timezone.now()
    order.save(update_fields=['payment_method', 'payment_status', 'transaction_id', 'order_status', 'confirmed_at'])
    order.sub_orders.filter(status='PENDING').update(status='CONFIRMED')

    notify_customer(
        user=user,
        title=f"Payment Confirmed: {order.order_number}",
        message=f"Payment of ₹{order.total_amount:.2f} received via {order.payment_method}.",
        notification_type='order',
        reference_id=order.order_number,
        data={'order_id': order.id, 'payment_status': 'PAID'},
    )

    return JsonResponse({
        'status': 'success',
        'message': 'Order payment confirmed successfully.',
        'order': _serialize_order_detail(order, request=request),
    })


def orders_list_api(request):
    """List customer orders with status filter and pagination."""
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    qs = ProductOrder.objects.filter(customer=user).prefetch_related('items')
    status_filter = request.GET.get('status')
    if status_filter:
        qs = qs.filter(order_status__iexact=status_filter)

    page_qs, page_meta = paginate_items(qs, request, default_page_size=20)
    orders = []
    for o in page_qs:
        items_all = list(o.items.all())
        first_item = items_all[0] if items_all else None
        orders.append({
            'order_id': o.id,
            'order_number': o.order_number,
            'order_status': o.order_status,
            'status_display': o.get_order_status_display(),
            'total_amount': float(o.total_amount),
            'item_count': len(items_all),
            'first_item_title': first_item.product_title if first_item else '',
            'first_item_image': first_item.product_image if first_item else '',
            'payment_method': o.payment_method,
            'payment_status': o.payment_status,
            'delivery_otp': o.delivery_otp,
            'can_cancel': o.order_status in ('PENDING', 'CONFIRMED'),
            'can_return': o.order_status == 'DELIVERED',
            'created_at': o.created_at.strftime('%Y-%m-%d %H:%M'),
        })
    return JsonResponse({'status': 'success', 'pagination': page_meta, 'orders': orders})


def order_detail_api(request, order_id):
    """Comprehensive details for a single order, multi-image items, tracking timeline, and delivery partner."""
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    order = _get_customer_order(order_id, user)
    if not order:
        return JsonResponse({'status': 'error', 'message': 'Order not found'}, status=404)

    return JsonResponse({'status': 'success', 'order': _serialize_order_detail(order, request=request)})


def order_invoice_api(request, order_id):
    """Return customer GST tax invoice JSON (or printable HTML via ?format=html) for an order."""
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    order = _get_customer_order(order_id, user)
    if not order:
        return JsonResponse({'status': 'error', 'message': 'Order not found'}, status=404)

    invoice = build_order_gst_invoice(order)
    if (request.GET.get('format') or '').strip().lower() == 'html':
        return HttpResponse(render_gst_invoice_html(invoice), content_type='text/html; charset=utf-8')
    return JsonResponse({'status': 'success', 'invoice': invoice})


def order_track_api(request, order_id):
    """Dedicated live order tracking endpoint returning stage timeline and rider info."""
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    order = _get_customer_order(order_id, user)
    if not order:
        return JsonResponse({'status': 'error', 'message': 'Order not found'}, status=404)

    detail = _serialize_order_detail(order, request=request)
    return JsonResponse({
        'status': 'success',
        'tracking': {
            'order_id': detail['order_id'],
            'order_number': detail['order_number'],
            'order_status': detail['order_status'],
            'status_display': detail['status_display'],
            'delivery_otp': detail['delivery_otp'],
            'delivery_partner': detail['delivery_partner'],
            'delivery_assignment_status': detail['delivery_assignment_status'],
            'timeline': detail['timeline'],
            'return_request': detail['return_request'],
        },
    })


@csrf_exempt
@transaction.atomic
def order_cancel_api(request, order_id):
    """Customer cancels order if PENDING or CONFIRMED, restoring stock and refunding paid orders to wallet."""
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'POST method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    order = _get_customer_order(order_id, user)
    if not order:
        return JsonResponse({'status': 'error', 'message': 'Order not found'}, status=404)
    order = ProductOrder.objects.select_for_update().get(id=order.id)

    if order.order_status not in ['PENDING', 'CONFIRMED'] or order.sub_orders.filter(status__in=('PACKED', 'SHIPPED', 'OUT_FOR_DELIVERY', 'DELIVERED')).exists():
        return JsonResponse({'status': 'error', 'message': f'Cannot cancel order in {order.order_status} stage.'}, status=400)

    data = _get_payload(request)
    order.order_status = 'CANCELLED'
    order.cancellation_reason = str(data.get('reason', 'Cancelled by customer')).strip() or 'Cancelled by customer'
    update_fields = ['order_status', 'cancellation_reason']

    refunded = False
    if order.payment_status == 'PAID' and order.total_amount > 0:
        credit_customer_wallet(
            user=user,
            amount=order.total_amount,
            source='order_refund',
            reference_id=order.order_number,
            order=order,
            description=f"Refund for cancelled order {order.order_number}",
            txn_type='refund',
            notify=False,
        )
        order.payment_status = 'REFUNDED'
        update_fields.append('payment_status')
        refunded = True

    order.save(update_fields=update_fields)
    order.sub_orders.exclude(status='CANCELLED').update(status='CANCELLED', cancelled_at=timezone.now())

    # Restore inventory stock atomically
    order_items = list(order.items.all())
    locked_products = {
        p.id: p
        for p in Product.objects.select_for_update().filter(id__in=[it.product_id for it in order_items if it.product_id])
    }
    for it in order_items:
        p = locked_products.get(it.product_id)
        if p:
            p.stock_quantity += it.quantity
            if p.status == 'out_of_stock' and p.stock_quantity > 0:
                p.status = 'active'
            p.save(update_fields=['stock_quantity', 'status'])

    notify_customer(
        user=user,
        title=f"Order Cancelled: {order.order_number}",
        message=(
            f"Order {order.order_number} cancelled and ₹{order.total_amount:.2f} refunded to your wallet."
            if refunded
            else f"Order {order.order_number} has been cancelled."
        ),
        notification_type='order',
        reference_id=order.order_number,
        data={'order_id': order.id, 'refunded': refunded},
    )

    return JsonResponse({
        'status': 'success',
        'message': 'Order cancelled successfully and stock restored.' + (' Amount refunded to wallet.' if refunded else ''),
        'refunded_to_wallet': refunded,
        'payment_status': order.payment_status,
    })


@csrf_exempt
@transaction.atomic
def order_return_api(request, order_id):
    """Customer requests return/refund for a DELIVERED order."""
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'POST method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    order = _get_customer_order(order_id, user)
    if not order:
        return JsonResponse({'status': 'error', 'message': 'Order not found'}, status=404)
    order = ProductOrder.objects.select_for_update().get(id=order.id)

    if ReturnRequest.objects.filter(order=order, customer=user).exclude(status='REJECTED').exists():
        return JsonResponse({'status': 'error', 'message': 'A return request already exists for this order.'}, status=409)

    if order.order_status != 'DELIVERED':
        return JsonResponse({'status': 'error', 'message': 'Return requests can only be made for delivered orders.'}, status=400)

    data = _get_payload(request)
    reason = str(data.get('reason', '')).strip()
    if not reason:
        return JsonResponse({'status': 'error', 'message': 'Please provide a reason for return.'}, status=400)

    ret = ReturnRequest.objects.create(
        order=order,
        customer=user,
        reason=reason,
        refund_amount=order.total_amount,
        status='REQUESTED',
    )
    order.order_status = 'RETURN_REQUESTED'
    order.save(update_fields=['order_status'])

    notify_customer(
        user=user,
        title=f"Return Requested: {order.order_number}",
        message="Your return request has been submitted and is under review.",
        notification_type='order',
        reference_id=order.order_number,
        data={'order_id': order.id, 'return_id': ret.id},
    )

    return JsonResponse({
        'status': 'success',
        'message': 'Return request submitted successfully. Our team will review and schedule pickup.',
        'return_id': ret.id,
        'return_status': ret.status,
    }, status=201)


def customer_returns_list_api(request):
    """List customer return & refund requests with item images."""
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    qs = ReturnRequest.objects.filter(customer=user).select_related('order').order_by('-created_at')
    page_qs, page_meta = paginate_items(qs, request, default_page_size=20)
    returns = []
    for ret in page_qs:
        returns.append({
            'return_id': ret.id,
            'order_id': ret.order_id,
            'order_number': ret.order.order_number,
            'status': ret.status,
            'status_display': ret.get_status_display(),
            'reason': ret.reason,
            'refund_amount': float(ret.refund_amount),
            'admin_notes': ret.admin_notes or '',
            'items': _serialize_order_items(ret.order, request=request),
            'created_at': ret.created_at.strftime('%Y-%m-%d %H:%M'),
            'updated_at': ret.updated_at.strftime('%Y-%m-%d %H:%M'),
        })
    return JsonResponse({'status': 'success', 'pagination': page_meta, 'returns': returns})


def customer_return_detail_api(request, return_id):
    """Get detail of a single customer return/refund request."""
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    ret = ReturnRequest.objects.filter(id=return_id, customer=user).select_related('order').first()
    if not ret:
        return JsonResponse({'status': 'error', 'message': 'Return request not found'}, status=404)

    return JsonResponse({
        'status': 'success',
        'return_request': {
            'return_id': ret.id,
            'order_id': ret.order_id,
            'order_number': ret.order.order_number,
            'order_status': ret.order.order_status,
            'status': ret.status,
            'status_display': ret.get_status_display(),
            'reason': ret.reason,
            'refund_amount': float(ret.refund_amount),
            'admin_notes': ret.admin_notes or '',
            'items': _serialize_order_items(ret.order, request=request),
            'created_at': ret.created_at.strftime('%Y-%m-%d %H:%M'),
            'updated_at': ret.updated_at.strftime('%Y-%m-%d %H:%M'),
        },
    })


@csrf_exempt
def product_review_add_api(request, product_id):
    """Customer adds or updates a rating and review for a delivered purchased product."""
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'POST method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    try:
        product = Product.objects.get(id=product_id)
    except Product.DoesNotExist:
        return JsonResponse({'status': 'error', 'message': 'Product not found'}, status=404)

    has_delivered = OrderItem.objects.filter(
        order__customer=user,
        product=product,
        order__order_status='DELIVERED',
    ).exists()
    if not has_delivered:
        return JsonResponse({
            'status': 'error',
            'message': 'You can submit a review only after this product has been delivered to you.',
        }, status=403)

    data = _get_payload(request)
    try:
        rating = int(data.get('rating', 5))
    except (ValueError, TypeError):
        return JsonResponse({'status': 'error', 'message': 'Rating must be an integer between 1 and 5.'}, status=400)
    if rating < 1 or rating > 5:
        return JsonResponse({'status': 'error', 'message': 'Rating must be between 1 and 5.'}, status=400)

    review_text = str(data.get('review_text') or data.get('comment') or '').strip()

    review, created = ProductReview.objects.update_or_create(
        product=product,
        customer=user,
        defaults={
            'rating': rating,
            'review_text': review_text,
        },
    )

    agg = product.reviews.aggregate(avg=Avg('rating'), count=Count('id'))
    product.rating = Decimal(str(round(agg['avg'] or 5.0, 1)))
    product.reviews_count = agg['count'] or 1
    product.save(update_fields=['rating', 'reviews_count'])

    return JsonResponse({
        'status': 'success',
        'message': 'Review submitted successfully' if created else 'Review updated successfully',
        'review': {
            'id': review.id,
            'rating': review.rating,
            'review_text': review.review_text or '',
            'created_at': review.created_at.strftime('%Y-%m-%d'),
        },
        'new_rating': float(product.rating),
        'reviews_count': product.reviews_count,
    }, status=201 if created else 200)


def product_reviews_list_api(request, product_id):
    """Paginated product reviews and rating breakdown."""
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required'}, status=405)

    product = Product.objects.filter(id=product_id).exclude(status='draft').first()
    if not product:
        return JsonResponse({'status': 'error', 'message': 'Product not found'}, status=404)

    qs = product.reviews.select_related('customer').order_by('-created_at')
    page_qs, page_meta = paginate_items(qs, request, default_page_size=20)
    reviews = [
        {
            'id': r.id,
            'customer_name': r.customer.get_full_name() or r.customer.username,
            'rating': r.rating,
            'review_text': r.review_text or '',
            'created_at': r.created_at.strftime('%Y-%m-%d'),
        }
        for r in page_qs
    ]
    breakdown = {str(star): 0 for star in range(1, 6)}
    for row in product.reviews.values('rating').annotate(c=Count('id')):
        key = str(row['rating'])
        if key in breakdown:
            breakdown[key] = row['c']

    return JsonResponse({
        'status': 'success',
        'average_rating': float(product.rating),
        'reviews_count': product.reviews_count,
        'breakdown': breakdown,
        'pagination': page_meta,
        'reviews': reviews,
    })


def product_pending_reviews_api(request):
    """Delivered products purchased by the customer that do not yet have a customer review."""
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required'}, status=405)
    user = _auth_user(request)
    if not user:
        return JsonResponse({'status': 'error', 'message': 'Authentication required'}, status=401)

    reviewed_product_ids = set(
        ProductReview.objects.filter(customer=user).values_list('product_id', flat=True)
    )
    items = (
        OrderItem.objects.filter(
            order__customer=user,
            order__order_status='DELIVERED',
            product__isnull=False,
        )
        .exclude(product_id__in=reviewed_product_ids)
        .select_related('order', 'product')
        .order_by('-order__delivered_at', '-id')
    )

    seen = set()
    pending = []
    for it in items:
        if it.product_id in seen:
            continue
        seen.add(it.product_id)
        imgs = get_order_item_images(it, request=request)
        pending.append({
            'product_id': it.product_id,
            'product_title': it.product_title,
            'product_image': imgs[0] if imgs else '',
            'order_id': it.order_id,
            'order_number': it.order.order_number,
            'delivered_at': it.order.delivered_at.strftime('%Y-%m-%d %H:%M') if it.order.delivered_at else None,
        })

    return JsonResponse({'status': 'success', 'count': len(pending), 'pending_reviews': pending})
