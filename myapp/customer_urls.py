from django.urls import path
from . import customer_views as cv
from . import sindhiga_ecommerce_views as ecom
from . import sindhiga_services_views as srv
from . import Api_views


def _dual_paths(route, view, name):
    """Register both trailing-slash and non-trailing-slash variants for mobile HTTP clients."""
    clean = route.strip('/')
    if not clean:
        return [path('', view, name=name)]
    return [
        path(f'{clean}/', view, name=name),
        path(clean, view, name=f'{name}_noslash'),
    ]


_ROUTES = [
    # A. Registration, OTP Auth, Profile, Addresses, Dashboard & Unified History
    ('auth/check-phone', Api_views.check_phone_api, 'customer_check_phone'),
    ('auth/send-otp', cv.customer_send_otp_api, 'customer_send_otp'),
    ('auth/verify-otp', cv.customer_verify_otp_api, 'customer_verify_otp'),
    ('auth/otp-signup', Api_views.user_otp_signup_api, 'customer_otp_signup'),
    ('auth/signup', Api_views.user_signup_api, 'customer_signup'),
    ('auth/logout', cv.customer_logout_api, 'customer_logout'),
    ('dashboard', Api_views.user_dashboard_api, 'customer_dashboard'),
    ('profile', cv.customer_profile_api, 'customer_profile'),
    ('addresses', cv.customer_addresses_api, 'customer_addresses'),
    ('addresses/<int:address_id>', cv.customer_address_detail_api, 'customer_address_detail'),
    ('addresses/<int:address_id>/set-default', cv.customer_address_set_default_api, 'customer_address_set_default'),
    ('history', cv.customer_history_api, 'customer_history'),

    # B. E-Commerce Module (full canonical /api/customer/ecommerce/* namespace)
    ('ecommerce/categories', ecom.categories_list_api, 'customer_ecom_categories'),
    ('ecommerce/products', ecom.products_list_api, 'customer_ecom_products'),
    ('ecommerce/products/<int:product_id>', ecom.product_detail_api, 'customer_ecom_product_detail'),
    ('ecommerce/products/<int:product_id>/review', ecom.product_review_add_api, 'customer_ecom_product_review_add'),
    ('ecommerce/products/<int:product_id>/reviews', ecom.product_reviews_list_api, 'customer_ecom_product_reviews'),
    ('ecommerce/reviews/pending', ecom.product_pending_reviews_api, 'customer_ecom_pending_reviews'),
    ('ecommerce/cart', ecom.cart_get_api, 'customer_ecom_cart'),
    ('ecommerce/cart/add', ecom.cart_add_api, 'customer_ecom_cart_add'),
    ('ecommerce/cart/update', ecom.cart_update_api, 'customer_ecom_cart_update'),
    ('ecommerce/cart/remove', ecom.cart_remove_api, 'customer_ecom_cart_remove'),
    ('ecommerce/cart/clear', ecom.cart_clear_api, 'customer_ecom_cart_clear'),
    ('ecommerce/wishlist', ecom.wishlist_list_api, 'customer_ecom_wishlist'),
    ('ecommerce/wishlist/toggle', ecom.wishlist_toggle_api, 'customer_ecom_wishlist_toggle'),
    ('ecommerce/wishlist/move-to-cart', ecom.wishlist_move_to_cart_api, 'customer_ecom_wishlist_move'),
    ('ecommerce/coupons', ecom.coupons_list_api, 'customer_ecom_coupons'),
    ('ecommerce/coupons/apply', ecom.coupon_apply_api, 'customer_ecom_coupon_apply'),
    ('ecommerce/checkout', ecom.checkout_order_api, 'customer_ecom_checkout'),
    ('ecommerce/orders', ecom.orders_list_api, 'customer_ecom_orders'),
    ('ecommerce/orders/<int:order_id>', ecom.order_detail_api, 'customer_ecom_order_detail'),
    ('ecommerce/orders/<int:order_id>/invoice', ecom.order_invoice_api, 'customer_ecom_order_invoice'),
    ('ecommerce/orders/<int:order_id>/track', ecom.order_track_api, 'customer_ecom_order_track'),
    ('ecommerce/orders/<int:order_id>/payment/confirm', ecom.order_payment_confirm_api, 'customer_ecom_order_payment_confirm'),
    ('ecommerce/orders/<int:order_id>/cancel', ecom.order_cancel_api, 'customer_ecom_order_cancel'),
    ('ecommerce/orders/<int:order_id>/return', ecom.order_return_api, 'customer_ecom_order_return'),
    ('ecommerce/returns', ecom.customer_returns_list_api, 'customer_ecom_returns'),
    ('ecommerce/returns/<int:return_id>', ecom.customer_return_detail_api, 'customer_ecom_return_detail'),

    # C. Home Services Module (full canonical /api/customer/services/* namespace)
    ('pincode/check', srv.pincode_check_api, 'customer_pincode_check'),
    ('services', Api_views.services_nearby_api, 'customer_services_list'),
    ('services/availability', srv.service_location_availability_api, 'customer_services_availability'),
    ('services/nearby-providers', srv.nearby_providers_api, 'customer_services_nearby_providers'),
    ('services/catalog', srv.service_catalog_api, 'customer_services_catalog'),
    ('services/time-slots', srv.service_time_slots_api, 'customer_services_time_slots'),
    ('services/<int:service_id>', Api_views.service_detail_api, 'customer_service_detail'),
    ('services/<int:service_id>/pricing', srv.service_pricing_api, 'customer_service_pricing'),
    ('services/<int:service_id>/reviews', srv.service_reviews_list_api, 'customer_service_reviews'),
    ('services/book-with-slot', srv.book_service_with_slot_api, 'customer_service_book_slot'),
    ('services/bookings', srv.customer_bookings_list_api, 'customer_service_bookings'),
    ('services/bookings/<int:booking_id>', srv.customer_booking_detail_api, 'customer_service_booking_detail'),
    ('services/bookings/<int:booking_id>/invoice', srv.customer_booking_invoice_api, 'customer_service_booking_invoice'),
    ('services/bookings/<int:booking_id>/track', srv.customer_booking_track_api, 'customer_service_booking_track'),
    ('services/bookings/<int:booking_id>/payment/confirm', srv.booking_payment_confirm_api, 'customer_service_booking_payment_confirm'),
    ('services/bookings/<int:booking_id>/cancel', srv.customer_booking_cancel_api, 'customer_service_booking_cancel'),
    ('services/reviews/pending', Api_views.user_pending_reviews_api, 'customer_service_pending_reviews'),
    ('services/reviews/submit', Api_views.user_submit_review_api, 'customer_service_submit_review'),

    # D. Common Features: Push Notifications, Offers/Banners, Wallet, Support, Feedback/Complaints
    ('notifications/register-device', cv.customer_register_device_api, 'customer_register_device'),
    ('notifications', cv.customer_notifications_api, 'customer_notifications'),
    ('notifications/read', cv.customer_notifications_read_api, 'customer_notifications_read'),
    ('banners', cv.customer_banners_offers_api, 'customer_banners'),
    ('offers', cv.customer_banners_offers_api, 'customer_offers'),
    ('wallet', cv.customer_wallet_api, 'customer_wallet'),
    ('wallet/transactions', cv.customer_wallet_transactions_api, 'customer_wallet_transactions'),
    ('wallet/add-money', cv.customer_wallet_add_money_api, 'customer_wallet_add_money'),
    ('support/info', cv.customer_support_info_api, 'customer_support_info'),
    ('support/tickets', cv.customer_support_tickets_api, 'customer_support_tickets'),
    ('support/tickets/<str:ticket_number>', cv.customer_support_ticket_detail_api, 'customer_support_ticket_detail'),
    ('support/tickets/<str:ticket_number>/reply', cv.customer_support_ticket_reply_api, 'customer_support_ticket_reply'),
    ('feedback', cv.customer_feedback_api, 'customer_feedback'),
    ('feedback/<str:ticket_number>', cv.customer_support_ticket_detail_api, 'customer_feedback_detail'),
]

urlpatterns = [
    pattern
    for route, view, name in _ROUTES
    for pattern in _dual_paths(route, view, name)
]
