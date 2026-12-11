# Sindhiga Enterprises — User (Customer) Module Documentation

> **Scope:** Customer App (Android & iOS) Backend, App API Configuration, Requirements Audit, User Flowchart, and Admin Customer Management Linkage.  
> **Reference Documents:** `docs/reference/Sindhiga Enterprises_requirenments.pdf` and `docs/reference/Sindhiga Enterprises_flowchart.pdf`.  
> **Plain API & Live DB Responses:** See [USER_API_DOCUMENTATION.txt](file:///c:/Users/PC/Desktop/Sindhiga_enterprice_react/USER_API_DOCUMENTATION.txt) for plain endpoint-by-endpoint requests and valid JSON responses captured directly from `db.sqlite3`.

---

## 1. Requirements Audit (User / Customer Module)

Every requirement from **Section 1 (Customer App: Android & iOS)** and **Section 4.B (Admin Panel — Customer Management)** has been audited against the Django backend (`myapp/`) and React Admin Portal (`frontend/`).

### 1.A Registration & Profile

| Requirement | Status | Backend Handler(s) | Primary App API Route(s) |
|---|---|---|---|
| Mobile number / OTP login & auto-signup | Implemented | `customer_send_otp_api`, `customer_verify_otp_api`, `check_phone_api`, `customer_logout_api` | `/api/customer/auth/check-phone`, `/api/customer/auth/send-otp`, `/api/customer/auth/verify-otp`, `/api/customer/auth/logout` |
| User profile management (view, edit, avatar) | Implemented | `customer_profile_api` (plus `user_profile_api`, `user_update_profile_api`) | `/api/customer/profile` (`GET`, `POST`, `PUT`, `PATCH`) |
| Multiple address management + default selection | Implemented | `customer_addresses_api`, `customer_address_detail_api`, `customer_address_set_default_api` | `/api/customer/addresses`, `/api/customer/addresses/<id>`, `/api/customer/addresses/<id>/set-default` |
| Order and booking history (unified + filtered) | Implemented | `customer_history_api`, `orders_list_api`, `customer_bookings_list_api`, `user_dashboard_api` | `/api/customer/history`, `/api/customer/dashboard`, `/api/customer/ecommerce/orders`, `/api/customer/services/bookings` |

### 1.B E-Commerce Module

| Requirement | Status | Backend Handler(s) | Primary App API Route(s) |
|---|---|---|---|
| Product categories & subcategories | Implemented | `categories_list_api` | `/api/customer/ecommerce/categories` (alias: `/api/ecommerce/categories`) |
| Product listing & details | Implemented | `products_list_api`, `product_detail_api` | `/api/customer/ecommerce/products`, `/api/customer/ecommerce/products/<id>` |
| Product search & filters (`q`, brand, price, rating, stock, sort) | Implemented | `products_list_api` | `/api/customer/ecommerce/products?search=...&brand=...&in_stock=true&sort=...` |
| Add to cart & wishlist | Implemented | `cart_get_api`, `cart_add_api`, `cart_update_api`, `cart_remove_api`, `cart_clear_api`, `wishlist_list_api`, `wishlist_toggle_api`, `wishlist_move_to_cart_api` | `/api/customer/ecommerce/cart*`, `/api/customer/ecommerce/wishlist*` |
| Apply coupon / discount | Implemented | `coupons_list_api`, `coupon_apply_api` | `/api/customer/ecommerce/coupons`, `/api/customer/ecommerce/coupons/apply` |
| Online payment, COD & Wallet checkout | Implemented | `checkout_order_api`, `order_payment_confirm_api` | `/api/customer/ecommerce/checkout`, `/api/customer/ecommerce/orders/<id>/payment/confirm` |
| Order tracking (live timeline & delivery partner) | Implemented | `order_track_api`, `order_detail_api` | `/api/customer/ecommerce/orders/<id>/track`, `/api/customer/ecommerce/orders/<id>` |
| Order cancellation & return requests | Implemented | `order_cancel_api`, `order_return_api`, `customer_returns_list_api`, `customer_return_detail_api` | `/api/customer/ecommerce/orders/<id>/cancel`, `/api/customer/ecommerce/orders/<id>/return`, `/api/customer/ecommerce/returns*` |
| Product ratings & reviews (verified deliveries) | Implemented | `product_review_add_api`, `product_reviews_list_api`, `product_pending_reviews_api` | `/api/customer/ecommerce/products/<id>/review`, `/api/customer/ecommerce/products/<id>/reviews`, `/api/customer/ecommerce/reviews/pending` |

### 1.C Home Services Module

| Requirement | Status | Backend Handler(s) | Primary App API Route(s) |
|---|---|---|---|
| Service categories & subcategories | Implemented | `service_catalog_api`, `categories_with_services_api` | `/api/customer/services/catalog` (alias: `/api/services/catalog`) |
| Service listing & details | Implemented | `services_nearby_api`, `service_detail_api` | `/api/customer/services`, `/api/customer/services/<id>` |
| Service pricing (packages + coupon preview) | Implemented | `service_pricing_api` | `/api/customer/services/<id>/pricing` |
| Select service date & time slot | Implemented | `service_time_slots_api` | `/api/customer/services/time-slots?date=YYYY-MM-DD` |
| Book service with address & coupon support | Implemented | `book_service_with_slot_api` | `/api/customer/services/book-with-slot` (alias: `/api/services/book-with-slot`) |
| Online payment, COD & Wallet | Implemented | `book_service_with_slot_api`, `booking_payment_confirm_api` | `/api/customer/services/bookings/<id>/payment/confirm` |
| Service booking tracking (timeline, OTP & provider) | Implemented | `customer_booking_detail_api`, `customer_booking_track_api` | `/api/customer/services/bookings/<id>/track`, `/api/customer/services/bookings/<id>` |
| Booking cancellation (auto-refunds paid bookings) | Implemented | `customer_booking_cancel_api` | `/api/customer/services/bookings/<id>/cancel` |
| Service ratings & reviews | Implemented | `user_submit_review_api`, `user_pending_reviews_api`, `service_reviews_list_api` | `/api/customer/services/reviews/submit`, `/api/customer/services/reviews/pending`, `/api/customer/services/<id>/reviews` |

### 1.D Common Features & Admin Linkage

| Requirement | Status | Backend / Admin Handler(s) | Route(s) |
|---|---|---|---|
| Push notifications (device registration + inbox + read) | Implemented | `customer_register_device_api`, `customer_notifications_api`, `customer_notifications_read_api` | `/api/customer/notifications/register-device`, `/api/customer/notifications`, `/api/customer/notifications/read` |
| Offers & promotional banners | Implemented | `customer_banners_offers_api` + Admin `portal_banners*` | `/api/customer/offers`, `/api/customer/banners`, React `/super-admin/ecom/banners` |
| Wallet (basic: balance, history, top-up, refunds) | Implemented | `customer_wallet_api`, `customer_wallet_transactions_api`, `customer_wallet_add_money_api` | `/api/customer/wallet`, `/api/customer/wallet/transactions`, `/api/customer/wallet/add-money` |
| Customer support (info, FAQs, tickets, replies) | Implemented | `customer_support_info_api`, `customer_support_tickets_api`, `customer_support_ticket_detail_api`, `customer_support_ticket_reply_api` | `/api/customer/support/info`, `/api/customer/support/tickets*` |
| Feedback & complaints + Admin resolution | Implemented | `customer_feedback_api`, `admin_support_feedback_*`, `portal_support_tickets*` | `/api/customer/feedback*`, `/api/admin/support-feedback*`, React `/super-admin/support` |
| Product & service reviews + Admin moderation | Implemented | `product_review_add_api`, `user_submit_review_api`, `portal_reviews*` | `/api/customer/ecommerce/products/<id>/review`, `/api/customer/services/reviews/submit`, React `/super-admin/reviews` |
| Admin Customer Management (list, search, detail, edit, block/unblock, CSV) | Implemented | `super_admin_customers`, `super_admin_customer_detail`, `super_admin_customer_edit`, `super_admin_customer_toggle`, `super_admin_customer_delete` | `/api/admin/portal/customers*` & React `/super-admin/customers*` |

---

## 2. User / Customer App Flowchart

The flowchart below maps the complete Customer App journey and its cross-module links to the **Admin Panel**, **Delivery Partner App**, and **Service Provider App** (aligned with `Sindhiga Enterprises_flowchart.pdf`).

```mermaid
flowchart TD
    START([START: Customer App Launch]) --> CHK["Check Phone / Send OTP\nPOST /api/customer/auth/send-otp"]
    CHK --> VER["Verify OTP & Login / Auto-Register\nPOST /api/customer/auth/verify-otp"]
    VER --> ACTIVE{"Account Active?"}
    ACTIVE -- "Blocked by Admin" --> BLK["403 Account Blocked"]
    ACTIVE -- "Active (Bearer Token)" --> HOME["Customer Home & Dashboard\nOffers / Banners / Profile / Wallet"]

    %% Section A: Profile & Addresses
    HOME --> PROF["A. Profile & Addresses\nGET/POST /api/customer/profile\nCRUD /api/customer/addresses"]
    PROF --> HIST["Unified Order & Booking History\nGET /api/customer/history"]

    %% Section B: E-Commerce Flow
    HOME --> ECAT["B. Browse Product Categories & Search\nGET /api/customer/ecommerce/categories\nGET /api/customer/ecommerce/products"]
    ECAT --> PDET["Product Details & Reviews\nGET /api/customer/ecommerce/products/:id"]
    PDET --> WISH["Wishlist Toggle / Move to Cart\nPOST /api/customer/ecommerce/wishlist/toggle"]
    PDET --> CART["Add / Update Cart\nPOST /api/customer/ecommerce/cart/add"]
    WISH --> CART
    CART --> COUPON["Apply Coupon\nPOST /api/customer/ecommerce/coupons/apply"]
    COUPON --> PAYM{"Select Address & Payment"}
    PAYM -- "COD / WALLET / ONLINE" --> CHKOUT["Place Order\nPOST /api/customer/ecommerce/checkout"]
    CHKOUT --> ONLP{"Online Payment Pending?"}
    ONLP -- "Yes" --> CONF["Confirm Payment\nPOST .../orders/:id/payment/confirm"]
    ONLP -- "No (COD / Paid)" --> OCONF["Order Confirmed"]
    CONF --> OCONF

    OCONF --> ADM_ORD["Admin Packs & Assigns Delivery Partner"]
    ADM_ORD --> RIDER["Delivery Partner App:\nAccept -> Pickup -> Out for Delivery -> OTP Complete"]
    OCONF --> OTRACK["Track Order & Timeline\nGET .../orders/:id/track"]
    RIDER --> OTRACK

    OCONF --> OCAN{"Cancel Before Pack?\n(PENDING / CONFIRMED)"}
    OCAN -- "Yes" --> OCANC["Cancel Order -> Restore Stock &\nRefund Paid Amount to Wallet"]
    OTRACK --> ODEL{"Delivered?"}
    ODEL -- "Yes" --> ORET["Request Return & Refund\nPOST .../orders/:id/return"]
    ODEL -- "Yes" --> PREV["Submit Product Rating & Review\nPOST .../products/:id/review"]
    ORET --> ADM_RET["Admin Reviews Return -> Wallet Refund"]

    %% Section C: Home Services Flow
    HOME --> SCAT["C. Browse Home Service Categories\nGET /api/customer/services/catalog"]
    SCAT --> SDET["Service Details & Pricing\nGET /api/customer/services/:id\nGET /api/customer/services/:id/pricing"]
    SDET --> SLOT["Select Date, Time Slot & Address\nGET /api/customer/services/time-slots"]
    SLOT --> SBOOK["Book Service (COD / ONLINE / WALLET + Coupon)\nPOST /api/customer/services/book-with-slot"]
    SBOOK --> SPAY{"Online Payment Pending?"}
    SPAY -- "Yes" --> SCONF["Confirm Booking Payment\nPOST .../bookings/:id/payment/confirm"]
    SPAY -- "No" --> BPEND["Booking Pending Assignment"]
    SCONF --> BPEND

    BPEND --> ADM_PROV["Admin Assigns Service Provider"]
    ADM_PROV --> PROV["Service Provider App:\nAccept/Reject -> Heading -> In Progress -> OTP Complete"]
    BPEND --> BTRACK["Track Booking & Timeline\nGET .../bookings/:id/track"]
    PROV --> BTRACK

    BPEND --> BCAN{"Cancel Before Heading?\n(pending / assigned / accepted)"}
    BCAN -- "Yes" --> BCANC["Cancel Booking -> Refund Paid Amount to Wallet"]
    BTRACK --> BDONE{"Completed?"}
    BDONE -- "Yes" --> SREV["Submit Service Rating & Review\nPOST /api/customer/services/reviews/submit"]

    %% Section D: Common Features
    HOME --> NOTIF["D. Push Notifications\nRegister Device / Inbox / Mark Read"]
    HOME --> WAL["Basic Wallet\nBalance / Transactions / Add Money"]
    HOME --> SUP["Support, Feedback & Complaints\nTickets / Replies / Admin Resolution"]
    OCANC --> WAL
    ADM_RET --> WAL
    BCANC --> WAL
    SUP --> ADM_SUP["Admin Responds -> Auto-Notifies Customer"]
    ADM_SUP --> NOTIF
```

---

## 3. Backend Architecture & Data Models

### Key Backend Files
- `myapp/customer_urls.py` — Unified `/api/customer/` URL routing (all endpoints registered **both with and without trailing slashes** for mobile client compatibility).
- `myapp/urls.py` — Root API & portal URL routing (`/api/customer/`, `/api/ecommerce/`, `/api/services/`, `/api/auth/`, `/api/user/`, `/api/admin/`).
- `myapp/customer_views.py` — Section A (OTP Auth, Logout, Profile, Addresses, Unified History), Section D (Push Devices & Notifications, Banners/Offers, Wallet, Support Tickets, Feedback/Complaints), and Admin Support Response endpoints.
- `myapp/customer_services.py` — Shared helpers: atomic `credit_customer_wallet` / `debit_customer_wallet`, `notify_customer`, `promote_default_address`, `serialize_address`, `abs_media_url`, and `paginate_items`.
- `myapp/sindhiga_ecommerce_views.py` — Section B (Categories, Products, Cart, Wishlist, Coupons, Atomic Checkout with `select_for_update`, Order Tracking, Cancellation with stock restore + wallet refund, Returns, Verified Product Reviews).
- `myapp/sindhiga_services_views.py` — Section C (Date-aware Time Slots, Service Catalog, Package + Coupon Pricing, Service Booking with Slot & Coupon, Payment Confirmation, Booking Tracking, Cancellation with wallet refund, Service Reviews).
- `myapp/Api_views.py` — Legacy/shared user endpoints (`check_phone_api`, `user_dashboard_api`, `user_profile_api`, `user_update_profile_api`, `services_nearby_api`, `service_detail_api`, `user_pending_reviews_api`, `user_submit_review_api`).
- `myproject/middleware.py` — `AppApiCorsMiddleware` providing CORS headers & `OPTIONS` preflight for `/api/*` app routes (while keeping `/api/admin/portal/*` strictly same-origin).

### Core Database Models (`myapp/models.py`)
- **Identity & Profile:** `CustomUser` (`role='CUSTOMER'` / `'USER'`), `UserProfile`, `OTPVerification`, `AuthToken`, `CustomerAddress`.
- **E-Commerce:** `ProductCategory`, `ProductSubCategory`, `Product`, `ProductImage`, `Cart`, `Wishlist`, `Coupon`, `ProductOrder`, `OrderItem`, `ReturnRequest`, `ProductReview`.
- **Home Services:** `Category`, `SubCategory`, `QuickService`, `QuickServiceImage`, `ServiceTimeSlot`, `ServiceBooking`, `ServiceReview`.
- **Common Customer Features:** `CustomerWallet`, `CustomerWalletTransaction`, `PromotionalBanner`, `CustomerDeviceToken`, `CustomerNotification`, `SupportFeedbackTicket`, `SupportTicketMessage`.

---

## 4. App API Configuration

### Base URLs
- **Local Development:** `http://127.0.0.1:8000`
- **LAN / Emulator Testing:** `http://192.168.1.36:8000` (Android Emulator: `http://10.0.2.2:8000`)
- **Staging / Production Host:** `https://sindhigaenterprise.brightcodeapp.com`

### Authentication & Headers
- **Auth Scheme:** Token-based Bearer authentication via `AuthToken`.
- **Header:**
  ```http
  Authorization: Bearer <token>
  Content-Type: application/json
  ```
- Token lookup in `_auth_user()` also accepts `Token <token>`, `?token=<token>`, form field `token`, or JSON body `token` / `bearer_token`.
- Blocked users (`is_active=False`) are immediately rejected (`401` on authenticated calls; `403` on OTP send/login).

### Trailing Slash & Payload Compatibility
- All routes under `/api/customer/` work **with or without** a trailing slash (e.g. both `/api/customer/auth/send-otp/` and `/api/customer/auth/send-otp`), preventing Django `APPEND_SLASH` `POST` errors in mobile SDKs.
- Endpoints accept `application/json`, `multipart/form-data` (for profile photos, review images, and support attachments), and `application/x-www-form-urlencoded`.

### CORS Configuration (`myproject/middleware.py` + `myproject/settings.py`)
- `myproject.middleware.AppApiCorsMiddleware` responds to `OPTIONS` preflight requests with `200 OK` and sets:
  - `Access-Control-Allow-Origin: *`
  - `Access-Control-Allow-Methods: GET, POST, PUT, PATCH, DELETE, OPTIONS`
  - `Access-Control-Allow-Headers: Authorization, Content-Type, Accept, Origin, X-Requested-With`
- Excluded for `/api/admin/portal/` so the session-cookie React Admin Portal stays same-origin.

### Standard Response & Error Format
- **Success:** `{"status": "success", ...}` (`200 OK` or `201 Created`)
- **Error:** `{"status": "error", "message": "..."}` with HTTP `400` (validation), `401` (unauthenticated), `403` (blocked / wrong role / unverified review), `404` (not found or cross-user access), `405` (wrong HTTP method), `409` (conflict, e.g. duplicate return request).
- **Pagination Meta:** `{"page": 1, "page_size": 20, "total": N, "total_pages": P, "has_next": bool, "has_previous": bool}`.

---

## 5. Complete Customer / User App API Reference

All endpoints below are available under the unified `/api/customer/` prefix (both `/` and non-`/` forms). Legacy aliases (`/api/ecommerce/...`, `/api/services/...`, `/api/user/...`) remain active.

### Section A: Registration, OTP Auth, Profile, Addresses & History

1. **Check Phone Registration**
   - `POST /api/customer/auth/check-phone` (alias: `/api/auth/check-phone/`)
   - **Body:** `{"mobile": "9876500111", "role": "CUSTOMER"}`
   - **Response (`200`):** `is_registered`, `matches_role`, `user` summary.

2. **Send OTP**
   - `POST /api/customer/auth/send-otp`
   - **Body:** `{"mobile": "9876500111", "purpose": "general"}` (`purpose`: `login` | `signup` | `general`)
   - **Response (`200`):** `mobile`, `otp` (dev/testing), `purpose`, `expires_in_minutes: 10`.

3. **Verify OTP & Login / Auto-Register**
   - `POST /api/customer/auth/verify-otp` (dedicated signup aliases: `/api/customer/auth/otp-signup`, `/api/customer/auth/signup`)
   - **Body:** `{"mobile": "9876500111", "otp": "327403", "name": "Ananya Sen"}` (`name` and `email` are optional)
   - **Response (`200`):** `is_new_user`, `token`, `token_type: "Bearer"`, `user` (`user_id`, `user_code`, `name`, `username`, `email`, `mobile`, `role: "CUSTOMER"`, `wallet_balance`).

4. **Logout (Revoke Token & Deactivate Push Device)**
   - `POST /api/customer/auth/logout` *(Auth required)*
   - **Body:** `{"device_token": "fcm_token"}` *(optional)*

5. **Customer Dashboard Summary**
   - `GET /api/customer/dashboard` (alias: `/api/user/dashboard/`) *(Auth required)*
   - **Response (`200`):** `active_bookings_count`, `completed_bookings_count`, `active_orders_count`, `completed_orders_count`, `total_spent`, `recent_bookings`.

6. **Get / Update Customer Profile**
   - `GET /api/customer/profile` *(Auth required)*
   - `POST | PUT | PATCH /api/customer/profile` *(Auth required; JSON or `multipart/form-data`)*
   - **Fields:** `name` / `first_name` / `last_name`, `email`, `phone_number` (or `mobile` / `phone`, validated 10-digit unique), `city`, `state`, `profile_image`.
   - **Response (`200`):** `profile` including `wallet_balance`, `addresses_count`, `orders_count`, `bookings_count`, `unread_notifications`, `default_address`.

7. **Manage Multiple Addresses**
   - `GET /api/customer/addresses` — List saved addresses *(Auth required)*.
   - `POST /api/customer/addresses` — Add address (`title`, `address_line_1`, `address_line_2`, `city`, `state`, `pincode`, `latitude`, `longitude`, `is_default`) -> `201`.
   - `GET /api/customer/addresses/<address_id>` — Get single address.
   - `POST | PUT | PATCH /api/customer/addresses/<address_id>` — Update address.
   - `DELETE /api/customer/addresses/<address_id>` — Delete address (auto-promotes another address to default if deleted address was default).
   - `POST /api/customer/addresses/<address_id>/set-default` — Set default address.

8. **Unified Order & Booking History**
   - `GET /api/customer/history?type=all&status=&page=1&page_size=20` *(Auth required)*
   - **Query `type`:** `all` | `order` | `booking`.

---

### Section B: E-Commerce Module

| Action | Method & Endpoint | Auth | Notes |
|---|---|---|---|
| Categories & subcategories | `GET /api/customer/ecommerce/categories` | Public | Active categories + product counts |
| Product list, search & filters | `GET /api/customer/ecommerce/products` | Public | Params: `category_id`, `subcategory_id`, `search`/`q`, `brand`, `min_price`, `max_price`, `min_rating`, `in_stock`, `featured`, `sort`, `page` |
| Product detail | `GET /api/customer/ecommerce/products/<product_id>` | Optional | Returns `in_wishlist` & `can_review` when authenticated |
| View cart | `GET /api/customer/ecommerce/cart` | Required | Calculates `subtotal`, `delivery_fee` (₹40 under ₹499, ₹0 at ≥ ₹499), `grand_total` |
| Add to cart | `POST /api/customer/ecommerce/cart/add` | Required | Body: `product_id`, `quantity` |
| Update cart quantity | `POST \| PUT \| PATCH /api/customer/ecommerce/cart/update` | Required | Body: `product_id` or `cart_item_id`, `quantity` (`0` deletes) |
| Remove cart item | `POST \| DELETE /api/customer/ecommerce/cart/remove` | Required | Body/query: `product_id` or `cart_item_id` |
| Clear cart | `POST \| DELETE /api/customer/ecommerce/cart/clear` | Required | Empties customer cart |
| List wishlist | `GET /api/customer/ecommerce/wishlist` | Required | Returns saved wishlist items |
| Toggle wishlist item | `POST /api/customer/ecommerce/wishlist/toggle` | Required | Body: `product_id` |
| Move wishlist to cart | `POST /api/customer/ecommerce/wishlist/move-to-cart` | Required | Body: `product_id` |
| List active coupons | `GET /api/customer/ecommerce/coupons` | Public | Active date-valid coupons within usage limit |
| Apply coupon | `POST /api/customer/ecommerce/coupons/apply` | Optional | Body: `code`, optional `order_amount` (falls back to authenticated cart subtotal) |
| Checkout & place order | `POST /api/customer/ecommerce/checkout` | Required | Body: `address_id` (or default/inline), `payment_method` (`COD` \| `ONLINE` \| `WALLET`), optional `coupon_code`, `transaction_id`, `delivery_notes` |
| Confirm order payment | `POST /api/customer/ecommerce/orders/<order_id>/payment/confirm` | Required | Body: `payment_method` (`ONLINE` \| `WALLET`), `transaction_id` (for `ONLINE`) |
| List customer orders | `GET /api/customer/ecommerce/orders?status=&page=1` | Required | Paginated orders with `can_cancel`, `can_return` |
| Order detail | `GET /api/customer/ecommerce/orders/<order_id>` | Required | Full items, rider details, stage timeline |
| Live order tracking | `GET /api/customer/ecommerce/orders/<order_id>/track` | Required | Dedicated tracking timeline, OTP & delivery partner |
| Cancel order | `POST /api/customer/ecommerce/orders/<order_id>/cancel` | Required | Allowed in `PENDING`/`CONFIRMED`; restores stock & refunds paid orders to wallet |
| Request return & refund | `POST /api/customer/ecommerce/orders/<order_id>/return` | Required | Allowed for `DELIVERED` orders; body: `reason` |
| List return requests | `GET /api/customer/ecommerce/returns` | Required | Paginated return requests |
| Return request detail | `GET /api/customer/ecommerce/returns/<return_id>` | Required | Single return status & refund info |
| Submit product review | `POST /api/customer/ecommerce/products/<product_id>/review` | Required | Verified `DELIVERED` purchases only; body: `rating` (1–5), `review_text` |
| List product reviews | `GET /api/customer/ecommerce/products/<product_id>/reviews` | Public | Paginated reviews & 1–5 star rating breakdown |
| Pending product reviews | `GET /api/customer/ecommerce/reviews/pending` | Required | Delivered items not yet reviewed |

---

### Section C: Home Services Module

| Action | Method & Endpoint | Auth | Notes |
|---|---|---|---|
| Service catalog (categories + subcategories) | `GET /api/customer/services/catalog` | Public | Active `quick_service` & `both` categories; optional `lat`, `lng`, `radius` (≤ 10 km) |
| Browse / filter services | `GET /api/customer/services` | Public | Params: `category_id`, `subcategory_id`, `search`/`q`, `city`, `state`, `lat`, `lng`, `radius` (≤ 10 km), `sort`, `page` |
| Service details | `GET /api/customer/services/<service_id>` | Public | Packages, inclusions, exclusions, service & vendor reviews |
| Service pricing quote | `GET /api/customer/services/<service_id>/pricing` | Public | Params: `package_name` / `package_index`, `coupon_code` |
| Date-aware time slots | `GET /api/customer/services/time-slots?date=YYYY-MM-DD` | Public | Marks past slots for today as `available: false` |
| Book service with slot | `POST /api/customer/services/book-with-slot` | Required | Body: `service_id`, `booking_date`, `time_slot_id` (or `time_slot`), optional `address_id`, `lat`/`lng`, `package_name`, `coupon_code`, `payment_method` (`COD`\|`ONLINE`\|`WALLET`), `transaction_id`, `customer_notes` (enforces ≤ 10 km when GPS coordinates exist) |
| Confirm booking payment | `POST /api/customer/services/bookings/<booking_id>/payment/confirm` | Required | Body: `payment_method` (`ONLINE` \| `WALLET`), `transaction_id` |
| List my service bookings | `GET /api/customer/services/bookings?tab=all&page=1` | Required | `tab`: `all` \| `pending` \| `active` \| `completed` \| `cancelled` |
| Booking detail | `GET /api/customer/services/bookings/<booking_id>` | Required | Full booking, assigned provider & timeline |
| Live booking tracking | `GET /api/customer/services/bookings/<booking_id>/track` | Required | Dedicated tracking timeline, OTP & assigned provider |
| Cancel service booking | `POST /api/customer/services/bookings/<booking_id>/cancel` | Required | Allowed in `pending`/`assigned`/`accepted`; refunds paid bookings to wallet |
| Submit service review | `POST /api/customer/services/reviews/submit` | Required | Completed bookings only; JSON or `multipart` (`booking_id`, `rating`, `title`, `comment`, `image`) |
| Pending service reviews | `GET /api/customer/services/reviews/pending` | Required | Completed bookings awaiting review |
| List service reviews | `GET /api/customer/services/<service_id>/reviews` | Public | Paginated reviews & 1–5 star rating breakdown |

---

### Section D: Common Features & Admin Support Linkage

| Action | Method & Endpoint | Auth | Notes |
|---|---|---|---|
| Register push device | `POST /api/customer/notifications/register-device` | Required | Body: `token` (or `fcm_token`), `platform` (`android`\|`ios`\|`web`), `device_id` |
| List notifications | `GET /api/customer/notifications?unread_only=false&type=&page=1` | Required | Returns `unread_count` & paginated notifications |
| Mark notification(s) read | `POST /api/customer/notifications/read` | Required | Body: `notification_id` or `mark_all=true` |
| Offers & promotional banners | `GET /api/customer/offers?banner_type=` | Public | Alias: `/api/customer/banners`; returns `banners`, `offers`, `featured_deals` |
| Wallet summary | `GET /api/customer/wallet` | Required | Balance, `total_credited`, `total_spent`, `recent_transactions` |
| Wallet transactions | `GET /api/customer/wallet/transactions?type=&page=1` | Required | `type`: `credit` \| `debit` \| `refund` |
| Add money to wallet | `POST /api/customer/wallet/add-money` | Required | Body: `amount` (₹1–₹100,000), optional `reference_id` -> `201` |
| Support contact & FAQs | `GET /api/customer/support/info` | Public | Returns support email, phone, hours, categories & FAQs |
| Create / list support tickets | `GET \| POST /api/customer/support/tickets` | Required | Supports attachment upload; optional `order_id` / `booking_id` |
| Ticket detail & thread | `GET /api/customer/support/tickets/<ticket_number>` | Required | Alias: `/api/customer/feedback/<ticket_number>` |
| Reply to ticket | `POST /api/customer/support/tickets/<ticket_number>/reply` | Required | Body: `message`, optional `attachment` |
| Submit / list feedback & complaints | `GET \| POST /api/customer/feedback` | Required | `ticket_type`: `feedback` \| `complaint`, optional `rating` (1–5) |
| Admin list support/feedback | `GET /api/admin/support-feedback` | Admin | Query: `ticket_type`, `status`, `customer_id` |
| Admin respond / resolve ticket | `POST /api/admin/support-feedback/<ticket_number>/respond` | Admin | Body: `status` (`open`\|`in_progress`\|`resolved`\|`closed`), `admin_response` (auto-notifies customer) |

---

## 6. Verification Commands

Run from the repository root (`Sindhiga_enterprice_react/`):

```powershell
.\env\Scripts\python.exe tools\verify_routes.py
.\env\Scripts\python.exe manage.py check
.\env\Scripts\python.exe manage.py makemigrations --check --dry-run
.\env\Scripts\python.exe manage.py test myapp.tests_customer_api --verbosity=2
```
