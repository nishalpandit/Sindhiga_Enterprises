import json
import secrets
from decimal import Decimal, InvalidOperation

from django.db.models import Max, Q
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from .customer_services import PROVIDER_ROLES, abs_media_url
from .models import (
    OrderItem,
    Product,
    ProductCategory,
    ProductImage,
    ProductOrder,
    ProductSubCategory,
    ReturnRequest,
)
from .sindhiga_ecommerce_views import _auth_user, _get_payload, _order_timeline

UNIT_OPTIONS = ('1 Unit', 'Piece', 'Box', 'Pack', 'Set', 'Meter', 'Coil', 'Roll', 'Pair')
_UNIT_LOOKUP = {u.lower(): u for u in UNIT_OPTIONS}
_ALLOWED_PRODUCT_STATUSES = ('active', 'draft', 'out_of_stock')


def _auth_vendor(request):
    user = _auth_user(request)
    if not user:
        return None, JsonResponse({'status': 'error', 'message': 'Authentication required.'}, status=401)
    if user.role not in PROVIDER_ROLES and not user.is_superuser:
        return None, JsonResponse({'status': 'error', 'message': 'Access denied. Vendor account required.'}, status=403)
    return user, None


def _parse_bool(raw, default=False):
    if raw is None:
        return default
    if isinstance(raw, bool):
        return raw
    return str(raw).strip().lower() in ('1', 'true', 'yes', 'on')


def _parse_decimal(raw, field_name):
    try:
        val = Decimal(str(raw).strip())
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError(f'Invalid {field_name}.')
    if not val.is_finite() or val < 0:
        raise ValueError(f'{field_name} must be a non-negative number.')
    return val


def _parse_int(raw, field_name):
    try:
        val = int(str(raw).strip())
    except (ValueError, TypeError):
        raise ValueError(f'Invalid {field_name}.')
    if val < 0:
        raise ValueError(f'{field_name} must be non-negative.')
    return val


def _parse_specs(raw):
    if not raw:
        return {}
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass
    return {}


def _generate_sku():
    return f"SKU-{timezone.now().strftime('%Y%m%d%H%M%S')}-{secrets.token_hex(2).upper()}"


def _serialize_vendor_product(request, p):
    images = []
    if p.image:
        cover = abs_media_url(request, p.image)
        if cover:
            images.append(cover)
    for gi in p.gallery_images.all():
        if gi.image:
            g_url = abs_media_url(request, gi.image)
            if g_url and g_url not in images:
                images.append(g_url)

    return {
        'id': p.id,
        'title': p.title,
        'sku': p.sku or '',
        'category_id': p.category_id,
        'category_name': p.category.name if p.category else '',
        'subcategory_id': p.subcategory_id,
        'subcategory_name': p.subcategory.name if p.subcategory else '',
        'sale_price': float(p.sale_price),
        'mrp_price': float(p.mrp_price),
        'discount_percent': p.discount_percent,
        'stock_quantity': p.stock_quantity,
        'unit': p.unit,
        'status': p.status,
        'description': p.description or '',
        'specifications': p.specifications or {},
        'is_featured': bool(p.is_featured),
        'images': images,
        'created_at': p.created_at.isoformat(),
        'updated_at': p.updated_at.isoformat(),
    }


def _collect_uploaded_images(request):
    files = (
        request.FILES.getlist('images')
        or request.FILES.getlist('images[]')
        or request.FILES.getlist('gallery_images')
        or request.FILES.getlist('gallery_images[]')
    )
    single = request.FILES.get('main_image') or request.FILES.get('image')
    if single and single not in files:
        files = [single] + list(files)
    return list(files)


@csrf_exempt
def vendor_ecom_categories_api(request):
    """List e-commerce categories and subcategories publicly (no token required)."""
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required.'}, status=405)

    categories = ProductCategory.objects.filter(status='active').prefetch_related('subcategories').order_by('order', 'name')
    data = []
    for cat in categories:
        subs = [
            {'id': sub.id, 'name': sub.name, 'status': sub.status}
            for sub in cat.subcategories.filter(status='active').order_by('order', 'name')
        ]
        data.append({
            'id': cat.id,
            'name': cat.name,
            'status': cat.status,
            'subcategories': subs,
        })

    return JsonResponse({
        'status': 'success',
        'categories': data,
        'unit_options': list(UNIT_OPTIONS),
    }, status=200)


