from django.urls import path
from . import customer_views as cv
from . import sindhiga_ecommerce_views as ecom
from . import sindhiga_services_views as srv
from . import Api_views

urlpatterns = [
    # A. Registration, OTP Auth, Profile, Addresses & Unified History
    path('auth/send-otp/', cv.customer_send_otp_api, name='customer_send_otp'),
    path('auth/verify-otp/', cv.customer_verify_otp_api, name='customer_verify_otp'),
    path('auth/logout/', cv.customer_logout_api, name='customer_logout'),
    path('profile/', cv.customer_profile_api, name='customer_profile'),
    path('addresses/', cv.customer_addresses_api, name='customer_addresses'),
    path('addresses/<int:address_id>/', cv.customer_address_detail_api, name='customer_address_detail'),
    path('addresses/<int:address_id>/set-default/', cv.customer_address_set_default_api, name='customer_address_set_default'),
    path('history/', cv.customer_history_api, name='customer_history'),

    # B. Canonical E-Commerce aliases & new endpoints
    path('ecommerce/returns/', ecom.customer_returns_list_api, name='customer_ecom_returns'),
    path('ecommerce/returns/<int:return_id>/', ecom.customer_return_detail_api, name='customer_ecom_return_detail'),
    path('ecommerce/reviews/pending/', ecom.product_pending_reviews_api, name='customer_ecom_pending_reviews'),

    # C. Canonical Home Services aliases
    path('services/catalog/', srv.service_catalog_api, name='customer_services_catalog'),
    path('services/<int:service_id>/pricing/', srv.service_pricing_api, name='customer_service_pricing'),
    path('services/<int:service_id>/reviews/', srv.service_reviews_list_api, name='customer_service_reviews'),
    path('services/reviews/pending/', Api_views.user_pending_reviews_api, name='customer_service_pending_reviews'),
    path('services/reviews/submit/', Api_views.user_submit_review_api, name='customer_service_submit_review'),

    # D. Common Features: Push Notifications, Offers/Banners, Wallet, Support, Feedback/Complaints
    path('notifications/register-device/', cv.customer_register_device_api, name='customer_register_device'),
    path('notifications/', cv.customer_notifications_api, name='customer_notifications'),
    path('notifications/read/', cv.customer_notifications_read_api, name='customer_notifications_read'),
    path('banners/', cv.customer_banners_offers_api, name='customer_banners'),
    path('offers/', cv.customer_banners_offers_api, name='customer_offers'),
    path('wallet/', cv.customer_wallet_api, name='customer_wallet'),
    path('wallet/transactions/', cv.customer_wallet_transactions_api, name='customer_wallet_transactions'),
    path('wallet/add-money/', cv.customer_wallet_add_money_api, name='customer_wallet_add_money'),
    path('support/info/', cv.customer_support_info_api, name='customer_support_info'),
    path('support/tickets/', cv.customer_support_tickets_api, name='customer_support_tickets'),
    path('support/tickets/<str:ticket_number>/', cv.customer_support_ticket_detail_api, name='customer_support_ticket_detail'),
    path('support/tickets/<str:ticket_number>/reply/', cv.customer_support_ticket_reply_api, name='customer_support_ticket_reply'),
    path('feedback/', cv.customer_feedback_api, name='customer_feedback'),
    path('feedback/<str:ticket_number>/', cv.customer_support_ticket_detail_api, name='customer_feedback_detail'),
]
