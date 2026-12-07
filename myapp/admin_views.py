from pathlib import Path
from django.conf import settings
from django.utils.http import url_has_allowed_host_and_scheme
import csv
import json
from decimal import Decimal
from django.shortcuts import redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import user_passes_test
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Sum, Count, Q
from django.utils import timezone
from django.http import HttpResponse, HttpResponseRedirect
from django.urls import reverse

from .models import (
    CustomUser, CustomerAddress, UserProfile, GlobalSettings,
    ProductCategory, ProductSubCategory, Product, ProductOrder, Coupon, ReturnRequest,
    Category, Location, QuickService, ServiceBooking, ServiceTimeSlot,
    DeliveryPartnerProfile, DeliveryPayout, PayoutRequest, VendorKYC
)


def react_spa_view(request):
    """Serve the built React Admin SPA entry point directly without stale HTML caching."""
    dist_index = Path(settings.BASE_DIR) / "frontend" / "dist" / "index.html"
    if dist_index.exists():
        response = HttpResponse(dist_index.read_text(encoding="utf-8"), content_type="text/html")
        response["Cache-Control"] = "no-store"
        return response
    return HttpResponse("Super Admin UI is served via the React frontend.", content_type="text/plain")


def render(request, template, context=None):
    if getattr(request, "react_admin_api", False):
        from .react_admin_api import render_context
        return render_context(template, context or {})
    return react_spa_view(request)

def super_admin_check(user):
    return user.is_authenticated and (user.is_superuser or user.is_staff or getattr(user, 'role', '') == 'ADMIN')