@csrf_exempt
def vendor_ecom_products_api(request, product_id=None):
    """
    Vendor E-Commerce Product CRUD API.
    - GET: public (no token required); scopes to vendor's products when a vendor token is sent.
    - POST / PUT / PATCH / DELETE: Bearer token mandatory.
    URLs: /api/vendor/ecom/products/ and /api/vendor/ecom/products/<int:product_id>/
    """
    if request.method == 'GET':
        user = _auth_user(request)
        qs = Product.objects.select_related('category', 'subcategory').prefetch_related('gallery_images')
        if user and (user.role in PROVIDER_ROLES or user.is_superuser):
            qs = qs.filter(vendor=user)
        else:
            qs = qs.filter(status='active')
            vendor_id = request.GET.get('vendor_id', '').strip()
            if vendor_id.isdigit():
                qs = qs.filter(vendor_id=int(vendor_id))
        if product_id is not None:
            prod = qs.filter(id=product_id).first()
            if not prod:
                return JsonResponse({'status': 'error', 'message': 'Product not found.'}, status=404)
            return JsonResponse({'status': 'success', 'product': _serialize_vendor_product(request, prod)}, status=200)

        q = request.GET.get('q', '').strip()
        if q:
            qs = qs.filter(Q(title__icontains=q) | Q(sku__icontains=q) | Q(description__icontains=q))
        cat_id = request.GET.get('category_id', '').strip()
        if cat_id.isdigit():
            qs = qs.filter(category_id=int(cat_id))
        sub_id = request.GET.get('subcategory_id', '').strip()
        if sub_id.isdigit():
            qs = qs.filter(subcategory_id=int(sub_id))
        status_filter = request.GET.get('status', '').strip()
        if status_filter in _ALLOWED_PRODUCT_STATUSES:
            qs = qs.filter(status=status_filter)
        stock_filter = request.GET.get('stock', '').strip()
        if stock_filter == 'out':
            qs = qs.filter(stock_quantity__lte=0)
        elif stock_filter == 'low':
            qs = qs.filter(stock_quantity__gt=0, stock_quantity__lte=10)
        elif stock_filter == 'in_stock':
            qs = qs.filter(stock_quantity__gt=10)

        products = [_serialize_vendor_product(request, p) for p in qs.order_by('-created_at')]
        return JsonResponse({'status': 'success', 'count': len(products), 'products': products}, status=200)

    user, err = _auth_vendor(request)
    if err:
        return err

    if request.method == 'DELETE':
        data = _get_payload(request)
        target_id = product_id or data.get('product_id') or data.get('id')
        if not target_id:
            return JsonResponse({'status': 'error', 'message': 'product_id is required.'}, status=400)
        prod = Product.objects.filter(id=target_id, vendor=user).first()
        if not prod:
            return JsonResponse({'status': 'error', 'message': 'Product not found.'}, status=404)
        prod.delete()
        return JsonResponse({'status': 'success', 'message': 'Product deleted successfully.'}, status=200)

    if request.method not in ('POST', 'PUT', 'PATCH'):
        return JsonResponse({'status': 'error', 'message': 'Method not allowed.'}, status=405)

    data = _get_payload(request)
    action = str(data.get('action', '')).strip().lower()
    target_id = product_id or data.get('product_id') or data.get('id')

    if action in ('delete', 'delete_product'):
        if not target_id:
            return JsonResponse({'status': 'error', 'message': 'product_id is required.'}, status=400)
        prod = Product.objects.filter(id=target_id, vendor=user).first()
        if not prod:
            return JsonResponse({'status': 'error', 'message': 'Product not found.'}, status=404)
        prod.delete()
        return JsonResponse({'status': 'success', 'message': 'Product deleted successfully.'}, status=200)

    if action in ('toggle_status', 'update_status'):
        if not target_id:
            return JsonResponse({'status': 'error', 'message': 'product_id is required.'}, status=400)
        prod = Product.objects.filter(id=target_id, vendor=user).first()
        if not prod:
            return JsonResponse({'status': 'error', 'message': 'Product not found.'}, status=404)
        new_status = str(data.get('status', '')).strip().lower()
        if new_status not in _ALLOWED_PRODUCT_STATUSES:
            new_status = 'draft' if prod.status == 'active' else 'active'
        prod.status = new_status
        prod.save(update_fields=['status', 'updated_at'])
        return JsonResponse({
            'status': 'success',
            'message': f"Product status updated to {new_status}.",
            'product': _serialize_vendor_product(request, prod),
        }, status=200)

    if action in ('update_stock', 'stock'):
        if not target_id:
            return JsonResponse({'status': 'error', 'message': 'product_id is required.'}, status=400)
        prod = Product.objects.filter(id=target_id, vendor=user).first()
        if not prod:
            return JsonResponse({'status': 'error', 'message': 'Product not found.'}, status=404)
        try:
            qty = _parse_int(data.get('stock_quantity'), 'stock_quantity')
        except ValueError as exc:
            return JsonResponse({'status': 'error', 'message': str(exc)}, status=400)
        prod.stock_quantity = qty
        prod.save(update_fields=['stock_quantity', 'updated_at'])
        return JsonResponse({
            'status': 'success',
            'message': 'Stock updated.',
            'product': _serialize_vendor_product(request, prod),
        }, status=200)

    is_edit = (request.method in ('PUT', 'PATCH')) or (action in ('edit', 'edit_product', 'update')) or (product_id is not None) or bool(target_id)
    if is_edit:
        if not target_id:
            return JsonResponse({'status': 'error', 'message': 'product_id is required.'}, status=400)
        prod = Product.objects.filter(id=target_id, vendor=user).prefetch_related('gallery_images').first()
        if not prod:
            return JsonResponse({'status': 'error', 'message': 'Product not found.'}, status=404)

        try:
            if 'title' in data and str(data.get('title', '')).strip():
                prod.title = str(data['title']).strip()
            if 'category_id' in data or 'category' in data:
                cat_id = data.get('category_id') or data.get('category')
                cat = ProductCategory.objects.filter(id=cat_id).first() if cat_id else None
                if not cat:
                    return JsonResponse({'status': 'error', 'message': 'Valid category_id is required.'}, status=400)
                prod.category = cat
            if 'subcategory_id' in data or 'subcategory' in data:
                sub_id = data.get('subcategory_id') or data.get('subcategory')
                if sub_id:
                    sub = ProductSubCategory.objects.filter(id=sub_id, category=prod.category).first()
                    if not sub:
                        return JsonResponse({'status': 'error', 'message': 'Subcategory does not belong to category.'}, status=400)
                    prod.subcategory = sub
                else:
                    prod.subcategory = None

            if 'sale_price' in data or 'price' in data:
                prod.sale_price = _parse_decimal(data.get('sale_price') if 'sale_price' in data else data.get('price'), 'sale_price')
            if 'mrp_price' in data or 'mrp' in data:
                raw_mrp = data.get('mrp_price') if 'mrp_price' in data else data.get('mrp')
                prod.mrp_price = _parse_decimal(raw_mrp, 'mrp_price') if str(raw_mrp or '').strip() else prod.sale_price
            if prod.mrp_price and prod.mrp_price > 0 and prod.mrp_price < prod.sale_price:
                return JsonResponse({'status': 'error', 'message': 'mrp_price must be greater than or equal to sale_price.'}, status=400)

            if 'stock_quantity' in data:
                prod.stock_quantity = _parse_int(data.get('stock_quantity'), 'stock_quantity')
            if 'unit' in data and str(data.get('unit', '')).strip():
                unit_key = str(data['unit']).strip().lower()
                if unit_key not in _UNIT_LOOKUP:
                    return JsonResponse({'status': 'error', 'message': f"Invalid unit. Choose from: {', '.join(UNIT_OPTIONS)}."}, status=400)
                prod.unit = _UNIT_LOOKUP[unit_key]
            if 'status' in data:
                st = str(data.get('status', '')).strip().lower()
                if st not in _ALLOWED_PRODUCT_STATUSES:
                    return JsonResponse({'status': 'error', 'message': 'Invalid status. Choose active, draft, or out_of_stock.'}, status=400)
                prod.status = st
            if 'description' in data:
                prod.description = str(data.get('description', '')).strip()
            if 'specifications' in data:
                prod.specifications = _parse_specs(data.get('specifications'))
            if 'is_featured' in data:
                prod.is_featured = _parse_bool(data.get('is_featured'), prod.is_featured)
        except ValueError as exc:
            return JsonResponse({'status': 'error', 'message': str(exc)}, status=400)

        remove_imgs = (
            (request.POST.getlist('remove_images') if hasattr(request, 'POST') and request.POST.getlist('remove_images') else None)
            or data.get('remove_images')
            or data.get('remove_image_urls')
        )
        if isinstance(remove_imgs, str):
            try:
                remove_imgs = json.loads(remove_imgs)
            except Exception:
                remove_imgs = [x.strip() for x in remove_imgs.split(',') if x.strip()]
        if isinstance(remove_imgs, list) and remove_imgs:
            targets = {str(x).strip() for x in remove_imgs if str(x).strip()}
            if prod.image:
                cover_url = abs_media_url(request, prod.image)
                if cover_url in targets or prod.image.url in targets or prod.image.name in targets:
                    prod.image = None
            for gi in list(prod.gallery_images.all()):
                g_url = abs_media_url(request, gi.image) if gi.image else ''
                if str(gi.id) in targets or g_url in targets or (gi.image and (gi.image.url in targets or gi.image.name in targets)):
                    gi.delete()

        if _parse_bool(data.get('remove_main_image')):
            prod.image = None

        uploaded = _collect_uploaded_images(request)
        if uploaded and not prod.image:
            prod.image = uploaded[0]
            uploaded = uploaded[1:]
        prod.save()

        if uploaded:
            next_order = (prod.gallery_images.aggregate(mx=Max('order')).get('mx') or 0) + 1
            for offset, img_file in enumerate(uploaded):
                ProductImage.objects.create(product=prod, image=img_file, order=next_order + offset)

        prod.refresh_from_db()
        return JsonResponse({
            'status': 'success',
            'message': 'Product updated successfully.',
            'product': _serialize_vendor_product(request, prod),
        }, status=200)

    # Create Product
    title = str(data.get('title', '')).strip()
    if not title:
        return JsonResponse({'status': 'error', 'message': 'title is required.'}, status=400)
    cat_id = data.get('category_id') or data.get('category')
    category = ProductCategory.objects.filter(id=cat_id).first() if cat_id else None
    if not category:
        return JsonResponse({'status': 'error', 'message': 'Valid category_id is required.'}, status=400)

    sub_id = data.get('subcategory_id') or data.get('subcategory')
    subcategory = None
    if sub_id:
        subcategory = ProductSubCategory.objects.filter(id=sub_id, category=category).first()
        if not subcategory:
            return JsonResponse({'status': 'error', 'message': 'Subcategory does not belong to category.'}, status=400)

    try:
        raw_sale = data.get('sale_price') if 'sale_price' in data else data.get('price')
        if raw_sale is None or str(raw_sale).strip() == '':
            return JsonResponse({'status': 'error', 'message': 'sale_price is required.'}, status=400)
        sale_price = _parse_decimal(raw_sale, 'sale_price')
        raw_mrp = data.get('mrp_price') if 'mrp_price' in data else data.get('mrp')
        mrp_price = _parse_decimal(raw_mrp, 'mrp_price') if str(raw_mrp or '').strip() else sale_price
        if mrp_price > 0 and mrp_price < sale_price:
            return JsonResponse({'status': 'error', 'message': 'mrp_price must be greater than or equal to sale_price.'}, status=400)

        raw_stock = data.get('stock_quantity', 0)
        stock_quantity = _parse_int(raw_stock, 'stock_quantity')
    except ValueError as exc:
        return JsonResponse({'status': 'error', 'message': str(exc)}, status=400)

    unit_raw = str(data.get('unit', '1 Unit')).strip() or '1 Unit'
    if unit_raw.lower() not in _UNIT_LOOKUP:
        return JsonResponse({'status': 'error', 'message': f"Invalid unit. Choose from: {', '.join(UNIT_OPTIONS)}."}, status=400)
    unit = _UNIT_LOOKUP[unit_raw.lower()]

    status_val = str(data.get('status', 'active')).strip().lower() or 'active'
    if status_val not in _ALLOWED_PRODUCT_STATUSES:
        return JsonResponse({'status': 'error', 'message': 'Invalid status. Choose active, draft, or out_of_stock.'}, status=400)

    uploaded = _collect_uploaded_images(request)
    cover_image = uploaded[0] if uploaded else None
    gallery_files = uploaded[1:] if len(uploaded) > 1 else []

    prod = Product.objects.create(
        vendor=user,
        title=title,
        category=category,
        subcategory=subcategory,
        sale_price=sale_price,
        mrp_price=mrp_price,
        stock_quantity=stock_quantity,
        sku=_generate_sku(),
        unit=unit,
        status=status_val,
        description=str(data.get('description', '')).strip(),
        specifications=_parse_specs(data.get('specifications')),
        is_featured=_parse_bool(data.get('is_featured'), False),
        image=cover_image,
    )
    for idx, img_file in enumerate(gallery_files):
        ProductImage.objects.create(product=prod, image=img_file, order=idx)

    return JsonResponse({
        'status': 'success',
        'message': 'Product created successfully.',
        'product': _serialize_vendor_product(request, prod),
    }, status=201)


