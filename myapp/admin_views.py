from pathlib import Path
from django.conf import settings
from django.utils.http import url_has_allowed_host_and_scheme
import csv
import json
import secrets
from decimal import Decimal
from django.shortcuts import redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import user_passes_test
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Sum, Count, Max, Q
from django.utils import timezone
from django.http import HttpResponse, HttpResponseRedirect
from django.urls import reverse

from .models import (
    CustomUser, CustomerAddress, UserProfile, GlobalSettings,
    ProductCategory, ProductSubCategory, Product, ProductImage, ProductOrder, Coupon, ReturnRequest,
    Category, Location, QuickService, QuickServiceImage, ServiceBooking, ServiceTimeSlot,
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
    from datetime import datetime, timedelta
    import calendar
    from .models import OrderItem

    now_date = timezone.now().date()
    week_ago = now_date - timedelta(days=6)
    month_start = now_date.replace(day=1)

    def _parse_iso_date(val):
        try:
            return datetime.strptime(val, '%Y-%m-%d').date() if val else None
        except ValueError:
            return None

    def _range_metrics(d_start, d_end):
        o_qs = ProductOrder.objects.filter(created_at__date__gte=d_start, created_at__date__lte=d_end)
        b_qs = ServiceBooking.objects.filter(created_at__date__gte=d_start, created_at__date__lte=d_end)
        rev_o = o_qs.filter(payment_status__iexact='PAID').aggregate(s=Sum('total_amount'))['s'] or Decimal('0.00')
        rev_b = b_qs.filter(payment_status__iexact='PAID').aggregate(s=Sum('total_amount'))['s'] or Decimal('0.00')
        return float(rev_o + rev_b), o_qs.count(), b_qs.count()

    start_dt = _parse_iso_date(request.GET.get('start_date', '').strip())
    end_dt = _parse_iso_date(request.GET.get('end_date', '').strip())
    if start_dt and not end_dt:
        end_dt = now_date
    elif end_dt and not start_dt:
        start_dt = end_dt - timedelta(days=6)
    if start_dt and end_dt and start_dt > end_dt:
        start_dt, end_dt = end_dt, start_dt

    total_customers = CustomUser.objects.filter(role__in=['CUSTOMER', 'USER'], is_superuser=False, is_staff=False).count()
    new_customers_month = CustomUser.objects.filter(
        role__in=['CUSTOMER', 'USER'], is_superuser=False, is_staff=False, date_joined__date__gte=month_start
    ).count()
    total_orders = ProductOrder.objects.count()
    orders_this_week = ProductOrder.objects.filter(created_at__date__gte=week_ago).count()
    total_service_bookings = ServiceBooking.objects.count()
    bookings_this_week = ServiceBooking.objects.filter(created_at__date__gte=week_ago).count()

    ecom_revenue = ProductOrder.objects.filter(payment_status__iexact='PAID').aggregate(sum=Sum('total_amount'))['sum'] or Decimal('0.00')
    services_revenue = ServiceBooking.objects.filter(payment_status__iexact='PAID').aggregate(sum=Sum('total_amount'))['sum'] or Decimal('0.00')
    total_revenue = ecom_revenue + services_revenue
    month_ecom_rev = ProductOrder.objects.filter(payment_status__iexact='PAID', created_at__date__gte=month_start).aggregate(sum=Sum('total_amount'))['sum'] or Decimal('0.00')
    month_svc_rev = ServiceBooking.objects.filter(payment_status__iexact='PAID', created_at__date__gte=month_start).aggregate(sum=Sum('total_amount'))['sum'] or Decimal('0.00')
    revenue_this_month = float(month_ecom_rev + month_svc_rev)

    total_providers = CustomUser.objects.filter(role__in=['SERVICE_PROVIDER', 'VENDOR'], is_active=True).count()
    online_providers = CustomUser.objects.filter(role__in=['SERVICE_PROVIDER', 'VENDOR'], is_active=True, vendor_profile__is_online=True).count()
    total_riders = DeliveryPartnerProfile.objects.count()
    pending_orders_count = ProductOrder.objects.filter(order_status='PENDING').count()
    packed_orders_count = ProductOrder.objects.filter(order_status='PACKED').count()
    unassigned_bookings_count = ServiceBooking.objects.filter(status='pending').count()

    # Last 6 calendar months trend
    monthly_trend = []
    cur_y, cur_m = now_date.year, now_date.month
    month_pairs = []
    for _ in range(6):
        month_pairs.append((cur_y, cur_m))
        cur_m -= 1
        if cur_m == 0:
            cur_m = 12
            cur_y -= 1
    month_pairs.reverse()
    for yr, mo in month_pairs:
        m_first = now_date.replace(year=yr, month=mo, day=1)
        m_last = now_date.replace(year=yr, month=mo, day=calendar.monthrange(yr, mo)[1])
        m_rev, m_orders, m_bookings = _range_metrics(m_first, m_last)
        monthly_trend.append({
            'label': calendar.month_abbr[mo],
            'revenue': m_rev,
            'orders': m_orders,
            'bookings': m_bookings,
        })

    # Last 7 days daily volume + revenue
    weekly_volume = []
    for offset in range(6, -1, -1):
        d = now_date - timedelta(days=offset)
        d_rev, d_orders, d_bookings = _range_metrics(d, d)
        weekly_volume.append({
            'label': d.strftime('%a'),
            'date': d.strftime('%Y-%m-%d'),
            'revenue': d_rev,
            'orders': d_orders,
            'bookings': d_bookings,
        })

    # Optional custom date-to-date trend (daily for <= 45 days, monthly for wider ranges)
    custom_trend = []
    if start_dt and end_dt:
        span_days = (end_dt - start_dt).days + 1
        if span_days <= 45:
            for offset in range(span_days):
                d = start_dt + timedelta(days=offset)
                c_rev, c_orders, c_bookings = _range_metrics(d, d)
                custom_trend.append({
                    'label': d.strftime('%d %b'),
                    'date': d.strftime('%Y-%m-%d'),
                    'revenue': c_rev,
                    'orders': c_orders,
                    'bookings': c_bookings,
                })
        else:
            yr, mo = start_dt.year, start_dt.month
            while (yr, mo) <= (end_dt.year, end_dt.month) and len(custom_trend) < 36:
                m_first = max(start_dt, now_date.replace(year=yr, month=mo, day=1))
                m_last = min(end_dt, now_date.replace(year=yr, month=mo, day=calendar.monthrange(yr, mo)[1]))
                c_rev, c_orders, c_bookings = _range_metrics(m_first, m_last)
                custom_trend.append({
                    'label': f"{calendar.month_abbr[mo]} {str(yr)[2:]}",
                    'date': m_first.strftime('%Y-%m-%d'),
                    'revenue': c_rev,
                    'orders': c_orders,
                    'bookings': c_bookings,
                })
                mo += 1
                if mo > 12:
                    mo = 1
                    yr += 1

    # Category-wise sales & booking volume across product categories and service categories
    cat_totals = {}
    for row in OrderItem.objects.filter(product__category__isnull=False).values('product__category__name').annotate(cnt=Count('id')):
        cname = row['product__category__name']
        cat_totals[cname] = cat_totals.get(cname, 0) + int(row['cnt'] or 0)
    for row in ServiceBooking.objects.filter(quick_service__category__isnull=False).values('quick_service__category__name').annotate(cnt=Count('id')):
        cname = row['quick_service__category__name']
        cat_totals[cname] = cat_totals.get(cname, 0) + int(row['cnt'] or 0)
    total_cat_events = sum(cat_totals.values()) or 1
    category_volume = [
        {
            'name': k,
            'count': v,
            'percent': round((v / total_cat_events) * 100),
        }
        for k, v in sorted(cat_totals.items(), key=lambda x: (-x[1], x[0]))[:6]
    ]

    completed_bookings = ServiceBooking.objects.filter(status='completed').count()
    in_progress_bookings = ServiceBooking.objects.filter(status__in=['heading', 'in_progress']).count()
    assigned_bookings = ServiceBooking.objects.filter(status__in=['assigned', 'accepted']).count()
    fulfillment_rate = round((completed_bookings / total_service_bookings) * 100) if total_service_bookings > 0 else 0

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
        'ecom_revenue': float(ecom_revenue),
        'services_revenue': float(services_revenue),
        'kpi_trends': {
            'customers_month': new_customers_month,
            'orders_week': orders_this_week,
            'bookings_week': bookings_this_week,
            'revenue_month': revenue_this_month,
        },
        'monthly_trend': monthly_trend,
        'weekly_volume': weekly_volume,
        'custom_trend': custom_trend,
        'start_date': start_dt.strftime('%Y-%m-%d') if start_dt else '',
        'end_date': end_dt.strftime('%Y-%m-%d') if end_dt else '',
        'category_volume': category_volume,
        'service_fulfillment': {
            'rate': fulfillment_rate,
            'completed': completed_bookings,
            'in_progress': in_progress_bookings,
            'assigned': assigned_bookings,
            'active_providers': total_providers,
            'online_providers': online_providers,
        },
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
    """Customer directory with KPI summaries, status/search filters, and CSV export."""
    import csv

    q = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()

    base_qs = CustomUser.objects.filter(
        role__in=['CUSTOMER', 'USER'], is_superuser=False, is_staff=False
    ).select_related('user_profile').annotate(
        orders_count=Count('product_orders', distinct=True),
        bookings_count=Count('customer_bookings', distinct=True),
    )

    customer_summary = {
        'all': base_qs.count(),
        'active': base_qs.filter(is_active=True).count(),
        'blocked': base_qs.filter(is_active=False).count(),
    }

    customers_qs = base_qs.order_by('-date_joined')

    if q:
        customers_qs = customers_qs.filter(
            Q(username__icontains=q) |
            Q(email__icontains=q) |
            Q(first_name__icontains=q) |
            Q(last_name__icontains=q) |
            Q(user_profile__phone_number__icontains=q) |
            Q(user_profile__city__icontains=q) |
            Q(user_profile__state__icontains=q)
        )

    if status_filter == 'active':
        customers_qs = customers_qs.filter(is_active=True)
    elif status_filter == 'blocked':
        customers_qs = customers_qs.filter(is_active=False)

    if request.GET.get('export') == 'csv':
        resp = HttpResponse(content_type='text/csv')
        resp['Content-Disposition'] = 'attachment; filename="customers_export.csv"'
        writer = csv.writer(resp)
        writer.writerow(['Customer ID', 'Name', 'Email', 'Phone', 'City', 'State', 'Status', 'Orders', 'Bookings', 'Joined'])
        for cust in customers_qs:
            prof = getattr(cust, 'user_profile', None)
            writer.writerow([
                f'CUST-{cust.id:03d}',
                cust.get_full_name() or cust.username,
                cust.email or '',
                getattr(prof, 'phone_number', '') or '',
                getattr(prof, 'city', '') or '',
                getattr(prof, 'state', '') or '',
                'Active' if cust.is_active else 'Blocked',
                getattr(cust, 'orders_count', 0),
                getattr(cust, 'bookings_count', 0),
                cust.date_joined.strftime('%Y-%m-%d %H:%M') if cust.date_joined else '',
            ])
        return resp

    paginator = Paginator(customers_qs, 10)
    page_number = request.GET.get('page')
    customers = paginator.get_page(page_number)

    return render(request, 'superadmin/customers.html', {
        'customers': customers,
        'q': q,
        'status_filter': status_filter,
        'customer_summary': customer_summary,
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


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_customer_edit(request, user_id):
    """View or update customer profile fields."""
    customer = get_object_or_404(
        CustomUser.objects.select_related('user_profile'),
        pk=user_id,
        role__in=['CUSTOMER', 'USER'],
        is_superuser=False,
        is_staff=False,
    )
    if request.method == 'POST':
        first_name = (request.POST.get('first_name') or '').strip()
        last_name = (request.POST.get('last_name') or '').strip()
        email = (request.POST.get('email') or '').strip()
        phone = (request.POST.get('phone') or '').strip()
        city = (request.POST.get('city') or '').strip()
        state = (request.POST.get('state') or '').strip()

        if first_name:
            customer.first_name = first_name
        customer.last_name = last_name
        customer.email = email
        customer.is_active = request.POST.get('is_active') == 'on'
        customer.save()

        profile, _ = UserProfile.objects.get_or_create(user=customer)
        profile.phone_number = phone
        profile.city = city
        profile.state = state
        profile.save()

        messages.success(request, f'Customer "{customer.get_full_name() or customer.username}" updated.')
        return redirect('super_admin_customers')

    return render(request, 'superadmin/customer_form.html', {'mode': 'edit', 'customer': customer})


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_customer_delete(request, user_id):
    """Safely delete a customer account without existing orders or bookings."""
    customer = get_object_or_404(
        CustomUser,
        pk=user_id,
        role__in=['CUSTOMER', 'USER'],
        is_superuser=False,
        is_staff=False,
    )
    if request.method == 'POST':
        display_name = customer.get_full_name() or customer.username
        if ProductOrder.objects.filter(customer=customer).exists() or ServiceBooking.objects.filter(customer=customer).exists():
            messages.error(
                request,
                f'Cannot delete "{display_name}": customer has existing orders or service bookings. Use Disable instead to preserve history.',
            )
            return redirect('super_admin_customers')
        customer.delete()
        messages.success(request, f'Customer "{display_name}" deleted.')
    return redirect('super_admin_customers')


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
    prod_count = Product.objects.filter(Q(category=cat) | Q(subcategory__category=cat)).distinct().count()
    if prod_count > 0:
        messages.error(
            request,
            f'Cannot delete category "{cat.name}": {prod_count} product{"s" if prod_count != 1 else ""} exist in this category. Remove or reassign them first.',
        )
        return redirect('super_admin_ecom_categories')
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
    prod_count = Product.objects.filter(subcategory=sub).count()
    if prod_count > 0:
        messages.error(
            request,
            f'Cannot delete subcategory "{sub.name}": {prod_count} product{"s" if prod_count != 1 else ""} exist in this subcategory. Remove or reassign them first.',
        )
        return redirect('super_admin_ecom_categories')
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
    status_filter = request.GET.get('status', '').strip()

    products_qs = (
        Product.objects.select_related('category', 'subcategory', 'seller', 'seller__seller_profile')
        .prefetch_related('gallery_images')
        .order_by('-created_at')
    )

    if q:
        products_qs = products_qs.filter(
            Q(title__icontains=q) |
            Q(sku__icontains=q) |
            Q(brand__icontains=q) |
            Q(seller__seller_profile__store_name__icontains=q)
        )
    if cat_id:
        products_qs = products_qs.filter(category_id=cat_id)
    seller_filter = request.GET.get('seller', '').strip()
    if seller_filter == 'platform':
        products_qs = products_qs.filter(seller__isnull=True)
    elif seller_filter.isdigit():
        products_qs = products_qs.filter(seller_id=int(seller_filter))

    if stock_status == 'out':
        products_qs = products_qs.filter(stock_quantity__lte=0)
    elif stock_status == 'low':
        products_qs = products_qs.filter(stock_quantity__gt=0, stock_quantity__lte=10)
    elif stock_status == 'in_stock':
        products_qs = products_qs.filter(stock_quantity__gt=10)

    if status_filter in ('active', 'pending_approval', 'rejected', 'draft', 'out_of_stock'):
        products_qs = products_qs.filter(status=status_filter)

    inventory_summary = Product.objects.aggregate(
        total=Count('id'),
        active=Count('id', filter=Q(status='active')),
        pending_approval=Count('id', filter=Q(approval_status='pending')),
        rejected=Count('id', filter=Q(approval_status='rejected')),
        draft=Count('id', filter=Q(status='draft')),
        in_stock=Count('id', filter=Q(stock_quantity__gt=10)),
        low_stock=Count('id', filter=Q(stock_quantity__gt=0, stock_quantity__lte=10)),
        out_of_stock=Count('id', filter=Q(stock_quantity__lte=0)),
    )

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
        'status_filter': status_filter,
        'total_count': products_qs.count(),
        'inventory_summary': inventory_summary,
    })


def _generate_product_sku(title: str, brand: str, category=None) -> str:
    from .seller_services import generate_product_sku
    return generate_product_sku(title, brand, category)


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
        brand = (request.POST.get('brand') or '').strip() or 'Elec Mart'
        category = get_object_or_404(ProductCategory, pk=cat_id) if cat_id else None
        subcategory = get_object_or_404(ProductSubCategory, pk=sub_id) if sub_id else None
        sku = (request.POST.get('sku') or '').strip().upper() or _generate_product_sku(title, brand, category)
        unit = request.POST.get('unit', '1 Unit').strip() or '1 Unit'
        description = request.POST.get('description', '').strip()
        image_url = (request.POST.get('image_url') or '').strip() or None
        is_featured = request.POST.get('is_featured') in ('on', 'true', '1')
        raw_status = (request.POST.get('status') or '').strip()
        if raw_status in ('active', 'draft', 'out_of_stock'):
            status = raw_status
        else:
            status = 'active' if request.POST.get('is_available') == 'on' else 'draft'
        image = request.FILES.get('main_image') or request.FILES.get('image')

        raw_seller = (request.POST.get('seller_id') or request.POST.get('seller') or '').strip()
        seller_obj = CustomUser.objects.filter(pk=int(raw_seller), role='SELLER').first() if raw_seller.isdigit() else None

        prod = Product.objects.create(
            seller=seller_obj,
            title=title, category=category, subcategory=subcategory,
            sale_price=sale_price, mrp_price=mrp_price,
            stock_quantity=stock_quantity, sku=sku, brand=brand, unit=unit,
            description=description, status=status, approval_status='approved', is_featured=is_featured,
            image=image, image_url=image_url,
        )
        for idx, gal_file in enumerate(request.FILES.getlist('gallery_images')):
            ProductImage.objects.create(product=prod, image=gal_file, order=idx)
        messages.success(request, f'Product "{prod.title}" added to inventory.')
        return redirect('super_admin_ecom_products')

    return render(request, 'superadmin/ecom_product_form.html', {
        'mode': 'create',
        'categories': categories,
        'subcategories': subcategories
    })


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_ecom_product_edit(request, product_id):
    prod = get_object_or_404(Product.objects.prefetch_related('gallery_images'), pk=product_id)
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
        prod.sku = (request.POST.get('sku') or '').strip().upper() or prod.sku
        if 'brand' in request.POST:
            prod.brand = (request.POST.get('brand') or '').strip() or 'Elec Mart'
        else:
            prod.brand = prod.brand or 'Elec Mart'
        prod.unit = request.POST.get('unit', prod.unit).strip() or '1 Unit'
        prod.description = request.POST.get('description', prod.description).strip()
        if 'image_url' in request.POST:
            prod.image_url = (request.POST.get('image_url') or '').strip() or None
        if 'is_featured' in request.POST or 'status' in request.POST:
            prod.is_featured = request.POST.get('is_featured') in ('on', 'true', '1')
        if 'seller_id' in request.POST or 'seller' in request.POST:
            raw_seller = (request.POST.get('seller_id') or request.POST.get('seller') or '').strip()
            prod.seller = CustomUser.objects.filter(pk=int(raw_seller), role='SELLER').first() if raw_seller.isdigit() else None
        raw_status = (request.POST.get('status') or '').strip()
        if raw_status in ('active', 'draft', 'out_of_stock'):
            prod.status = raw_status
            prod.approval_status = 'approved'
        elif raw_status in ('pending_approval', 'rejected'):
            prod.status = raw_status
            prod.approval_status = 'pending' if raw_status == 'pending_approval' else 'rejected'
        else:
            prod.status = 'active' if request.POST.get('is_available') == 'on' else ('out_of_stock' if prod.status == 'out_of_stock' else 'draft')
        if request.POST.get('remove_main_image') in ('1', 'true', 'on') and not request.FILES.get('main_image'):
            prod.image = None
        new_main = request.FILES.get('main_image') or request.FILES.get('image')
        if new_main:
            prod.image = new_main
        prod.save()

        remove_ids = [x for x in request.POST.getlist('remove_gallery_ids') if str(x).isdigit()]
        if remove_ids:
            prod.gallery_images.filter(id__in=remove_ids).delete()
        next_order = (prod.gallery_images.aggregate(mx=Max('order')).get('mx') or 0) + 1
        for offset, gal_file in enumerate(request.FILES.getlist('gallery_images')):
            ProductImage.objects.create(product=prod, image=gal_file, order=next_order + offset)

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
    from datetime import timedelta

    status_filter = request.GET.get('status', '').strip()
    q = request.GET.get('q', '').strip()
    method_filter = request.GET.get('method', '').strip().upper()
    date_range = request.GET.get('date_range', '').strip().lower()
    start_date = request.GET.get('start_date', '').strip()
    end_date = request.GET.get('end_date', '').strip()

    all_orders = ProductOrder.objects.all()
    order_summary = {
        'all': all_orders.count(),
        'pending': all_orders.filter(order_status='PENDING').count(),
        'packed': all_orders.filter(order_status='PACKED').count(),
        'assigned': all_orders.filter(order_status='ASSIGNED').count(),
        'out_for_delivery': all_orders.filter(order_status__in=['PICKED_UP', 'OUT_FOR_DELIVERY']).count(),
        'delivered': all_orders.filter(order_status='DELIVERED').count(),
        'cancelled': all_orders.filter(order_status='CANCELLED').count(),
    }

    orders_qs = (
        ProductOrder.objects.select_related(
            'customer',
            'customer__user_profile',
            'delivery_partner',
            'delivery_partner__delivery_profile',
        )
        .prefetch_related('items__product__gallery_images')
        .order_by('-created_at')
    )

    if status_filter:
        if status_filter == 'OUT_FOR_DELIVERY':
            orders_qs = orders_qs.filter(order_status__in=['PICKED_UP', 'OUT_FOR_DELIVERY'])
        else:
            orders_qs = orders_qs.filter(order_status=status_filter)
    if method_filter in ('COD', 'ONLINE', 'WALLET'):
        orders_qs = orders_qs.filter(payment_method=method_filter)
    if q:
        orders_qs = orders_qs.filter(
            Q(order_number__icontains=q)
            | Q(customer_name__icontains=q)
            | Q(customer_phone__icontains=q)
            | Q(delivery_city__icontains=q)
            | Q(delivery_address_text__icontains=q)
        )

    today = timezone.now().date()
    if date_range == 'today':
        orders_qs = orders_qs.filter(created_at__date=today)
    elif date_range == 'yesterday':
        orders_qs = orders_qs.filter(created_at__date=today - timedelta(days=1))
    elif date_range == 'last_7':
        orders_qs = orders_qs.filter(created_at__date__gte=today - timedelta(days=6))
    elif date_range == 'custom':
        if start_date:
            orders_qs = orders_qs.filter(created_at__date__gte=start_date)
        if end_date:
            orders_qs = orders_qs.filter(created_at__date__lte=end_date)

    if request.GET.get('export') == 'csv':
        resp = HttpResponse(content_type='text/csv')
        resp['Content-Disposition'] = 'attachment; filename="orders_export.csv"'
        writer = csv.writer(resp)
        writer.writerow(['Order ID', 'Date', 'Customer', 'Phone', 'City', 'Amount', 'Payment Method', 'Payment Status', 'Order Status', 'Delivery Partner'])
        for o in orders_qs:
            dp_name = (o.delivery_partner.get_full_name() or o.delivery_partner.username) if o.delivery_partner else 'Unassigned'
            writer.writerow([
                o.order_number,
                o.created_at.strftime('%Y-%m-%d %H:%M'),
                o.customer_name,
                o.customer_phone,
                o.delivery_city,
                f'{o.total_amount:.2f}',
                o.payment_method,
                o.payment_status,
                o.order_status,
                dp_name,
            ])
        return resp

    available_riders = DeliveryPartnerProfile.objects.select_related('user', 'user__user_profile').filter(user__is_active=True, is_verified=True)
    paginator = Paginator(orders_qs, 10)
    page_number = request.GET.get('page')
    orders = paginator.get_page(page_number)

    return render(request, 'superadmin/ecom_orders.html', {
        'orders': orders,
        'status_filter': status_filter,
        'q': q,
        'total_count': orders_qs.count(),
        'order_summary': order_summary,
        'available_riders': available_riders,
    })


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_ecom_order_detail(request, order_id):
    """Order detail view with packaging and rider assignment."""
    order = get_object_or_404(
        ProductOrder.objects.select_related(
            'customer',
            'customer__user_profile',
            'delivery_partner',
            'delivery_partner__delivery_profile',
        ),
        pk=order_id,
    )
    items = order.items.select_related('product').prefetch_related('product__gallery_images')
    available_riders = DeliveryPartnerProfile.objects.select_related('user', 'user__user_profile').filter(user__is_active=True, is_verified=True)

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
    order.sub_orders.filter(status__in=('PENDING', 'CONFIRMED')).update(status='PACKED', packed_at=order.packed_at)
    messages.success(request, f"Order #{order.order_number} marked as PACKED.")
    return redirect('super_admin_ecom_order_detail', order_id=order.id)


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_ecom_order_cancel(request, order_id):
    """Cancel an order, restore item stock, release rider, and refund paid orders to wallet."""
    from .customer_services import credit_customer_wallet, notify_customer
    order = get_object_or_404(ProductOrder.objects.select_related('customer'), pk=order_id)
    if request.method == 'POST':
        if order.order_status in ('PICKED_UP', 'OUT_FOR_DELIVERY', 'DELIVERED', 'RETURN_REQUESTED', 'RETURNED', 'CANCELLED'):
            messages.error(request, f"Order #{order.order_number} cannot be cancelled in '{order.order_status}' status.")
            return redirect('super_admin_ecom_order_detail', order_id=order.id)
        with transaction.atomic():
            for item in order.items.select_related('product'):
                if item.product:
                    item.product.stock_quantity += item.quantity
                    item.product.save(update_fields=['stock_quantity'])
            reason = (request.POST.get('reason') or 'Cancelled by Admin').strip() or 'Cancelled by Admin'
            order.order_status = 'CANCELLED'
            order.cancellation_reason = reason
            order.delivery_partner = None
            order.delivery_assignment_status = 'PENDING'
            refunded = False
            if (order.payment_status or '').upper() == 'PAID' and (order.total_amount or Decimal('0.00')) > Decimal('0.00'):
                credit_customer_wallet(
                    user=order.customer,
                    amount=order.total_amount,
                    source='order_refund',
                    reference_id=order.order_number,
                    order=order,
                    description=f"Refund for admin-cancelled order {order.order_number}",
                    txn_type='refund',
                    notify=False,
                )
                order.payment_status = 'REFUNDED'
                refunded = True
            order.save()
            order.sub_orders.exclude(status='CANCELLED').update(status='CANCELLED', cancelled_at=timezone.now())
        notify_customer(
            user=order.customer,
            title=f"Order Cancelled: {order.order_number}",
            message=(
                f"Order {order.order_number} was cancelled by Admin and ₹{order.total_amount:.2f} was refunded to your wallet."
                if refunded
                else f"Order {order.order_number} was cancelled by Admin ({reason})."
            ),
            notification_type='order',
            reference_id=order.order_number,
            data={'order_id': order.id, 'refunded': refunded},
        )
        msg = f"Order #{order.order_number} cancelled and stock restored." + (" Paid amount refunded to wallet." if refunded else "")
        messages.info(request, msg)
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
    status_filter = request.GET.get('status', '').strip().upper()
    q = request.GET.get('q', '').strip()

    all_rets = ReturnRequest.objects.all()
    return_summary = {
        'all': all_rets.count(),
        'requested': all_rets.filter(status='REQUESTED').count(),
        'approved': all_rets.filter(status__in=['APPROVED', 'PICKED_UP']).count(),
        'completed': all_rets.filter(status='REFUNDED').count(),
        'rejected': all_rets.filter(status='REJECTED').count(),
    }

    returns_qs = (
        ReturnRequest.objects.select_related('order', 'customer', 'customer__user_profile')
        .prefetch_related('order__items__product__gallery_images')
        .order_by('-created_at')
    )
    if status_filter:
        if status_filter == 'COMPLETED':
            returns_qs = returns_qs.filter(status='REFUNDED')
        elif status_filter == 'APPROVED':
            returns_qs = returns_qs.filter(status__in=['APPROVED', 'PICKED_UP'])
        else:
            returns_qs = returns_qs.filter(status=status_filter)
    if q:
        returns_qs = returns_qs.filter(
            Q(order__order_number__icontains=q)
            | Q(order__customer_name__icontains=q)
            | Q(customer__first_name__icontains=q)
            | Q(customer__last_name__icontains=q)
            | Q(customer__username__icontains=q)
            | Q(reason__icontains=q)
        )

    if request.GET.get('export') == 'csv':
        resp = HttpResponse(content_type='text/csv')
        resp['Content-Disposition'] = 'attachment; filename="returns_export.csv"'
        writer = csv.writer(resp)
        writer.writerow(['Return ID', 'Order Number', 'Customer', 'Phone', 'Refund Amount', 'Status', 'Reason', 'Admin Notes', 'Requested At'])
        for r in returns_qs:
            cust_name = (r.customer.get_full_name() or r.customer.username) if r.customer else r.order.customer_name
            writer.writerow([
                r.id,
                r.order.order_number,
                cust_name,
                r.order.customer_phone,
                f'{r.refund_amount:.2f}',
                r.status,
                r.reason,
                r.admin_notes or '',
                r.created_at.strftime('%Y-%m-%d %H:%M'),
            ])
        return resp

    returns_page = Paginator(returns_qs, 10).get_page(request.GET.get('page'))
    return render(request, 'superadmin/ecom_returns.html', {
        'returns': returns_page,
        'return_summary': return_summary,
        'status_filter': status_filter,
        'q': q,
    })


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_ecom_return_action(request, return_id, action):
    from .customer_services import credit_customer_wallet, notify_customer

    ret = get_object_or_404(ReturnRequest.objects.select_related('order', 'customer'), pk=return_id)
    notes = (request.POST.get('admin_notes') or request.POST.get('notes') or '').strip()

    if action == 'note':
        ret.admin_notes = notes
        ret.save(update_fields=['admin_notes', 'updated_at'])
        messages.success(request, f"Note saved for return request #{ret.id}.")
    elif action == 'approve':
        ret.status = 'APPROVED'
        ret.admin_notes = notes or ret.admin_notes or 'Return approved by admin. Pickup scheduled.'
        ret.save()
        notify_customer(
            ret.customer,
            f"Return Approved: {ret.order.order_number}",
            ret.admin_notes,
            notification_type='order',
            reference_id=ret.order.order_number,
            data={'order_id': ret.order_id, 'return_id': ret.id, 'status': 'APPROVED'},
        )
        messages.success(request, f"Return request #{ret.id} approved.")
    elif action == 'reject':
        with transaction.atomic():
            ret.status = 'REJECTED'
            ret.admin_notes = notes or ret.admin_notes or 'Return request declined by admin.'
            ret.save()
            if ret.order.order_status == 'RETURN_REQUESTED':
                ret.order.order_status = 'DELIVERED'
                ret.order.save(update_fields=['order_status', 'updated_at'])
        notify_customer(
            ret.customer,
            f"Return Update: {ret.order.order_number}",
            ret.admin_notes,
            notification_type='order',
            reference_id=ret.order.order_number,
            data={'order_id': ret.order_id, 'return_id': ret.id, 'status': 'REJECTED'},
        )
        messages.info(request, f"Return request #{ret.id} rejected.")
    elif action == 'refund':
        if ret.status != 'REFUNDED':
            with transaction.atomic():
                refund_amt = ret.refund_amount if ret.refund_amount and ret.refund_amount > 0 else ret.order.total_amount
                ret.refund_amount = refund_amt
                ret.status = 'REFUNDED'
                ret.admin_notes = notes or ret.admin_notes or 'Return approved & refund credited to customer wallet.'
                ret.save()
                ret.order.order_status = 'RETURNED'
                ret.order.payment_status = 'REFUNDED'
                ret.order.save(update_fields=['order_status', 'payment_status', 'updated_at'])
                if refund_amt and refund_amt > 0:
                    credit_customer_wallet(
                        user=ret.customer,
                        amount=refund_amt,
                        source='order_refund',
                        reference_id=ret.order.order_number,
                        order=ret.order,
                        description=f"Refund for returned order {ret.order.order_number}",
                        txn_type='refund',
                    )
            notify_customer(
                ret.customer,
                f"Refund Credited: {ret.order.order_number}",
                f"₹{refund_amt:.2f} credited to your wallet.",
                notification_type='order',
                reference_id=ret.order.order_number,
                data={'order_id': ret.order_id, 'return_id': ret.id, 'status': 'REFUNDED'},
            )
            messages.success(request, f"Return #{ret.id} approved & refunded (₹{refund_amt:.2f} credited to wallet).")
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
    svc_count = QuickService.objects.filter(category=cat).count()
    if svc_count > 0:
        messages.error(
            request,
            f'Cannot delete service category "{cat.name}": {svc_count} service{"s" if svc_count != 1 else ""} exist in this category. Remove or reassign them first.',
        )
        return redirect('super_admin_service_categories')
    name = cat.name
    cat.delete()
    messages.success(request, f'Service category "{name}" deleted.')
    return redirect('super_admin_service_categories')


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_service_catalog(request):
    """Services catalog and pricing management."""
    q = request.GET.get('q', '').strip()
    cat_id = request.GET.get('category', '').strip()
    status_filter = request.GET.get('status', '').strip().lower()

    all_svcs = QuickService.objects.all()
    catalog_summary = {
        'all': all_svcs.count(),
        'active': all_svcs.filter(status='active', approval_status='approved').count(),
        'pending_approval': all_svcs.filter(approval_status='pending').count(),
        'rejected': all_svcs.filter(approval_status='rejected').count(),
        'paused': all_svcs.filter(status='paused').count(),
        'draft': all_svcs.filter(status='draft').count(),
    }

    services_qs = (
        QuickService.objects.select_related('category', 'vendor', 'vendor__vendor_profile')
        .prefetch_related('gallery_images')
        .annotate(bookings_count=Count('bookings'))
        .order_by('-created_at', 'title')
    )
    if q:
        services_qs = services_qs.filter(
            Q(title__icontains=q)
            | Q(description__icontains=q)
            | Q(category__name__icontains=q)
            | Q(vendor__first_name__icontains=q)
            | Q(vendor__last_name__icontains=q)
        )
    if cat_id:
        services_qs = services_qs.filter(category_id=cat_id)
    if status_filter == 'pending_approval':
        services_qs = services_qs.filter(approval_status='pending')
    elif status_filter == 'rejected':
        services_qs = services_qs.filter(approval_status='rejected')
    elif status_filter in ('active', 'paused', 'draft'):
        services_qs = services_qs.filter(status=status_filter)

    if request.GET.get('export') == 'csv':
        resp = HttpResponse(content_type='text/csv')
        resp['Content-Disposition'] = 'attachment; filename="service_catalog_export.csv"'
        writer = csv.writer(resp)
        writer.writerow(['ID', 'Title', 'Category', 'Provider', 'Base Price', 'Duration', 'Bookings', 'Status'])
        for s in services_qs:
            p_name = (s.vendor.get_full_name() or s.vendor.username) if s.vendor else 'Unassigned'
            writer.writerow([
                s.id,
                s.title,
                s.category.name if s.category else '',
                p_name,
                f'{s.base_price:.2f}',
                s.duration or '45 mins',
                s.bookings_count,
                s.status,
            ])
        return resp

    categories = Category.objects.exclude(service_type='job').order_by('name')
    services = Paginator(services_qs, 10).get_page(request.GET.get('page'))
    return render(request, 'superadmin/service_catalog.html', {
        'services': services,
        'categories': categories,
        'q': q,
        'selected_category': cat_id,
        'status_filter': status_filter,
        'catalog_summary': catalog_summary,
    })


def _parse_service_list(raw):
    if not raw:
        return []
    raw = str(raw).strip()
    if not raw:
        return []
    if raw.startswith('['):
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                return [str(x).strip() for x in parsed if str(x).strip()]
        except Exception:
            pass
    parts = [p.strip() for line in raw.splitlines() for p in line.split(',')]
    return [p for p in parts if p]


def _parse_service_packages(raw):
    if not raw:
        return []
    raw = str(raw).strip()
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return parsed
    except Exception:
        pass
    return []


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_service_catalog_create(request):
    """Create a fixed-price doorstep or in-salon service."""
    categories = Category.objects.all().order_by('name')
    providers = CustomUser.objects.filter(role__in=['SERVICE_PROVIDER', 'VENDOR'], is_active=True).order_by('first_name', 'username')

    if request.method == 'POST':
        title = request.POST.get('title', '').strip()
        cat_id = request.POST.get('category')
        vendor_id = request.POST.get('vendor')
        base_price = Decimal(request.POST.get('base_price', '0') or '0')
        duration = request.POST.get('duration', '45 mins').strip() or '45 mins'
        delivery_mode = request.POST.get('delivery_mode', 'home').strip() or 'home'
        gender = request.POST.get('gender', 'all').strip() or 'all'
        status = request.POST.get('status', 'active').strip() or 'active'
        description = request.POST.get('description', '').strip()
        brand_name = (request.POST.get('brand_name') or '').strip() or None
        parlour_name = (request.POST.get('parlour_name') or '').strip() or None
        is_mono_pack = request.POST.get('is_mono_pack') in ('on', 'true', '1')
        locality = (request.POST.get('locality') or '').strip() or None
        radius_raw = (request.POST.get('service_radius_km') or '').strip()
        service_radius_km = float(radius_raw) if radius_raw else 10.0
        tags = (request.POST.get('tags') or '').strip() or None
        inclusions = _parse_service_list(request.POST.get('inclusions'))
        exclusions = _parse_service_list(request.POST.get('exclusions'))
        service_packages = _parse_service_packages(request.POST.get('service_packages'))
        image = request.FILES.get('main_image') or request.FILES.get('image')
        gal_files = request.FILES.getlist('gallery_images') or request.FILES.getlist('images')
        if not image and gal_files:
            image = gal_files[0]
            gal_files = gal_files[1:]
        image_url = (request.POST.get('image_url') or '').strip() or None

        if not title:
            messages.error(request, 'Service title is required.')
            return redirect('super_admin_service_catalog_create')

        category = get_object_or_404(Category, pk=cat_id) if cat_id else None
        vendor = get_object_or_404(CustomUser, pk=vendor_id) if vendor_id else request.user

        svc = QuickService.objects.create(
            title=title,
            category=category,
            vendor=vendor,
            base_price=base_price,
            duration=duration,
            delivery_mode=delivery_mode,
            gender=gender,
            status=status,
            description=description,
            brand_name=brand_name,
            parlour_name=parlour_name,
            is_mono_pack=is_mono_pack,
            locality=locality,
            service_radius_km=service_radius_km,
            tags=tags,
            inclusions=inclusions,
            exclusions=exclusions,
            service_packages=service_packages,
            image=image,
            image_url=image_url,
        )
        for idx, gal_file in enumerate(gal_files):
            QuickServiceImage.objects.create(service=svc, image=gal_file, order=idx)
        messages.success(request, f'Service "{title}" added to catalog.')
        return redirect('super_admin_service_catalog')

    return render(request, 'superadmin/service_catalog_form.html', {
        'mode': 'create',
        'categories': categories,
        'providers': providers
    })


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_service_catalog_edit(request, service_id):
    """Edit an existing doorstep or in-salon service."""
    service = get_object_or_404(QuickService.objects.prefetch_related('gallery_images'), pk=service_id)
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
        service.delivery_mode = request.POST.get('delivery_mode', service.delivery_mode).strip() or 'both'
        service.gender = request.POST.get('gender', service.gender).strip() or 'all'
        service.status = request.POST.get('status', service.status).strip() or 'active'
        service.description = request.POST.get('description', '').strip()
        if 'brand_name' in request.POST:
            service.brand_name = (request.POST.get('brand_name') or '').strip() or None
        if 'parlour_name' in request.POST:
            service.parlour_name = (request.POST.get('parlour_name') or '').strip() or None
        if 'is_mono_pack' in request.POST or 'status' in request.POST:
            service.is_mono_pack = request.POST.get('is_mono_pack') in ('on', 'true', '1')
        if 'locality' in request.POST:
            service.locality = (request.POST.get('locality') or '').strip() or None
        if 'service_radius_km' in request.POST:
            radius_raw = (request.POST.get('service_radius_km') or '').strip()
            if radius_raw:
                service.service_radius_km = float(radius_raw)
        if 'tags' in request.POST:
            service.tags = (request.POST.get('tags') or '').strip() or None
        if 'inclusions' in request.POST:
            service.inclusions = _parse_service_list(request.POST.get('inclusions'))
        if 'exclusions' in request.POST:
            service.exclusions = _parse_service_list(request.POST.get('exclusions'))
        if 'service_packages' in request.POST:
            service.service_packages = _parse_service_packages(request.POST.get('service_packages'))
        if 'image_url' in request.POST:
            service.image_url = (request.POST.get('image_url') or '').strip() or None
        remove_main = request.POST.get('remove_main_image') in ('1', 'true', 'on')
        new_main = request.FILES.get('main_image') or request.FILES.get('image')
        gal_files = request.FILES.getlist('gallery_images') or request.FILES.getlist('images')
        if remove_main and not new_main:
            service.image = None
        if new_main:
            service.image = new_main
        elif not service.image and gal_files:
            service.image = gal_files[0]
            gal_files = gal_files[1:]
        service.save()

        remove_ids = [x for x in request.POST.getlist('remove_gallery_ids') if str(x).isdigit()]
        if remove_ids:
            service.gallery_images.filter(id__in=remove_ids).delete()
        next_order = (service.gallery_images.aggregate(mx=Max('order')).get('mx') or 0) + 1
        for offset, gal_file in enumerate(gal_files):
            QuickServiceImage.objects.create(service=service, image=gal_file, order=next_order + offset)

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
    """Toggle service status between active and paused (approved services only)."""
    service = get_object_or_404(QuickService, pk=service_id)
    if service.status != 'active' and service.approval_status != 'approved':
        messages.error(request, f'Approve "{service.title}" before activating it for customers.')
        return redirect('super_admin_service_catalog')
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

    all_providers = CustomUser.objects.filter(role__in=['SERVICE_PROVIDER', 'VENDOR'])
    provider_summary = {
        'all': all_providers.count(),
        'verified': all_providers.filter(kyc_document__status='approved').count(),
        'pending': all_providers.filter(kyc_document__status='pending').count(),
        'rejected': all_providers.filter(kyc_document__status='rejected').count(),
        'not_submitted': all_providers.filter(kyc_document__isnull=True).count(),
        'online': all_providers.filter(is_active=True, vendor_profile__is_online=True).count(),
        'service_providers': all_providers.filter(
            Q(vendor_profile__isnull=True) | Q(vendor_profile__is_service_provider=True)
        ).count(),
        'ecom_vendors': all_providers.filter(vendor_profile__is_ecom_vendor=True).count(),
        'both_modes': all_providers.filter(
            vendor_profile__is_service_provider=True,
            vendor_profile__is_ecom_vendor=True,
        ).count(),
    }

    providers_qs = (
        CustomUser.objects.filter(role__in=['SERVICE_PROVIDER', 'VENDOR'])
        .select_related('vendor_profile', 'user_profile', 'kyc_document')
        .annotate(
            bookings_count=Count('vendor_bookings', distinct=True),
            services_count=Count('vendor_services', distinct=True),
            products_count=Count('seller_products', distinct=True),
            ecom_orders_count=Count('seller_sub_orders', distinct=True),
        )
        .order_by('-date_joined')
    )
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
    elif status_filter == 'online':
        providers_qs = providers_qs.filter(is_active=True, vendor_profile__is_online=True)
    elif status_filter in ('approved', 'verified'):
        providers_qs = providers_qs.filter(kyc_document__status='approved')
    elif status_filter == 'pending':
        providers_qs = providers_qs.filter(kyc_document__status='pending')
    elif status_filter == 'rejected':
        providers_qs = providers_qs.filter(kyc_document__status='rejected')
    elif status_filter == 'not_submitted':
        providers_qs = providers_qs.filter(kyc_document__isnull=True)
    elif status_filter == 'service_provider':
        providers_qs = providers_qs.filter(
            Q(vendor_profile__isnull=True) | Q(vendor_profile__is_service_provider=True)
        )
    elif status_filter == 'ecom_vendor':
        providers_qs = providers_qs.filter(vendor_profile__is_ecom_vendor=True)
    elif status_filter == 'both':
        providers_qs = providers_qs.filter(
            vendor_profile__is_service_provider=True,
            vendor_profile__is_ecom_vendor=True,
        )

    if request.GET.get('export') == 'csv':
        resp = HttpResponse(content_type='text/csv')
        resp['Content-Disposition'] = 'attachment; filename="service_providers_export.csv"'
        writer = csv.writer(resp)
        writer.writerow(['ID', 'Name', 'Vendor Code', 'Company', 'Phone', 'Email', 'City', 'KYC Status', 'Active', 'Bookings', 'Services'])
        for p in providers_qs:
            vp = getattr(p, 'vendor_profile', None)
            kyc = getattr(p, 'kyc_document', None)
            writer.writerow([
                p.id,
                p.get_full_name() or p.username,
                getattr(vp, 'vendor_code', '') or '',
                getattr(vp, 'company_name', '') or '',
                getattr(vp, 'mobile', '') or '',
                p.email or '',
                getattr(vp, 'city', '') or getattr(vp, 'location', '') or '',
                kyc.status if kyc else 'not_submitted',
                'Active' if p.is_active else 'Suspended',
                p.bookings_count,
                p.services_count,
            ])
        return resp

    providers = Paginator(providers_qs, 10).get_page(request.GET.get('page'))
    return render(request, 'superadmin/service_providers.html', {
        'providers': providers,
        'q': q,
        'status_filter': status_filter,
        'provider_summary': provider_summary,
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
    from datetime import timedelta

    status_filter = request.GET.get('status', '').strip().lower()
    q = request.GET.get('q', '').strip()
    date_range = request.GET.get('date_range', '').strip().lower()
    unassigned_only = request.GET.get('unassigned', '').strip() in ('1', 'true')

    all_bookings = ServiceBooking.objects.all()
    booking_summary = {
        'all': all_bookings.count(),
        'accepted': all_bookings.filter(status='accepted').count(),
        'in_progress': all_bookings.filter(status__in=['heading', 'in_progress']).count(),
        'assigned': all_bookings.filter(status='assigned').count(),
        'completed': all_bookings.filter(status='completed').count(),
        'pending': all_bookings.filter(status='pending').count(),
        'unassigned': all_bookings.filter(vendor__isnull=True).exclude(status__in=['completed', 'cancelled']).count(),
    }

    bookings_qs = (
        ServiceBooking.objects.select_related(
            'customer',
            'customer__user_profile',
            'vendor',
            'vendor__vendor_profile',
            'quick_service',
            'quick_service__category',
        )
        .order_by('-created_at')
    )

    if status_filter:
        if status_filter == 'in_progress':
            bookings_qs = bookings_qs.filter(status__in=['heading', 'in_progress'])
        else:
            bookings_qs = bookings_qs.filter(status=status_filter)

    if unassigned_only:
        bookings_qs = bookings_qs.filter(vendor__isnull=True).exclude(status__in=['completed', 'cancelled'])

    if q:
        q_filter = (
            Q(customer__first_name__icontains=q)
            | Q(customer__last_name__icontains=q)
            | Q(customer__username__icontains=q)
            | Q(customer__user_profile__phone_number__icontains=q)
            | Q(vendor__first_name__icontains=q)
            | Q(vendor__last_name__icontains=q)
            | Q(quick_service__title__icontains=q)
            | Q(package_name__icontains=q)
            | Q(service_address__icontains=q)
        )
        digits = ''.join(ch for ch in q if ch.isdigit())
        if digits and (q.upper().startswith('BK') or q.isdigit()):
            q_filter = q_filter | Q(id=int(digits))
        bookings_qs = bookings_qs.filter(q_filter)

    today = timezone.now().date()
    if date_range == 'today':
        bookings_qs = bookings_qs.filter(scheduled_date=today)
    elif date_range == 'yesterday':
        bookings_qs = bookings_qs.filter(scheduled_date=today - timedelta(days=1))
    elif date_range == 'last_7':
        bookings_qs = bookings_qs.filter(scheduled_date__gte=today - timedelta(days=6))

    if request.GET.get('export') == 'csv':
        resp = HttpResponse(content_type='text/csv')
        resp['Content-Disposition'] = 'attachment; filename="service_bookings_export.csv"'
        writer = csv.writer(resp)
        writer.writerow(['Booking', 'Service', 'Package', 'Customer', 'Provider', 'Scheduled Date', 'Time Slot', 'Amount', 'Payment Status', 'Status', 'Created'])
        for b in bookings_qs:
            c_name = (b.customer.get_full_name() or b.customer.username) if b.customer else ''
            v_name = (b.vendor.get_full_name() or b.vendor.username) if b.vendor else 'Unassigned'
            writer.writerow([
                b.booking_number,
                b.service_title,
                b.package_name,
                c_name,
                v_name,
                str(b.scheduled_date),
                b.time_slot or '',
                f'{b.total_amount:.2f}',
                b.payment_status,
                b.status,
                b.created_at.strftime('%Y-%m-%d %H:%M'),
            ])
        return resp

    paginator = Paginator(bookings_qs, 10)
    page_number = request.GET.get('page')
    bookings = paginator.get_page(page_number)

    from .customer_services import verified_service_providers_qs
    available_providers = verified_service_providers_qs().select_related('vendor_profile')

    return render(request, 'superadmin/service_bookings.html', {
        'bookings': bookings,
        'status_filter': status_filter,
        'q': q,
        'booking_summary': booking_summary,
        'available_providers': available_providers,
    })


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_service_booking_detail(request, booking_id):
    """Detailed view for a single customer service booking."""
    booking = get_object_or_404(
        ServiceBooking.objects.select_related(
            'customer',
            'customer__user_profile',
            'vendor',
            'vendor__vendor_profile',
            'quick_service',
            'quick_service__category',
        ),
        pk=booking_id,
    )
    from .customer_services import verified_service_providers_qs
    available_providers = verified_service_providers_qs().select_related('vendor_profile')
    available_time_slots = ServiceTimeSlot.objects.filter(is_active=True).order_by('order', 'id')
    return render(request, 'superadmin/service_booking_detail.html', {
        'booking': booking,
        'available_providers': available_providers,
        'available_time_slots': available_time_slots,
    })


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_service_booking_note(request, booking_id):
    """Save internal admin notes on a service booking."""
    booking = get_object_or_404(ServiceBooking, pk=booking_id)
    if request.method == 'POST':
        booking.additional_notes = (request.POST.get('additional_notes') or request.POST.get('notes') or '').strip()
        booking.save(update_fields=['additional_notes', 'updated_at'])
        messages.success(request, f"Note saved for {booking.booking_number}.")
    return redirect('super_admin_service_bookings')


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_service_booking_assign(request, booking_id):
    """Assign service provider to a customer booking."""
    booking = get_object_or_404(ServiceBooking, pk=booking_id)
    if request.method == 'POST':
        provider_id = request.POST.get('provider_id')
        provider = get_object_or_404(CustomUser, pk=provider_id, role__in=['SERVICE_PROVIDER', 'VENDOR'])
        from .customer_services import is_provider_kyc_verified
        if not is_provider_kyc_verified(provider):
            messages.error(request, f"Cannot assign {provider.get_full_name() or provider.username}: KYC verification is not approved.")
            return redirect('super_admin_service_bookings')
        booking.vendor = provider
        booking.status = 'assigned'
        booking.save()
        messages.success(request, f"Service booking {booking.booking_number} assigned to {provider.get_full_name() or provider.username}.")
    return redirect('super_admin_service_bookings')


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_service_booking_cancel(request, booking_id):
    """Cancel a service booking from admin and refund paid amounts to customer wallet."""
    from .customer_services import credit_customer_wallet, notify_customer
    booking = get_object_or_404(ServiceBooking.objects.select_related('customer'), pk=booking_id)
    if request.method == 'POST':
        if booking.status in ('completed', 'cancelled'):
            messages.error(request, f"Booking {booking.booking_number} cannot be cancelled in '{booking.status}' status.")
            return redirect('super_admin_service_bookings')
        with transaction.atomic():
            reason = (request.POST.get('reason') or 'Cancelled by Admin').strip() or 'Cancelled by Admin'
            booking.status = 'cancelled'
            booking.rejection_reason = reason
            refunded = False
            if (booking.payment_status or '').upper() == 'PAID' and (booking.total_amount or Decimal('0.00')) > Decimal('0.00'):
                credit_customer_wallet(
                    user=booking.customer,
                    amount=booking.total_amount,
                    source='booking_refund',
                    reference_id=booking.booking_number,
                    booking=booking,
                    description=f"Refund for admin-cancelled booking {booking.booking_number}",
                    txn_type='refund',
                    notify=False,
                )
                booking.payment_status = 'refunded'
                refunded = True
            booking.save()
        notify_customer(
            user=booking.customer,
            title=f"Booking Cancelled: {booking.booking_number}",
            message=(
                f"Service booking {booking.booking_number} was cancelled by Admin and ₹{booking.total_amount:.2f} was refunded to your wallet."
                if refunded
                else f"Service booking {booking.booking_number} was cancelled by Admin ({reason})."
            ),
            notification_type='booking',
            reference_id=booking.booking_number,
            data={'booking_id': booking.id, 'refunded': refunded},
        )
        msg = f"Service booking {booking.booking_number} has been cancelled." + (" Paid amount refunded to wallet." if refunded else "")
        messages.info(request, msg)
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
    from django.core.exceptions import ValidationError
    from .time_slots import normalize_and_validate_time_slot

    if request.method == 'POST':
        label = request.POST.get('label', '').strip()
        start_time = request.POST.get('start_time', '').strip()
        end_time = request.POST.get('end_time', '').strip()
        order = int(request.POST.get('order', '0') or '0')
        is_active = request.POST.get('is_active') == 'on'

        try:
            label, start_time, end_time = normalize_and_validate_time_slot(label, start_time, end_time)
        except ValidationError as exc:
            messages.error(request, ' '.join(exc.messages))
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
    from django.core.exceptions import ValidationError
    from .time_slots import format_slot_time, normalize_and_validate_time_slot

    slot = get_object_or_404(ServiceTimeSlot, pk=slot_id)
    if request.method == 'POST':
        raw_label = request.POST.get('label', slot.label).strip() or slot.label
        raw_start = request.POST.get('start_time', slot.start_time).strip() or slot.start_time
        raw_end = request.POST.get('end_time', slot.end_time).strip() or slot.end_time
        try:
            norm_label, norm_start, norm_end = normalize_and_validate_time_slot(raw_label, raw_start, raw_end)
        except ValidationError as exc:
            messages.error(request, ' '.join(exc.messages))
            return redirect('super_admin_service_time_slot_edit', slot_id=slot_id)

        slot.label = norm_label
        slot.start_time = norm_start
        slot.end_time = norm_end
        slot.order = int(request.POST.get('order', slot.order) or 0)
        slot.is_active = request.POST.get('is_active') == 'on'
        slot.save()
        messages.success(request, f'Time slot "{slot.label}" updated.')
        return redirect('super_admin_service_time_slots')

    slot.start_time = format_slot_time(slot.start_time)
    slot.end_time = format_slot_time(slot.end_time)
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
    """Dispatch packed or awaiting-pickup assigned orders to delivery partners."""
    packed_orders_qs = ProductOrder.objects.filter(order_status__in=['PACKED', 'ASSIGNED']).select_related('customer', 'delivery_partner').order_by('-created_at')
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
    """Unified transaction ledger for e-commerce orders and home service bookings."""
    q = request.GET.get('q', '').strip()
    source = request.GET.get('source', '').strip().lower()
    method = request.GET.get('method', '').strip().upper()
    payment_status = request.GET.get('payment_status', '').strip().upper()
    start_date = request.GET.get('start_date', '').strip()
    end_date = request.GET.get('end_date', '').strip()

    orders_qs = ProductOrder.objects.select_related('customer').prefetch_related('items').order_by('-created_at')
    bookings_qs = ServiceBooking.objects.select_related('customer', 'customer__user_profile', 'quick_service', 'vendor').order_by('-created_at')

    if q:
        orders_qs = orders_qs.filter(
            Q(order_number__icontains=q)
            | Q(transaction_id__icontains=q)
            | Q(customer_name__icontains=q)
            | Q(customer_phone__icontains=q)
        )
        bookings_qs = bookings_qs.filter(
            Q(package_name__icontains=q)
            | Q(transaction_reference__icontains=q)
            | Q(quick_service__title__icontains=q)
            | Q(customer__username__icontains=q)
            | Q(customer__first_name__icontains=q)
            | Q(customer__last_name__icontains=q)
            | Q(customer__user_profile__phone_number__icontains=q)
        )
        # Allow searching BK-0006 by numeric suffix
        clean_q = q.upper().removeprefix('BK-').lstrip('0')
        if clean_q.isdigit() and q.upper().startswith('BK-'):
            bookings_qs = ServiceBooking.objects.filter(pk=int(clean_q)).select_related('customer', 'customer__user_profile', 'quick_service', 'vendor')

    if method in ('COD', 'ONLINE', 'WALLET'):
        orders_qs = orders_qs.filter(payment_method__iexact=method)
        bookings_qs = bookings_qs.filter(payment_method__iexact=method)

    if payment_status in ('PAID', 'PENDING', 'REFUNDED', 'FAILED'):
        orders_qs = orders_qs.filter(payment_status__iexact=payment_status)
        bookings_qs = bookings_qs.filter(payment_status__iexact=payment_status)

    if start_date:
        orders_qs = orders_qs.filter(created_at__date__gte=start_date)
        bookings_qs = bookings_qs.filter(created_at__date__gte=start_date)
    if end_date:
        orders_qs = orders_qs.filter(created_at__date__lte=end_date)
        bookings_qs = bookings_qs.filter(created_at__date__lte=end_date)

    # Summary KPIs over active method/date/search filters before source tab narrowing
    paid_orders_agg = orders_qs.filter(payment_status__iexact='paid').aggregate(s=Sum('total_amount'), c=Count('id'))
    paid_bookings_agg = bookings_qs.filter(payment_status__iexact='paid').aggregate(s=Sum('total_amount'), c=Count('id'))
    pend_orders_agg = orders_qs.filter(payment_status__iexact='pending').aggregate(s=Sum('total_amount'), c=Count('id'))
    pend_bookings_agg = bookings_qs.filter(payment_status__iexact='pending').aggregate(s=Sum('total_amount'), c=Count('id'))
    ref_orders_agg = orders_qs.filter(payment_status__iexact='refunded').aggregate(s=Sum('total_amount'), c=Count('id'))
    ref_bookings_agg = bookings_qs.filter(payment_status__iexact='refunded').aggregate(s=Sum('total_amount'), c=Count('id'))

    dig_orders = orders_qs.filter(payment_status__iexact='paid').exclude(payment_method__iexact='COD').aggregate(s=Sum('total_amount'))['s'] or Decimal('0.00')
    dig_bookings = bookings_qs.filter(payment_status__iexact='paid').exclude(payment_method__iexact='COD').aggregate(s=Sum('total_amount'))['s'] or Decimal('0.00')
    cod_orders = orders_qs.filter(payment_status__iexact='paid', payment_method__iexact='COD').aggregate(s=Sum('total_amount'))['s'] or Decimal('0.00')
    cod_bookings = bookings_qs.filter(payment_status__iexact='paid', payment_method__iexact='COD').aggregate(s=Sum('total_amount'))['s'] or Decimal('0.00')

    collected_orders = paid_orders_agg['s'] or Decimal('0.00')
    collected_services = paid_bookings_agg['s'] or Decimal('0.00')
    summary = {
        'total_collected': float(collected_orders + collected_services),
        'collected_orders': float(collected_orders),
        'collected_services': float(collected_services),
        'paid_count': (paid_orders_agg['c'] or 0) + (paid_bookings_agg['c'] or 0),
        'pending_total': float((pend_orders_agg['s'] or Decimal('0.00')) + (pend_bookings_agg['s'] or Decimal('0.00'))),
        'pending_count': (pend_orders_agg['c'] or 0) + (pend_bookings_agg['c'] or 0),
        'digital_total': float(dig_orders + dig_bookings),
        'cod_total': float(cod_orders + cod_bookings),
        'refunded_total': float((ref_orders_agg['s'] or Decimal('0.00')) + (ref_bookings_agg['s'] or Decimal('0.00'))),
        'refunded_count': (ref_orders_agg['c'] or 0) + (ref_bookings_agg['c'] or 0),
        'orders_count': orders_qs.count(),
        'bookings_count': bookings_qs.count(),
    }

    tx_rows = []
    if source in ('', 'all', 'order'):
        for o in orders_qs:
            item_cnt = o.items.count()
            tx_rows.append({
                'id': f'order-{o.id}',
                'detail_id': o.id,
                'source': 'order',
                'source_label': 'E-Commerce',
                'reference': o.order_number,
                'transaction_ref': o.transaction_id or '',
                'customer_name': o.customer_name,
                'customer_phone': o.customer_phone or '',
                'summary_text': f'{item_cnt} item{"s" if item_cnt != 1 else ""}',
                'amount': float(o.total_amount or 0),
                'payment_method': (o.payment_method or 'COD').upper(),
                'payment_status': (o.payment_status or 'PENDING').upper(),
                'fulfillment_status': o.order_status,
                'created_at': o.created_at,
            })

    if source in ('', 'all', 'booking'):
        for b in bookings_qs:
            cust_profile = getattr(b.customer, 'user_profile', None) if b.customer_id else None
            cust_name = (b.customer.get_full_name() or b.customer.username) if b.customer_id else 'Customer'
            tx_rows.append({
                'id': f'booking-{b.id}',
                'detail_id': b.id,
                'source': 'booking',
                'source_label': 'Home Service',
                'reference': b.booking_number,
                'transaction_ref': b.transaction_reference or '',
                'customer_name': cust_name,
                'customer_phone': getattr(cust_profile, 'phone_number', '') or '',
                'summary_text': b.service_title,
                'amount': float(b.total_amount or 0),
                'payment_method': (b.payment_method or 'COD').upper(),
                'payment_status': (b.payment_status or 'PENDING').upper(),
                'fulfillment_status': b.status,
                'created_at': b.created_at,
            })

    tx_rows.sort(key=lambda r: r['created_at'], reverse=True)
    transactions = Paginator(tx_rows, 15).get_page(request.GET.get('page'))

    return render(request, 'superadmin/payments.html', {
        'transactions': transactions,
        'summary': summary,
        'paid_orders': orders_qs.filter(payment_status__iexact='paid')[:25],
        'paid_services': bookings_qs.filter(payment_status__iexact='paid')[:25],
        'q': q,
        'source': source,
        'method': method,
        'payment_status': payment_status,
        'start_date': start_date,
        'end_date': end_date,
    })


@user_passes_test(super_admin_check, login_url='/super-admin/login/')
def super_admin_commissions(request):
    """Platform & Home Service commission, tax rules, and provider earnings calculation."""
    settings_obj, _ = GlobalSettings.objects.get_or_create(pk=1)
    if request.method == 'POST':
        try:
            settings_obj.qs_commission_percent = Decimal(request.POST.get('qs_commission_percent', settings_obj.qs_commission_percent) or 0)
            settings_obj.qs_flat_fee = Decimal(request.POST.get('qs_flat_fee', settings_obj.qs_flat_fee) or 0)
            settings_obj.qs_cgst_percent = Decimal(request.POST.get('qs_cgst_percent', settings_obj.qs_cgst_percent) or 0)
            settings_obj.qs_sgst_percent = Decimal(request.POST.get('qs_sgst_percent', settings_obj.qs_sgst_percent) or 0)
            qs_mode = (request.POST.get('qs_tax_mode') or settings_obj.qs_tax_mode or 'commission_only').strip()
            if qs_mode in ('commission_only', 'total_invoice'):
                settings_obj.qs_tax_mode = qs_mode

            settings_obj.platform_commission_percent = Decimal(request.POST.get('platform_commission_percent', settings_obj.platform_commission_percent) or 0)
            settings_obj.platform_flat_fee = Decimal(request.POST.get('platform_flat_fee', settings_obj.platform_flat_fee) or 0)
            settings_obj.cgst_percent = Decimal(request.POST.get('cgst_percent', settings_obj.cgst_percent) or 0)
            settings_obj.sgst_percent = Decimal(request.POST.get('sgst_percent', settings_obj.sgst_percent) or 0)
            tax_mode = (request.POST.get('tax_calculation_mode') or settings_obj.tax_calculation_mode or 'commission_only').strip()
            if tax_mode in ('commission_only', 'total_invoice'):
                settings_obj.tax_calculation_mode = tax_mode

            if 'gst_legal_name' in request.POST:
                settings_obj.gst_legal_name = (request.POST.get('gst_legal_name') or '').strip() or 'Sindhiga Enterprises'
            if 'gstin' in request.POST:
                settings_obj.gstin = (request.POST.get('gstin') or '').strip().upper()
            if 'gst_address' in request.POST:
                settings_obj.gst_address = (request.POST.get('gst_address') or '').strip()
            if 'gst_state' in request.POST:
                settings_obj.gst_state = (request.POST.get('gst_state') or '').strip() or 'Jharkhand'
            if 'gst_state_code' in request.POST:
                settings_obj.gst_state_code = (request.POST.get('gst_state_code') or '').strip() or '20'
            if 'ecom_cgst_percent' in request.POST:
                settings_obj.ecom_cgst_percent = Decimal(request.POST.get('ecom_cgst_percent') or 0)
            if 'ecom_sgst_percent' in request.POST:
                settings_obj.ecom_sgst_percent = Decimal(request.POST.get('ecom_sgst_percent') or 0)
            if 'ecom_commission_percent' in request.POST:
                settings_obj.ecom_commission_percent = Decimal(request.POST.get('ecom_commission_percent') or 0)
            if 'gst_price_inclusive' in request.POST:
                raw_inc = (request.POST.get('gst_price_inclusive') or '').strip().lower()
                settings_obj.gst_price_inclusive = raw_inc in ('true', '1', 'yes', 'on')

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
    """Whole-website sales, bookings, category, payment, and provider analytics with CSV export."""
    from collections import defaultdict
    from .models import OrderItem

    start_date = request.GET.get('start_date', '').strip()
    end_date = request.GET.get('end_date', '').strip()

    orders_qs = ProductOrder.objects.all()
    bookings_qs = ServiceBooking.objects.all()
    customers_qs = CustomUser.objects.filter(role__in=['CUSTOMER', 'USER'], is_superuser=False, is_staff=False)

    if start_date:
        orders_qs = orders_qs.filter(created_at__date__gte=start_date)
        bookings_qs = bookings_qs.filter(created_at__date__gte=start_date)
        customers_qs = customers_qs.filter(date_joined__date__gte=start_date)
    if end_date:
        orders_qs = orders_qs.filter(created_at__date__lte=end_date)
        bookings_qs = bookings_qs.filter(created_at__date__lte=end_date)
        customers_qs = customers_qs.filter(date_joined__date__lte=end_date)

    paid_orders_qs = orders_qs.filter(payment_status__iexact='paid')
    paid_bookings_qs = bookings_qs.filter(payment_status__iexact='paid')

    ecom_total = paid_orders_qs.aggregate(sum=Sum('total_amount'))['sum'] or Decimal('0.00')
    services_total = paid_bookings_qs.aggregate(sum=Sum('total_amount'))['sum'] or Decimal('0.00')
    grand_total = ecom_total + services_total

    orders_count = orders_qs.count()
    delivered_count = orders_qs.filter(order_status='DELIVERED').count()
    cancelled_orders_count = orders_qs.filter(order_status='CANCELLED').count()
    bookings_count = bookings_qs.count()
    completed_bookings = bookings_qs.filter(status='completed').count()
    cancelled_bookings_count = bookings_qs.filter(status='cancelled').count()

    if request.GET.get('export') == 'csv':
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="elecmart_financial_report.csv"'
        writer = csv.writer(response)
        writer.writerow(['Type', 'Reference', 'Customer', 'Status', 'Payment Status', 'Method', 'Amount (INR)', 'Date'])
        for o in orders_qs.order_by('-created_at'):
            writer.writerow(['E-Commerce Order', o.order_number, o.customer_name, o.order_status, o.payment_status, o.payment_method, o.total_amount, o.created_at.strftime('%Y-%m-%d %H:%M')])
        for b in bookings_qs.select_related('customer').order_by('-created_at'):
            writer.writerow(['Home Service Booking', b.booking_number, b.customer.get_full_name() or b.customer.username, b.status, b.payment_status, b.payment_method or 'COD', b.total_amount, b.created_at.strftime('%Y-%m-%d %H:%M')])
        return response

    paid_o_cnt = paid_orders_qs.count()
    paid_b_cnt = paid_bookings_qs.count()
    avg_order_value = float(round(ecom_total / paid_o_cnt, 2)) if paid_o_cnt else 0.0
    avg_booking_value = float(round(services_total / paid_b_cnt, 2)) if paid_b_cnt else 0.0
    refunded_orders = orders_qs.filter(payment_status__iexact='refunded').aggregate(s=Sum('total_amount'))['s'] or Decimal('0.00')
    refunded_bookings = bookings_qs.filter(payment_status__iexact='refunded').aggregate(s=Sum('total_amount'))['s'] or Decimal('0.00')
    refunded_total = float(refunded_orders + refunded_bookings)
    new_customers_count = customers_qs.count()

    # Daily revenue & volume time series
    daily_map = defaultdict(lambda: {'ecom_revenue': 0.0, 'service_revenue': 0.0, 'total_revenue': 0.0, 'orders': 0, 'bookings': 0})
    for o in orders_qs.only('created_at', 'total_amount', 'payment_status'):
        key = o.created_at.strftime('%Y-%m-%d')
        daily_map[key]['orders'] += 1
        if str(o.payment_status or '').lower() == 'paid':
            amt = float(o.total_amount or 0)
            daily_map[key]['ecom_revenue'] = round(daily_map[key]['ecom_revenue'] + amt, 2)
            daily_map[key]['total_revenue'] = round(daily_map[key]['total_revenue'] + amt, 2)
    for b in bookings_qs.only('created_at', 'total_amount', 'payment_status'):
        key = b.created_at.strftime('%Y-%m-%d')
        daily_map[key]['bookings'] += 1
        if str(b.payment_status or '').lower() == 'paid':
            amt = float(b.total_amount or 0)
            daily_map[key]['service_revenue'] = round(daily_map[key]['service_revenue'] + amt, 2)
            daily_map[key]['total_revenue'] = round(daily_map[key]['total_revenue'] + amt, 2)

    revenue_series = []
    for dkey in sorted(daily_map.keys()):
        dt_obj = timezone.datetime.strptime(dkey, '%Y-%m-%d')
        revenue_series.append({
            'date': dkey,
            'label': dt_obj.strftime('%d %b'),
            **daily_map[dkey],
        })

    # Payment channel breakdown
    pay_map = defaultdict(lambda: {'count': 0, 'amount': 0.0})
    for o in paid_orders_qs.only('payment_method', 'total_amount'):
        m_key = (o.payment_method or 'COD').upper()
        pay_map[m_key]['count'] += 1
        pay_map[m_key]['amount'] = round(pay_map[m_key]['amount'] + float(o.total_amount or 0), 2)
    for b in paid_bookings_qs.only('payment_method', 'total_amount'):
        m_key = (b.payment_method or 'COD').upper()
        pay_map[m_key]['count'] += 1
        pay_map[m_key]['amount'] = round(pay_map[m_key]['amount'] + float(b.total_amount or 0), 2)
    payment_breakdown = [
        {'method': m_key, 'count': vals['count'], 'amount': vals['amount']}
        for m_key, vals in sorted(pay_map.items(), key=lambda kv: kv[1]['amount'], reverse=True)
    ]

    # Status breakdowns
    order_status_breakdown = [
        {
            'status': row['order_status'],
            'label': str(row['order_status']).replace('_', ' ').title(),
            'count': row['count'],
            'amount': float(row['amount'] or 0),
        }
        for row in orders_qs.values('order_status').annotate(count=Count('id'), amount=Sum('total_amount')).order_by('-count')
    ]
    booking_status_breakdown = [
        {
            'status': row['status'],
            'label': str(row['status']).replace('_', ' ').title(),
            'count': row['count'],
            'amount': float(row['amount'] or 0),
        }
        for row in bookings_qs.values('status').annotate(count=Count('id'), amount=Sum('total_amount')).order_by('-count')
    ]

    # Category revenue across E-Commerce & Home Services
    cat_rows = []
    for row in (
        OrderItem.objects.filter(order__in=paid_orders_qs, product__category__isnull=False)
        .values('product__category__name')
        .annotate(revenue=Sum('total_price'), count=Sum('quantity'))
        .order_by('-revenue')[:6]
    ):
        cat_rows.append({
            'name': row['product__category__name'],
            'kind': 'E-Commerce',
            'revenue': float(row['revenue'] or 0),
            'count': int(row['count'] or 0),
        })
    for row in (
        paid_bookings_qs.filter(quick_service__category__isnull=False)
        .values('quick_service__category__name')
        .annotate(revenue=Sum('total_amount'), count=Count('id'))
        .order_by('-revenue')[:6]
    ):
        cat_rows.append({
            'name': row['quick_service__category__name'],
            'kind': 'Home Service',
            'revenue': float(row['revenue'] or 0),
            'count': int(row['count'] or 0),
        })
    cat_rows.sort(key=lambda x: x['revenue'], reverse=True)
    category_revenue = cat_rows[:8]

    # Top products, services & providers
    top_products = [
        {
            'title': row['product_title'],
            'units': int(row['units'] or 0),
            'revenue': float(row['revenue'] or 0),
        }
        for row in (
            OrderItem.objects.filter(order__in=paid_orders_qs)
            .values('product_title')
            .annotate(units=Sum('quantity'), revenue=Sum('total_price'))
            .order_by('-revenue')[:6]
        )
    ]

    top_services = [
        {
            'title': row['quick_service__title'] or row['package_name'] or 'Home Service',
            'bookings': int(row['bookings'] or 0),
            'completed': int(row['completed'] or 0),
            'revenue': float(row['revenue'] or 0),
        }
        for row in (
            bookings_qs.values('quick_service__title', 'package_name')
            .annotate(
                bookings=Count('id'),
                completed=Count('id', filter=Q(status='completed')),
                revenue=Sum('total_amount', filter=Q(payment_status__iexact='paid')),
            )
            .order_by('-bookings', '-revenue')[:6]
        )
    ]

    top_providers = []
    for row in (
        bookings_qs.filter(vendor__isnull=False)
        .values('vendor_id', 'vendor__first_name', 'vendor__last_name', 'vendor__username')
        .annotate(
            bookings=Count('id'),
            completed=Count('id', filter=Q(status='completed')),
            revenue=Sum('total_amount', filter=Q(payment_status__iexact='paid')),
        )
        .order_by('-completed', '-revenue')[:6]
    ):
        full = f"{row['vendor__first_name'] or ''} {row['vendor__last_name'] or ''}".strip() or row['vendor__username']
        top_providers.append({
            'name': full,
            'bookings': int(row['bookings'] or 0),
            'completed': int(row['completed'] or 0),
            'revenue': float(row['revenue'] or 0),
        })

    return render(request, 'superadmin/reports.html', {
        'ecom_total': ecom_total,
        'services_total': services_total,
        'grand_total': grand_total,
        'orders_count': orders_count,
        'delivered_count': delivered_count,
        'cancelled_orders_count': cancelled_orders_count,
        'bookings_count': bookings_count,
        'completed_bookings': completed_bookings,
        'cancelled_bookings_count': cancelled_bookings_count,
        'avg_order_value': avg_order_value,
        'avg_booking_value': avg_booking_value,
        'refunded_total': refunded_total,
        'new_customers_count': new_customers_count,
        'revenue_series': revenue_series,
        'payment_breakdown': payment_breakdown,
        'order_status_breakdown': order_status_breakdown,
        'booking_status_breakdown': booking_status_breakdown,
        'category_revenue': category_revenue,
        'top_products': top_products,
        'top_services': top_services,
        'top_providers': top_providers,
        'start_date': start_date,
        'end_date': end_date,
    })