# Authentication
def super_admin_login_view(request):
    if request.user.is_authenticated and (request.user.is_superuser or getattr(request.user, 'role', '') == 'ADMIN'):
        return redirect('/super-admin/')
    error = None
    next_url = request.GET.get('next', '/super-admin/')
    if request.method == 'POST':
        u = request.POST.get('username')
        p = request.POST.get('password')
        next_val = request.POST.get('next', '/super-admin/')
        user = authenticate(request, username=u, password=p)
        if user is not None and (user.is_superuser or getattr(user, 'role', '') == 'ADMIN'):
            login(request, user)
            if not url_has_allowed_host_and_scheme(next_val, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
                next_val = '/super-admin/'
            return redirect(next_val)
        else:
            error = "Invalid credentials or insufficient permissions."
    return render(request, 'superadmin/login.html', {'error': error, 'next': next_url})


def super_admin_logout_view(request):
    logout(request)
    return redirect('super_admin_login')


# Dashboard
@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_dashboard(request):
    """Admin dashboard overview and operational metrics."""
    total_customers = CustomUser.objects.filter(role__in=['CUSTOMER', 'USER'], is_superuser=False, is_staff=False).count()
    total_orders = ProductOrder.objects.count()
    total_service_bookings = ServiceBooking.objects.count()

    ecom_revenue = ProductOrder.objects.filter(payment_status='PAID').aggregate(sum=Sum('total_amount'))['sum'] or Decimal('0.00')
    services_revenue = ServiceBooking.objects.filter(payment_status='PAID').aggregate(sum=Sum('total_amount'))['sum'] or Decimal('0.00')
    total_revenue = ecom_revenue + services_revenue

    total_providers = CustomUser.objects.filter(role__in=['SERVICE_PROVIDER', 'VENDOR']).count()
    total_riders = DeliveryPartnerProfile.objects.count()
    pending_orders_count = ProductOrder.objects.filter(order_status='PENDING').count()
    packed_orders_count = ProductOrder.objects.filter(order_status='PACKED').count()
    unassigned_bookings_count = ServiceBooking.objects.filter(status='pending').count()

    recent_orders = ProductOrder.objects.select_related('customer', 'delivery_partner').order_by('-created_at')[:8]
    recent_bookings = ServiceBooking.objects.select_related('customer', 'vendor').order_by('-created_at')[:8]

    category_counts = list(Category.objects.annotate(chart_count=Count('quickservice')).order_by('-chart_count', 'name')[:5])

    context = {
        'total_categories': Category.objects.count(),
        'total_locations': Location.objects.count(),
        'growth_labels': json.dumps(['Customers', 'Service Providers', 'Delivery Partners', 'Area Admins']),
        'growth_data': json.dumps([total_customers, total_providers, total_riders, CustomUser.objects.filter(role='ADMIN').count()]),
        'category_chart_labels': json.dumps([category.name for category in category_counts]),
        'category_chart_data': json.dumps([category.chart_count for category in category_counts]),
        'total_customers': total_customers,
        'total_orders': total_orders,
        'total_service_bookings': total_service_bookings,
        'total_revenue': total_revenue,
        'ecom_revenue': ecom_revenue,
        'services_revenue': services_revenue,
        'total_vendors': total_providers,
        'total_delivery_partners': total_riders,
        'pending_orders_count': pending_orders_count,
        'packed_orders_count': packed_orders_count,
        'unassigned_bookings_count': unassigned_bookings_count,
        'recent_orders': recent_orders,
        'recent_bookings': recent_bookings,
    }
    return render(request, 'superadmin/dashboard.html', context)


# Customer Management
@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_customers(request):
    """Customer directory with search and status filtering."""
    q = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()

    customers_qs = CustomUser.objects.filter(role__in=['CUSTOMER', 'USER'], is_superuser=False, is_staff=False).select_related('user_profile').order_by('-date_joined')

    if q:
        customers_qs = customers_qs.filter(
            Q(username__icontains=q) |
            Q(email__icontains=q) |
            Q(first_name__icontains=q) |
            Q(last_name__icontains=q) |
            Q(user_profile__phone_number__icontains=q)
        )

    if status_filter == 'active':
        customers_qs = customers_qs.filter(is_active=True)
    elif status_filter == 'blocked':
        customers_qs = customers_qs.filter(is_active=False)

    paginator = Paginator(customers_qs, 10)
    page_number = request.GET.get('page')
    customers = paginator.get_page(page_number)

    return render(request, 'superadmin/customers.html', {
        'customers': customers,
        'q': q,
        'status_filter': status_filter,
        'total_count': customers_qs.count()
    })


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_customer_detail(request, user_id):
    """View customer details, addresses, and transaction history."""
    customer = get_object_or_404(CustomUser.objects.select_related('user_profile'), pk=user_id, role__in=['CUSTOMER', 'USER'], is_superuser=False, is_staff=False)
    addresses = CustomerAddress.objects.filter(user=customer)
    orders = ProductOrder.objects.filter(customer=customer).order_by('-created_at')[:10]
    bookings = ServiceBooking.objects.filter(customer=customer).order_by('-created_at')[:10]

    return render(request, 'superadmin/customer_detail.html', {
        'customer': customer,
        'addresses': addresses,
        'orders': orders,
        'bookings': bookings
    })


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_customer_toggle(request, user_id):
    """Block or unblock a user account."""
    customer = get_object_or_404(CustomUser, pk=user_id, role__in=['CUSTOMER', 'USER'], is_superuser=False, is_staff=False)
    customer.is_active = not customer.is_active
    customer.save()
    action = "unblocked" if customer.is_active else "blocked"
    messages.success(request, f"Customer {customer.username} has been {action}.")
    return HttpResponseRedirect(request.META.get('HTTP_REFERER', reverse('super_admin_customers')))


# E-Commerce Management
@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_ecom_categories(request):
    """Category and subcategory listing."""
    q = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()
    categories_qs = ProductCategory.objects.prefetch_related('subcategories').annotate(
        product_count=Count('products')
    ).order_by('order', 'name')
    if q:
        categories_qs = categories_qs.filter(Q(name__icontains=q) | Q(subcategories__name__icontains=q)).distinct()
    if status_filter in ('active', 'inactive'):
        categories_qs = categories_qs.filter(status=status_filter)
    paginator = Paginator(categories_qs, 10)
    categories = paginator.get_page(request.GET.get('page'))

    return render(request, 'superadmin/ecom_categories.html', {
        'categories': categories
    })


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_ecom_category_create(request):
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        slug = request.POST.get('slug', '').strip() or name.lower().replace(' ', '-')
        description = request.POST.get('description', '').strip()
        icon_class = request.POST.get('icon', 'fa-box').strip() or 'fa-box'
        status = 'active' if request.POST.get('is_active') == 'on' else 'inactive'
        image = request.FILES.get('image')

        if not name:
            messages.error(request, 'Category name is required.')
            return redirect('super_admin_ecom_categories')

        ProductCategory.objects.create(
            name=name, slug=slug, description=description,
            icon_class=icon_class, status=status, image=image
        )
        messages.success(request, f'Product category "{name}" created successfully.')
        return redirect('super_admin_ecom_categories')

    return render(request, 'superadmin/ecom_category_form.html', {'mode': 'create'})


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_ecom_category_edit(request, cat_id):
    cat = get_object_or_404(ProductCategory, pk=cat_id)
    if request.method == 'POST':
        cat.name = (request.POST.get('name') or cat.name or '').strip()
        cat.slug = (request.POST.get('slug') or cat.slug or '').strip()
        cat.description = (request.POST.get('description') or cat.description or '').strip()
        cat.icon_class = (request.POST.get('icon') or cat.icon_class or '').strip() or 'fa-box'
        cat.status = 'active' if request.POST.get('is_active') == 'on' else 'inactive'
        if 'image' in request.FILES:
            cat.image = request.FILES['image']
        cat.save()
        messages.success(request, f'Category "{cat.name}" updated successfully.')
        return redirect('super_admin_ecom_categories')

    return render(request, 'superadmin/ecom_category_form.html', {'mode': 'edit', 'category': cat})


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_ecom_category_delete(request, cat_id):
    cat = get_object_or_404(ProductCategory, pk=cat_id)
    name = cat.name
    cat.delete()
    messages.success(request, f'Category "{name}" deleted.')
    return redirect('super_admin_ecom_categories')


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_ecom_subcategory_create(request):
    categories = ProductCategory.objects.all().order_by('name')
    if request.method == 'POST':
        cat_id = request.POST.get('category')
        name = request.POST.get('name', '').strip()
        slug = request.POST.get('slug', '').strip() or name.lower().replace(' ', '-')
        status = 'active' if request.POST.get('is_active') == 'on' else 'inactive'
        image = request.FILES.get('image')

        if not name or not cat_id:
            messages.error(request, 'Parent category and subcategory name are required.')
            return redirect('super_admin_ecom_categories')

        category = get_object_or_404(ProductCategory, pk=cat_id)
        ProductSubCategory.objects.create(
            category=category, name=name, slug=slug, status=status, image=image
        )
        messages.success(request, f'Subcategory "{name}" created under {category.name}.')
        return redirect('super_admin_ecom_categories')

    return render(request, 'superadmin/ecom_subcategory_form.html', {'mode': 'create', 'categories': categories})


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_ecom_subcategory_edit(request, sub_id):
    sub = get_object_or_404(ProductSubCategory, pk=sub_id)
    categories = ProductCategory.objects.all().order_by('name')
    if request.method == 'POST':
        cat_id = request.POST.get('category')
        if cat_id:
            sub.category = get_object_or_404(ProductCategory, pk=cat_id)
        sub.name = (request.POST.get('name') or sub.name or '').strip()
        sub.slug = (request.POST.get('slug') or sub.slug or '').strip()
        sub.status = 'active' if request.POST.get('is_active') == 'on' else 'inactive'
        if 'image' in request.FILES:
            sub.image = request.FILES['image']
        sub.save()
        messages.success(request, f'Subcategory "{sub.name}" updated.')
        return redirect('super_admin_ecom_categories')

    return render(request, 'superadmin/ecom_subcategory_form.html', {'mode': 'edit', 'sub': sub, 'categories': categories})


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_ecom_subcategory_delete(request, sub_id):
    sub = get_object_or_404(ProductSubCategory, pk=sub_id)
    name = sub.name
    sub.delete()
    messages.success(request, f'Subcategory "{name}" deleted.')
    return redirect('super_admin_ecom_categories')


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_ecom_products(request):
    """Product catalog and inventory management."""
    q = request.GET.get('q', '').strip()
    cat_id = request.GET.get('category', '').strip()
    stock_status = request.GET.get('stock', '').strip()

    products_qs = Product.objects.select_related('category', 'subcategory').order_by('-created_at')

    if q:
        products_qs = products_qs.filter(
            Q(title__icontains=q) |
            Q(sku__icontains=q) |
            Q(brand__icontains=q)
        )
    if cat_id:
        products_qs = products_qs.filter(category_id=cat_id)

    if stock_status == 'out':
        products_qs = products_qs.filter(stock_quantity__lte=0)
    elif stock_status == 'low':
        products_qs = products_qs.filter(stock_quantity__gt=0, stock_quantity__lte=10)
    elif stock_status == 'in_stock':
        products_qs = products_qs.filter(stock_quantity__gt=10)

    categories = ProductCategory.objects.all().order_by('name')

    paginator = Paginator(products_qs, 10)
    page_number = request.GET.get('page')
    products = paginator.get_page(page_number)

    return render(request, 'superadmin/ecom_products.html', {
        'products': products,
        'categories': categories,
        'q': q,
        'selected_category': cat_id,
        'stock_status': stock_status,
        'total_count': products_qs.count()
    })


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_ecom_product_create(request):
    categories = ProductCategory.objects.all().order_by('name')
    subcategories = ProductSubCategory.objects.select_related('category').order_by('name')
    if request.method == 'POST':
        title = request.POST.get('title', '').strip()
        cat_id = request.POST.get('category')
        sub_id = request.POST.get('subcategory')
        sale_price = Decimal(request.POST.get('price', '0') or '0')
        mrp_price = Decimal(request.POST.get('mrp', '0') or sale_price)
        stock_quantity = int(request.POST.get('stock_quantity', '0') or '0')
        sku = request.POST.get('sku', '').strip() or f"SKU-{timezone.now().strftime('%Y%m%d%H%M%S')}"
        brand = request.POST.get('brand', 'Elec Mart').strip()
        unit = request.POST.get('unit', '1 Unit').strip() or '1 Unit'
        description = request.POST.get('description', '').strip()
        status = 'active' if request.POST.get('is_available') == 'on' else 'draft'
        image = request.FILES.get('main_image')

        category = get_object_or_404(ProductCategory, pk=cat_id) if cat_id else None
        subcategory = get_object_or_404(ProductSubCategory, pk=sub_id) if sub_id else None

        prod = Product.objects.create(
            title=title, category=category, subcategory=subcategory,
            sale_price=sale_price, mrp_price=mrp_price,
            stock_quantity=stock_quantity, sku=sku, brand=brand, unit=unit,
            description=description, status=status, image=image
        )
        messages.success(request, f'Product "{prod.title}" added to inventory.')
        return redirect('super_admin_ecom_products')

    return render(request, 'superadmin/ecom_product_form.html', {
        'mode': 'create',
        'categories': categories,
        'subcategories': subcategories
    })


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_ecom_product_edit(request, product_id):
    prod = get_object_or_404(Product, pk=product_id)
    categories = ProductCategory.objects.all().order_by('name')
    subcategories = ProductSubCategory.objects.select_related('category').order_by('name')
    if request.method == 'POST':
        prod.title = request.POST.get('title', prod.title).strip()
        cat_id = request.POST.get('category')
        if cat_id:
            prod.category_id = cat_id
        sub_id = request.POST.get('subcategory')
        prod.subcategory_id = sub_id if sub_id else None
        prod.sale_price = Decimal(request.POST.get('price', prod.sale_price) or prod.sale_price)
        prod.mrp_price = Decimal(request.POST.get('mrp', prod.mrp_price) or prod.mrp_price)
        prod.stock_quantity = int(request.POST.get('stock_quantity', prod.stock_quantity) or 0)
        prod.sku = request.POST.get('sku', prod.sku).strip()
        prod.brand = request.POST.get('brand', prod.brand).strip()
        prod.unit = request.POST.get('unit', prod.unit).strip() or '1 Unit'
        prod.description = request.POST.get('description', prod.description).strip()
        prod.status = 'active' if request.POST.get('is_available') == 'on' else ('out_of_stock' if prod.status == 'out_of_stock' else 'draft')
        if 'main_image' in request.FILES:
            prod.image = request.FILES['main_image']
        prod.save()
        messages.success(request, f'Product "{prod.title}" updated.')
        return redirect('super_admin_ecom_products')

    return render(request, 'superadmin/ecom_product_form.html', {
        'mode': 'edit',
        'product': prod,
        'categories': categories,
        'subcategories': subcategories
    })


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_ecom_product_stock(request, product_id):
    """Quick inline inventory stock update."""
    prod = get_object_or_404(Product, pk=product_id)
    if request.method == 'POST':
        try:
            qty = max(0, int(request.POST.get('stock_quantity', prod.stock_quantity)))
            prod.stock_quantity = qty
            prod.save(update_fields=['stock_quantity', 'updated_at'])
            messages.success(request, f'Stock for "{prod.title}" updated to {qty}.')
        except ValueError:
            messages.error(request, 'Invalid stock quantity.')
    return HttpResponseRedirect(request.META.get('HTTP_REFERER', reverse('super_admin_ecom_products')))


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_ecom_product_delete(request, product_id):
    prod = get_object_or_404(Product, pk=product_id)
    title = prod.title
    prod.delete()
    messages.success(request, f'Product "{title}" deleted from catalog.')
    return redirect('super_admin_ecom_products')


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_ecom_orders(request):
    """Order listing and management."""
    status_filter = request.GET.get('status', '').strip()
    q = request.GET.get('q', '').strip()

    orders_qs = ProductOrder.objects.select_related('customer', 'delivery_partner').order_by('-created_at')

    if status_filter:
        orders_qs = orders_qs.filter(order_status=status_filter)
    if q:
        orders_qs = orders_qs.filter(
            Q(order_number__icontains=q) |
            Q(customer_name__icontains=q) |
            Q(customer_phone__icontains=q)
        )

    paginator = Paginator(orders_qs, 10)
    page_number = request.GET.get('page')
    orders = paginator.get_page(page_number)

    return render(request, 'superadmin/ecom_orders.html', {
        'orders': orders,
        'status_filter': status_filter,
        'q': q,
        'total_count': orders_qs.count()
    })


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_ecom_order_detail(request, order_id):
    """Order detail view with packaging and rider assignment."""
    order = get_object_or_404(ProductOrder.objects.select_related('customer', 'delivery_partner'), pk=order_id)
    items = order.items.select_related('product')
    available_riders = DeliveryPartnerProfile.objects.select_related('user').filter(user__is_active=True, is_verified=True)

    return render(request, 'superadmin/ecom_order_detail.html', {
        'order': order,
        'items': items,
        'available_riders': available_riders
    })


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_ecom_order_pack(request, order_id):
    """Mark an order as packed and ready for delivery partner."""
    order = get_object_or_404(ProductOrder, pk=order_id)
    order.order_status = 'PACKED'
    order.packed_at = timezone.now()
    order.save()
    messages.success(request, f"Order #{order.order_number} marked as PACKED.")
    return redirect('super_admin_ecom_order_detail', order_id=order.id)


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_ecom_order_cancel(request, order_id):
    """Cancel an order and restore item stock."""
    order = get_object_or_404(ProductOrder, pk=order_id)
    if request.method == 'POST' and order.order_status not in ['DELIVERED', 'CANCELLED']:
        with transaction.atomic():
            for item in order.items.select_related('product'):
                if item.product:
                    item.product.stock_quantity += item.quantity
                    item.product.save(update_fields=['stock_quantity'])
            order.order_status = 'CANCELLED'
            order.cancellation_reason = request.POST.get('reason', 'Cancelled by Admin').strip() or 'Cancelled by Admin'
            order.save()
        messages.info(request, f"Order #{order.order_number} cancelled and inventory restored.")
    return redirect('super_admin_ecom_order_detail', order_id=order.id)


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_ecom_coupons(request):
    """Coupons and promotional discounts."""
    coupons_qs = Coupon.objects.all().order_by('-id')
    coupons = Paginator(coupons_qs, 10).get_page(request.GET.get('page'))
    return render(request, 'superadmin/ecom_coupons.html', {'coupons': coupons})


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_ecom_coupon_create(request):
    if request.method == 'POST':
        code = request.POST.get('code', '').strip().upper()
        discount_type = request.POST.get('discount_type', 'percentage').lower()
        discount_value = Decimal(request.POST.get('discount_value', '0') or '0')
        min_order_amount = Decimal(request.POST.get('min_order_value', '0') or '0')
        valid_until = request.POST.get('valid_to')
        is_active = request.POST.get('is_active') == 'on'

        if not code or not discount_value:
            messages.error(request, 'Coupon code and discount value are required.')
            return redirect('super_admin_ecom_coupons')

        Coupon.objects.create(
            code=code, discount_type=discount_type, discount_value=discount_value,
            min_order_amount=min_order_amount,
            valid_until=valid_until if valid_until else timezone.now() + timezone.timedelta(days=30),
            is_active=is_active
        )
        messages.success(request, f'Coupon "{code}" created successfully.')
        return redirect('super_admin_ecom_coupons')

    return render(request, 'superadmin/ecom_coupon_form.html', {'mode': 'create'})


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_ecom_coupon_edit(request, coupon_id):
    coupon = get_object_or_404(Coupon, pk=coupon_id)
    if request.method == 'POST':
        coupon.code = request.POST.get('code', coupon.code).strip().upper()
        coupon.discount_type = request.POST.get('discount_type', coupon.discount_type).lower()
        coupon.discount_value = Decimal(request.POST.get('discount_value', coupon.discount_value) or coupon.discount_value)
        coupon.min_order_amount = Decimal(request.POST.get('min_order_value', coupon.min_order_amount) or 0)
        valid_until = request.POST.get('valid_to')
        if valid_until:
            coupon.valid_until = valid_until
        coupon.is_active = request.POST.get('is_active') == 'on'
        coupon.save()
        messages.success(request, f'Coupon "{coupon.code}" updated.')
        return redirect('super_admin_ecom_coupons')

    return render(request, 'superadmin/ecom_coupon_form.html', {'mode': 'edit', 'coupon': coupon})


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_ecom_coupon_toggle(request, coupon_id):
    coupon = get_object_or_404(Coupon, pk=coupon_id)
    coupon.is_active = not coupon.is_active
    coupon.save()
    messages.success(request, f'Coupon "{coupon.code}" {"enabled" if coupon.is_active else "disabled"}.')
    return redirect('super_admin_ecom_coupons')


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_ecom_coupon_delete(request, coupon_id):
    coupon = get_object_or_404(Coupon, pk=coupon_id)
    code = coupon.code
    coupon.delete()
    messages.success(request, f'Coupon "{code}" deleted.')
    return redirect('super_admin_ecom_coupons')


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_ecom_returns(request):
    """Order return and refund requests."""
    returns_qs = ReturnRequest.objects.select_related('order', 'customer').order_by('-created_at')
    returns_page = Paginator(returns_qs, 10).get_page(request.GET.get('page'))
    return render(request, 'superadmin/ecom_returns.html', {'returns': returns_page})


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_ecom_return_action(request, return_id, action):
    ret = get_object_or_404(ReturnRequest.objects.select_related('order', 'customer'), pk=return_id)
    if action == 'approve':
        ret.status = 'APPROVED'
        ret.save()
        messages.success(request, f"Return request #{ret.id} approved.")
    elif action == 'reject':
        ret.status = 'REJECTED'
        ret.save()
        messages.info(request, f"Return request #{ret.id} rejected.")
    elif action == 'refund':
        if ret.status != 'REFUNDED':
            with transaction.atomic():
                refund_amt = ret.refund_amount if ret.refund_amount and ret.refund_amount > 0 else ret.order.total_amount
                ret.refund_amount = refund_amt
                ret.status = 'REFUNDED'
                ret.save()
                profile, _ = UserProfile.objects.get_or_create(user=ret.customer)
                profile.wallet_balance = (profile.wallet_balance or Decimal('0.00')) + refund_amt
                profile.save(update_fields=['wallet_balance'])
            messages.success(request, f"Return #{ret.id} refunded (₹{refund_amt} credited to customer wallet).")
    return redirect('super_admin_ecom_returns')


# Service Management
@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_service_categories(request):
    """Service trade category listing."""
    categories_qs = Category.objects.annotate(service_count=Count('quickservice')).order_by('name')
    categories = Paginator(categories_qs, 10).get_page(request.GET.get('page'))
    return render(request, 'superadmin/service_categories.html', {'categories': categories})


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_service_category_create(request):
    """Create a home service category."""
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        service_type = request.POST.get('service_type', 'quick_service').strip()
        status = 'active' if request.POST.get('is_active') == 'on' else 'inactive'
        image = request.FILES.get('image')

        if not name:
            messages.error(request, 'Category name is required.')
            return redirect('super_admin_service_categories')

        Category.objects.create(
            name=name,
            service_type=service_type,
            status=status,
            image=image
        )
        messages.success(request, f'Service category "{name}" created successfully.')
        return redirect('super_admin_service_categories')

    return render(request, 'superadmin/service_category_form.html', {'mode': 'create'})


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_service_category_edit(request, cat_id):
    """Edit an existing home service category."""
    cat = get_object_or_404(Category, pk=cat_id)
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        if name:
            cat.name = name
        cat.service_type = request.POST.get('service_type', cat.service_type).strip()
        cat.status = 'active' if request.POST.get('is_active') == 'on' else 'inactive'
        if 'image' in request.FILES:
            cat.image = request.FILES['image']
        cat.save()
        messages.success(request, f'Service category "{cat.name}" updated.')
        return redirect('super_admin_service_categories')

    return render(request, 'superadmin/service_category_form.html', {'mode': 'edit', 'category': cat})


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_service_category_toggle(request, cat_id):
    """Toggle service category active/inactive status."""
    cat = get_object_or_404(Category, pk=cat_id)
    cat.status = 'inactive' if cat.status == 'active' else 'active'
    cat.save()
    messages.success(request, f'Service category "{cat.name}" marked as {cat.status}.')
    return redirect('super_admin_service_categories')


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_service_category_delete(request, cat_id):
    """Delete a service category."""
    cat = get_object_or_404(Category, pk=cat_id)
    name = cat.name
    cat.delete()
    messages.success(request, f'Service category "{name}" deleted.')
    return redirect('super_admin_service_categories')


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_service_catalog(request):
    """Services catalog and pricing management."""
    q = request.GET.get('q', '').strip()
    cat_id = request.GET.get('category', '').strip()

    services_qs = QuickService.objects.select_related('category', 'vendor').order_by('title')
    if q:
        services_qs = services_qs.filter(Q(title__icontains=q) | Q(description__icontains=q))
    if cat_id:
        services_qs = services_qs.filter(category_id=cat_id)

    categories = Category.objects.all().order_by('name')
    services = Paginator(services_qs, 10).get_page(request.GET.get('page'))
    return render(request, 'superadmin/service_catalog.html', {
        'services': services,
        'categories': categories,
        'q': q,
        'selected_category': cat_id
    })


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_service_catalog_create(request):
    """Create a fixed-price doorstep service."""
    categories = Category.objects.all().order_by('name')
    providers = CustomUser.objects.filter(role__in=['SERVICE_PROVIDER', 'VENDOR'], is_active=True).order_by('first_name', 'username')

    if request.method == 'POST':
        title = request.POST.get('title', '').strip()
        cat_id = request.POST.get('category')
        vendor_id = request.POST.get('vendor')
        base_price = Decimal(request.POST.get('base_price', '0') or '0')
        duration = request.POST.get('duration', '45 mins').strip() or '45 mins'
        delivery_mode = request.POST.get('delivery_mode', 'home').strip()
        gender = request.POST.get('gender', 'all').strip()
        status = request.POST.get('status', 'active').strip()
        description = request.POST.get('description', '').strip()
        image = request.FILES.get('image')

        if not title:
            messages.error(request, 'Service title is required.')
            return redirect('super_admin_service_catalog_create')

        category = get_object_or_404(Category, pk=cat_id) if cat_id else None
        vendor = get_object_or_404(CustomUser, pk=vendor_id) if vendor_id else request.user

        QuickService.objects.create(
            title=title,
            category=category,
            vendor=vendor,
            base_price=base_price,
            duration=duration,
            delivery_mode=delivery_mode,
            gender=gender,
            status=status,
            description=description,
            image=image
        )
        messages.success(request, f'Service "{title}" added to catalog.')
        return redirect('super_admin_service_catalog')

    return render(request, 'superadmin/service_catalog_form.html', {
        'mode': 'create',
        'categories': categories,
        'providers': providers
    })


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_service_catalog_edit(request, service_id):
    """Edit an existing doorstep service."""
    service = get_object_or_404(QuickService, pk=service_id)
    categories = Category.objects.all().order_by('name')
    providers = CustomUser.objects.filter(role__in=['SERVICE_PROVIDER', 'VENDOR'], is_active=True).order_by('first_name', 'username')

    if request.method == 'POST':
        title = request.POST.get('title', '').strip()
        if title:
            service.title = title
        cat_id = request.POST.get('category')
        service.category_id = cat_id if cat_id else None
        vendor_id = request.POST.get('vendor')
        if vendor_id:
            service.vendor_id = vendor_id
        service.base_price = Decimal(request.POST.get('base_price', service.base_price) or service.base_price)
        service.duration = request.POST.get('duration', service.duration).strip() or '45 mins'
        service.delivery_mode = request.POST.get('delivery_mode', service.delivery_mode).strip()
        service.gender = request.POST.get('gender', service.gender).strip()
        service.status = request.POST.get('status', service.status).strip()
        service.description = request.POST.get('description', '').strip()
        if 'image' in request.FILES:
            service.image = request.FILES['image']
        service.save()
        messages.success(request, f'Service "{service.title}" updated.')
        return redirect('super_admin_service_catalog')

    return render(request, 'superadmin/service_catalog_form.html', {
        'mode': 'edit',
        'service': service,
        'categories': categories,
        'providers': providers
    })


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_service_catalog_toggle(request, service_id):
    """Toggle service status between active and paused."""
    service = get_object_or_404(QuickService, pk=service_id)
    service.status = 'paused' if service.status == 'active' else 'active'
    service.save()
    messages.success(request, f'Service "{service.title}" is now {service.status}.')
    return redirect('super_admin_service_catalog')


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_service_catalog_delete(request, service_id):
    """Delete a service from the catalog."""
    service = get_object_or_404(QuickService, pk=service_id)
    title = service.title
    service.delete()
    messages.success(request, f'Service "{title}" deleted.')
    return redirect('super_admin_service_catalog')


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_service_providers(request):
    """Service provider directory with KYC verification status and filtering."""
    q = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip().lower()

    providers_qs = CustomUser.objects.filter(
        role__in=['SERVICE_PROVIDER', 'VENDOR']
    ).select_related('vendor_profile', 'user_profile', 'kyc_document').order_by('-date_joined')
    if q:
        providers_qs = providers_qs.filter(
            Q(username__icontains=q) |
            Q(first_name__icontains=q) |
            Q(last_name__icontains=q) |
            Q(email__icontains=q) |
            Q(vendor_profile__mobile__icontains=q) |
            Q(vendor_profile__company_name__icontains=q) |
            Q(vendor_profile__vendor_code__icontains=q) |
            Q(kyc_document__id_number__icontains=q)
        )
    if status_filter == 'active':
        providers_qs = providers_qs.filter(is_active=True)
    elif status_filter == 'suspended':
        providers_qs = providers_qs.filter(is_active=False)
    elif status_filter in ('approved', 'verified'):
        providers_qs = providers_qs.filter(kyc_document__status='approved')
    elif status_filter == 'pending':
        providers_qs = providers_qs.filter(kyc_document__status='pending')
    elif status_filter == 'rejected':
        providers_qs = providers_qs.filter(kyc_document__status='rejected')
    elif status_filter == 'not_submitted':
        providers_qs = providers_qs.filter(kyc_document__isnull=True)

    providers = Paginator(providers_qs, 10).get_page(request.GET.get('page'))
    return render(request, 'superadmin/service_providers.html', {
        'providers': providers,
        'q': q,
        'status_filter': status_filter
    })


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_service_provider_verify(request, user_id):
    """Verify (approve), reject, or revoke KYC verification for a service provider."""
    provider = get_object_or_404(CustomUser, pk=user_id, role__in=['SERVICE_PROVIDER', 'VENDOR'])
    if request.method == 'POST':
        action = (request.POST.get('action') or '').strip().lower()
        admin_notes = (request.POST.get('admin_notes') or '').strip()
        kyc = VendorKYC.objects.filter(vendor=provider).first()
        display_name = provider.get_full_name() or provider.username

        if action == 'reject':
            if not kyc:
                messages.error(request, f'Cannot reject "{display_name}": no KYC documents have been submitted yet.')
                return redirect('super_admin_service_providers')
            kyc.status = 'rejected'
            kyc.admin_notes = admin_notes or 'Documents did not meet platform verification criteria.'
            kyc.reviewed_by = request.user
            kyc.reviewed_at = timezone.now()
            kyc.save()
            messages.warning(request, f'Service provider "{display_name}" verification rejected.')
        elif action == 'revoke' or (not action and kyc and kyc.status == 'approved'):
            if not kyc:
                messages.error(request, f'No verification record found for "{display_name}".')
                return redirect('super_admin_service_providers')
            kyc.status = 'pending'
            if admin_notes:
                kyc.admin_notes = admin_notes
            kyc.reviewed_by = request.user
            kyc.reviewed_at = timezone.now()
            kyc.save()
            messages.success(request, f'Verification revoked for "{display_name}" (marked pending).')
        else:
            if kyc:
                kyc.status = 'approved'
                kyc.admin_notes = admin_notes
                kyc.reviewed_by = request.user
                kyc.reviewed_at = timezone.now()
                kyc.save()
            else:
                id_proof_val = ''
                vp = getattr(provider, 'vendor_profile', None)
                if vp and vp.id_proof:
                    id_proof_val = vp.id_proof
                VendorKYC.objects.create(
                    vendor=provider,
                    id_type='aadhaar',
                    id_number=id_proof_val or 'ADMIN-VERIFIED',
                    status='approved',
                    admin_notes=admin_notes or 'Verified by administrator.',
                    reviewed_by=request.user,
                    reviewed_at=timezone.now(),
                )
            messages.success(request, f'Service provider "{display_name}" verified successfully.')
    return redirect('super_admin_service_providers')


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_service_provider_toggle(request, user_id):
    """Activate or suspend a service provider account."""
    provider = get_object_or_404(CustomUser, pk=user_id, role__in=['SERVICE_PROVIDER', 'VENDOR'])
    provider.is_active = not provider.is_active
    provider.save()
    action = 'activated' if provider.is_active else 'suspended'
    messages.success(request, f'Provider "{provider.get_full_name() or provider.username}" has been {action}.')
    return redirect('super_admin_service_providers')


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_service_bookings(request):
    """Customer service bookings and provider dispatch."""
    status_filter = request.GET.get('status', '').strip()
    bookings_qs = ServiceBooking.objects.select_related('customer', 'vendor', 'quick_service').order_by('-created_at')

    if status_filter:
        bookings_qs = bookings_qs.filter(status=status_filter)

    paginator = Paginator(bookings_qs, 10)
    page_number = request.GET.get('page')
    bookings = paginator.get_page(page_number)

    available_providers = CustomUser.objects.filter(role__in=['SERVICE_PROVIDER', 'VENDOR'], is_active=True).select_related('vendor_profile')

    return render(request, 'superadmin/service_bookings.html', {
        'bookings': bookings,
        'status_filter': status_filter,
        'available_providers': available_providers
    })


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_service_booking_assign(request, booking_id):
    """Assign service provider to a customer booking."""
    booking = get_object_or_404(ServiceBooking, pk=booking_id)
    if request.method == 'POST':
        provider_id = request.POST.get('provider_id')
        provider = get_object_or_404(CustomUser, pk=provider_id, role__in=['SERVICE_PROVIDER', 'VENDOR'])
        booking.vendor = provider
        booking.status = 'assigned'
        booking.save()
        messages.success(request, f"Service Booking #{booking.booking_number} assigned to {provider.get_full_name() or provider.username}.")
    return redirect('super_admin_service_bookings')


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_service_booking_cancel(request, booking_id):
    """Cancel a service booking from admin."""
    booking = get_object_or_404(ServiceBooking, pk=booking_id)
    if request.method == 'POST' and booking.status != 'completed':
        booking.status = 'cancelled'
        booking.save()
        messages.info(request, f"Service Booking #{booking.booking_number} has been cancelled.")
    return redirect('super_admin_service_bookings')


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_service_time_slots(request):
    """Service arrival time slot settings."""
    slots_qs = ServiceTimeSlot.objects.all().order_by('order', 'id')
    slots = Paginator(slots_qs, 10).get_page(request.GET.get('page'))
    return render(request, 'superadmin/service_time_slots.html', {'slots': slots})


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_service_time_slot_create(request):
    """Create a service arrival time slot."""
    if request.method == 'POST':
        label = request.POST.get('label', '').strip()
        start_time = request.POST.get('start_time', '').strip()
        end_time = request.POST.get('end_time', '').strip()
        order = int(request.POST.get('order', '0') or '0')
        is_active = request.POST.get('is_active') == 'on'

        if not label or not start_time or not end_time:
            messages.error(request, 'Label, start time, and end time are required.')
            return redirect('super_admin_service_time_slot_create')

        ServiceTimeSlot.objects.create(
            label=label,
            start_time=start_time,
            end_time=end_time,
            order=order,
            is_active=is_active
        )
        messages.success(request, f'Time slot "{label}" created.')
        return redirect('super_admin_service_time_slots')

    return render(request, 'superadmin/service_time_slot_form.html', {'mode': 'create'})


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_service_time_slot_edit(request, slot_id):
    """Edit an existing arrival time slot."""
    slot = get_object_or_404(ServiceTimeSlot, pk=slot_id)
    if request.method == 'POST':
        slot.label = request.POST.get('label', slot.label).strip() or slot.label
        slot.start_time = request.POST.get('start_time', slot.start_time).strip() or slot.start_time
        slot.end_time = request.POST.get('end_time', slot.end_time).strip() or slot.end_time
        slot.order = int(request.POST.get('order', slot.order) or 0)
        slot.is_active = request.POST.get('is_active') == 'on'
        slot.save()
        messages.success(request, f'Time slot "{slot.label}" updated.')
        return redirect('super_admin_service_time_slots')

    return render(request, 'superadmin/service_time_slot_form.html', {'mode': 'edit', 'slot': slot})


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_service_time_slot_toggle(request, slot_id):
    """Enable or disable a service time slot."""
    slot = get_object_or_404(ServiceTimeSlot, pk=slot_id)
    slot.is_active = not slot.is_active
    slot.save()
    state = 'enabled' if slot.is_active else 'disabled'
    messages.success(request, f'Time slot "{slot.label}" {state}.')
    return redirect('super_admin_service_time_slots')


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_service_time_slot_delete(request, slot_id):
    """Delete a service time slot."""
    slot = get_object_or_404(ServiceTimeSlot, pk=slot_id)
    label = slot.label
    slot.delete()
    messages.success(request, f'Time slot "{label}" deleted.')
    return redirect('super_admin_service_time_slots')


# Delivery Logistics
@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_delivery_partners(request):
    """Delivery partner roster, vehicle info, and verification."""
    q = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()

    partners_qs = DeliveryPartnerProfile.objects.select_related('user', 'user__user_profile').order_by('-created_at')
    if q:
        partners_qs = partners_qs.filter(
            Q(user__username__icontains=q) |
            Q(user__first_name__icontains=q) |
            Q(user__last_name__icontains=q) |
            Q(vehicle_number__icontains=q) |
            Q(phone_number__icontains=q)
        )
    if status_filter == 'verified':
        partners_qs = partners_qs.filter(is_verified=True, user__is_active=True)
    elif status_filter == 'pending':
        partners_qs = partners_qs.filter(is_verified=False)
    elif status_filter == 'suspended':
        partners_qs = partners_qs.filter(user__is_active=False)

    partners = Paginator(partners_qs, 10).get_page(request.GET.get('page'))
    return render(request, 'superadmin/delivery_partners.html', {
        'partners': partners,
        'q': q,
        'status_filter': status_filter
    })


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_delivery_partner_verify(request, partner_id):
    """Toggle verification status of a delivery partner."""
    partner = get_object_or_404(DeliveryPartnerProfile, pk=partner_id)
    if request.method == 'POST':
        partner.is_verified = not partner.is_verified
        partner.save(update_fields=['is_verified'])
        state = 'verified' if partner.is_verified else 'marked pending verification'
        messages.success(request, f'Delivery partner "{partner.user.get_full_name() or partner.user.username}" {state}.')
    return redirect('super_admin_delivery_partners')


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_delivery_partner_toggle(request, partner_id):
    """Activate or suspend a delivery partner user account."""
    partner = get_object_or_404(DeliveryPartnerProfile.objects.select_related('user'), pk=partner_id)
    if request.method == 'POST':
        partner.user.is_active = not partner.user.is_active
        partner.user.save(update_fields=['is_active'])
        state = 'activated' if partner.user.is_active else 'suspended'
        messages.success(request, f'Delivery partner "{partner.user.get_full_name() or partner.user.username}" {state}.')
    return redirect('super_admin_delivery_partners')


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_delivery_assignments(request):
    """Dispatch packed orders to available delivery partners."""
    packed_orders_qs = ProductOrder.objects.filter(order_status='PACKED').select_related('customer', 'delivery_partner').order_by('-created_at')
    packed_orders = Paginator(packed_orders_qs, 10).get_page(request.GET.get('page'))
    available_riders = DeliveryPartnerProfile.objects.select_related('user').filter(user__is_active=True, is_verified=True)

    return render(request, 'superadmin/delivery_assignments.html', {
        'orders': packed_orders,
        'riders': available_riders
    })


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_delivery_assign(request, order_id):
    """Assign a delivery partner to an order."""
    order = get_object_or_404(ProductOrder, pk=order_id)
    if request.method == 'POST':
        rider_id = request.POST.get('rider_id')
        rider = get_object_or_404(CustomUser, pk=rider_id)
        order.delivery_partner = rider
        order.delivery_assignment_status = 'PENDING'
        order.save()
        messages.success(request, f"Order #{order.order_number} assigned to delivery partner {rider.get_full_name() or rider.username}.")
    return redirect('super_admin_delivery_assignments')


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_delivery_tracking(request):
    """Live tracking view for active deliveries."""
    active_deliveries = ProductOrder.objects.filter(
        order_status__in=['PACKED', 'SHIPPED', 'OUT_FOR_DELIVERY', 'DELIVERED']
    ).select_related('customer', 'delivery_partner').order_by('-updated_at')

    return render(request, 'superadmin/delivery_tracking.html', {'deliveries': active_deliveries})


# Payments & Reports
@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_payments(request):
    """Transaction ledger for completed orders and service bookings."""
    q = request.GET.get('q', '').strip()
    method = request.GET.get('method', '').strip()

    paid_orders = ProductOrder.objects.filter(payment_status__iexact='paid').order_by('-created_at')
    paid_services = ServiceBooking.objects.filter(payment_status__iexact='paid').select_related('customer').order_by('-created_at')

    if q:
        paid_orders = paid_orders.filter(Q(order_number__icontains=q) | Q(customer_name__icontains=q))
        paid_services = paid_services.filter(Q(package_name__icontains=q) | Q(customer__username__icontains=q) | Q(customer__first_name__icontains=q))

    if method == 'COD':
        paid_orders = paid_orders.filter(payment_method__iexact='COD')
        paid_services = paid_services.filter(payment_method__iexact='COD')
    elif method == 'ONLINE':
        paid_orders = paid_orders.exclude(payment_method__iexact='COD')
        paid_services = paid_services.exclude(payment_method__iexact='COD')

    return render(request, 'superadmin/payments.html', {
        'paid_orders': paid_orders[:25],
        'paid_services': paid_services[:25],
        'q': q,
        'method': method
    })


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_commissions(request):
    """Platform commission rate configuration backed by GlobalSettings."""
    settings_obj, _ = GlobalSettings.objects.get_or_create(pk=1)
    if request.method == 'POST':
        try:
            settings_obj.qs_commission_percent = Decimal(request.POST.get('qs_commission_percent', settings_obj.qs_commission_percent) or 0)
            settings_obj.platform_commission_percent = Decimal(request.POST.get('platform_commission_percent', settings_obj.platform_commission_percent) or 0)
            settings_obj.platform_flat_fee = Decimal(request.POST.get('platform_flat_fee', settings_obj.platform_flat_fee) or 0)
            settings_obj.cgst_percent = Decimal(request.POST.get('cgst_percent', settings_obj.cgst_percent) or 0)
            settings_obj.sgst_percent = Decimal(request.POST.get('sgst_percent', settings_obj.sgst_percent) or 0)
            settings_obj.save()
            messages.success(request, 'Platform commission & fee rules saved successfully.')
        except Exception:
            messages.error(request, 'Invalid numeric value in commission settings.')
        return redirect('super_admin_commissions')

    return render(request, 'superadmin/commissions.html', {'settings_obj': settings_obj})


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_payouts(request):
    """Provider and delivery rider settlement requests."""
    q = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()
    method_filter = request.GET.get('method', '').strip()

    payouts_qs = PayoutRequest.objects.select_related('vendor', 'vendor__vendor_profile').order_by('-requested_at')
    if q:
        payouts_qs = payouts_qs.filter(
            Q(vendor__username__icontains=q) |
            Q(bank_reference_number__icontains=q) |
            Q(account_number__icontains=q) |
            Q(upi_id__icontains=q)
        )
    if status_filter:
        payouts_qs = payouts_qs.filter(status=status_filter)
    if method_filter:
        payouts_qs = payouts_qs.filter(payout_method=method_filter)

    total_paid_out = PayoutRequest.objects.filter(status__in=['completed', 'approved']).aggregate(s=Sum('amount'))['s'] or Decimal('0.00')
    pending_qs = PayoutRequest.objects.filter(status='pending')
    pending_count = pending_qs.count()
    pending_amount = pending_qs.aggregate(s=Sum('amount'))['s'] or Decimal('0.00')
    rejected_count = PayoutRequest.objects.filter(status='rejected').count()

    delivery_payouts = DeliveryPayout.objects.select_related('delivery_partner', 'order').order_by('-created_at')[:30]
    delivery_paid_total = DeliveryPayout.objects.filter(status='PAID').aggregate(s=Sum('amount'))['s'] or Decimal('0.00')

    payouts = Paginator(payouts_qs, 10).get_page(request.GET.get('page'))
    return render(request, 'superadmin/payouts.html', {
        'payouts': payouts,
        'delivery_payouts': delivery_payouts,
        'total_paid_out': total_paid_out,
        'pending_count': pending_count,
        'pending_amount': pending_amount,
        'rejected_count': rejected_count,
        'delivery_paid_total': delivery_paid_total,
        'q': q,
        'status_filter': status_filter,
        'method_filter': method_filter,
    })


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_payout_action(request, payout_id, action):
    payout = get_object_or_404(PayoutRequest, pk=payout_id)
    if request.method == 'POST':
        if action == 'approve':
            payout.status = 'completed'
            payout.bank_reference_number = request.POST.get('bank_reference_number', '').strip() or payout.bank_reference_number
            payout.admin_remarks = request.POST.get('admin_remarks', '').strip() or payout.admin_remarks
            payout.processed_at = timezone.now()
            payout.processed_by = request.user
            messages.success(request, f"Payout #PAY-{payout.id} marked as paid & settled.")
        elif action == 'reject':
            payout.status = 'rejected'
            payout.admin_remarks = request.POST.get('admin_remarks', '').strip() or payout.admin_remarks
            payout.processed_at = timezone.now()
            payout.processed_by = request.user
            messages.info(request, f"Payout #PAY-{payout.id} rejected.")
        payout.save()
    return redirect('super_admin_payouts')


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_reports(request):
    """Business summary reports for orders, services, and revenue with CSV export."""
    start_date = request.GET.get('start_date', '').strip()
    end_date = request.GET.get('end_date', '').strip()

    orders_qs = ProductOrder.objects.all()
    bookings_qs = ServiceBooking.objects.all()

    if start_date:
        orders_qs = orders_qs.filter(created_at__date__gte=start_date)
        bookings_qs = bookings_qs.filter(created_at__date__gte=start_date)
    if end_date:
        orders_qs = orders_qs.filter(created_at__date__lte=end_date)
        bookings_qs = bookings_qs.filter(created_at__date__lte=end_date)

    ecom_total = orders_qs.filter(payment_status__iexact='paid').aggregate(sum=Sum('total_amount'))['sum'] or Decimal('0.00')
    services_total = bookings_qs.filter(payment_status__iexact='paid').aggregate(sum=Sum('total_amount'))['sum'] or Decimal('0.00')
    grand_total = ecom_total + services_total

    orders_count = orders_qs.count()
    delivered_count = orders_qs.filter(order_status='DELIVERED').count()
    bookings_count = bookings_qs.count()
    completed_bookings = bookings_qs.filter(status='completed').count()

    if request.GET.get('export') == 'csv':
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="elecmart_financial_report.csv"'
        writer = csv.writer(response)
        writer.writerow(['Type', 'Reference', 'Customer', 'Status', 'Payment Status', 'Amount (INR)', 'Date'])
        for o in orders_qs.order_by('-created_at'):
            writer.writerow(['E-Commerce Order', o.order_number, o.customer_name, o.order_status, o.payment_status, o.total_amount, o.created_at.strftime('%Y-%m-%d %H:%M')])
        for b in bookings_qs.select_related('customer').order_by('-created_at'):
            writer.writerow(['Home Service Booking', b.booking_number, b.customer.get_full_name() or b.customer.username, b.status, b.payment_status, b.total_amount, b.created_at.strftime('%Y-%m-%d %H:%M')])
        return response

    return render(request, 'superadmin/reports.html', {
        'ecom_total': ecom_total,
        'services_total': services_total,
        'grand_total': grand_total,
        'orders_count': orders_count,
        'delivered_count': delivered_count,
        'bookings_count': bookings_count,
        'completed_bookings': completed_bookings,
        'start_date': start_date,
        'end_date': end_date,
    })