@csrf_exempt
def vendor_ecom_product_stock_api(request, product_id):
    """Quickly update stock_quantity for a vendor product."""
    if request.method not in ('POST', 'PUT', 'PATCH'):
        return JsonResponse({'status': 'error', 'message': 'POST, PUT, or PATCH required.'}, status=405)

    user, err = _auth_vendor(request)
    if err:
        return err

    prod = Product.objects.filter(id=product_id, vendor=user).first()
    if not prod:
        return JsonResponse({'status': 'error', 'message': 'Product not found.'}, status=404)

    data = _get_payload(request)
    try:
        qty = _parse_int(data.get('stock_quantity'), 'stock_quantity')
    except ValueError as exc:
        return JsonResponse({'status': 'error', 'message': str(exc)}, status=400)

    prod.stock_quantity = qty
    prod.save(update_fields=['stock_quantity', 'updated_at'])
    return JsonResponse({
        'status': 'success',
        'message': 'Stock updated.',
        'product': _serialize_vendor_product(request, prod),
    }, status=200)


@csrf_exempt
def vendor_ecom_orders_api(request, order_id=None):
    """
    List, inspect, confirm, or pack e-commerce orders containing the vendor's products.
    URLs: /api/vendor/ecom/orders/ and /api/vendor/ecom/orders/<int:order_id>/
    """
    user, err = _auth_vendor(request)
    if err:
        return err

    orders_qs = ProductOrder.objects.filter(items__product__vendor=user).distinct().order_by('-created_at')

    def serialize_vendor_order(o):
        vendor_items = []
        vendor_subtotal = Decimal('0.00')
        for it in o.items.select_related('product').prefetch_related('product__gallery_images').filter(product__vendor=user):
            imgs = []
            if it.product and it.product.image:
                imgs.append(abs_media_url(request, it.product.image))
            elif it.product_image:
                imgs.append(abs_media_url(request, None, it.product_image))
            vendor_subtotal += it.total_price
            vendor_items.append({
                'id': it.id,
                'product_id': it.product_id,
                'product_title': it.product_title,
                'product_image': imgs[0] if imgs else '',
                'unit_price': float(it.unit_price),
                'quantity': it.quantity,
                'total_price': float(it.total_price),
            })

        return {
            'id': o.id,
            'order_number': o.order_number,
            'customer_name': o.customer_name,
            'customer_phone': o.customer_phone,
            'delivery_address': o.delivery_address_text,
            'delivery_city': o.delivery_city,
            'delivery_state': o.delivery_state,
            'delivery_pincode': o.delivery_pincode,
            'vendor_items_subtotal': float(vendor_subtotal),
            'total_amount': float(o.total_amount),
            'payment_method': o.payment_method,
            'payment_status': o.payment_status,
            'order_status': o.order_status,
            'items': vendor_items,
            'timeline': _order_timeline(o),
            'created_at': o.created_at.strftime('%Y-%m-%d %H:%M'),
        }

    if request.method == 'GET':
        if order_id is not None:
            order = orders_qs.filter(id=order_id).first()
            if not order:
                return JsonResponse({'status': 'error', 'message': 'Order not found.'}, status=404)
            return JsonResponse({'status': 'success', 'order': serialize_vendor_order(order)}, status=200)

        status_filter = request.GET.get('status', '').strip().upper()
        if status_filter:
            orders_qs = orders_qs.filter(order_status=status_filter)

        results = [serialize_vendor_order(o) for o in orders_qs]
        return JsonResponse({'status': 'success', 'count': len(results), 'orders': results}, status=200)

    if request.method in ('POST', 'PUT', 'PATCH'):
        if order_id is None:
            return JsonResponse({'status': 'error', 'message': 'order_id is required.'}, status=400)
        order = orders_qs.filter(id=order_id).first()
        if not order:
            return JsonResponse({'status': 'error', 'message': 'Order not found.'}, status=404)

        data = _get_payload(request)
        action = str(data.get('action', '')).strip().lower()
        if action == 'confirm':
            if order.order_status != 'PENDING':
                return JsonResponse({'status': 'error', 'message': 'Only PENDING orders can be confirmed.'}, status=400)
            order.order_status = 'CONFIRMED'
            order.confirmed_at = timezone.now()
            order.save(update_fields=['order_status', 'confirmed_at', 'updated_at'])
        elif action == 'pack':
            if order.order_status not in ('PENDING', 'CONFIRMED'):
                return JsonResponse({'status': 'error', 'message': 'Only PENDING or CONFIRMED orders can be packed.'}, status=400)
            now = timezone.now()
            if not order.confirmed_at:
                order.confirmed_at = now
            order.order_status = 'PACKED'
            order.packed_at = now
            order.save(update_fields=['order_status', 'confirmed_at', 'packed_at', 'updated_at'])
        else:
            return JsonResponse({'status': 'error', 'message': 'Invalid action. Use confirm or pack.'}, status=400)

        return JsonResponse({
            'status': 'success',
            'message': f"Order marked as {order.order_status}.",
            'order': serialize_vendor_order(order),
        }, status=200)

    return JsonResponse({'status': 'error', 'message': 'Method not allowed.'}, status=405)


@csrf_exempt
def vendor_ecom_returns_api(request):
    """List return requests for orders containing the vendor's products."""
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'message': 'GET method required.'}, status=405)

    user, err = _auth_vendor(request)
    if err:
        return err

    returns_qs = ReturnRequest.objects.filter(order__items__product__vendor=user).select_related('order', 'customer').distinct().order_by('-created_at')
    data = []
    for ret in returns_qs:
        data.append({
            'id': ret.id,
            'order_id': ret.order_id,
            'order_number': ret.order.order_number,
            'customer_name': ret.customer.get_full_name() or ret.customer.username,
            'reason': ret.reason,
            'status': ret.status,
            'refund_amount': float(ret.refund_amount),
            'created_at': ret.created_at.strftime('%Y-%m-%d %H:%M'),
        })
    return JsonResponse({'status': 'success', 'count': len(data), 'returns': data}, status=200)
