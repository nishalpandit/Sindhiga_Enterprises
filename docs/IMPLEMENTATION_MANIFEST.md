# Implementation manifest

Original archive SHA-256: `430a5b8d86ce7bb6e3bf287c15ee5581906979649e9b93ea3deebc996ad6c3de`.

Historical migration files preserved: 64; byte differences or missing: 0.

The following lists describe actual source changes against the original ZIP, not successful runtime tests.

## Approved React scope

36 canonical routes: `/super-admin/` plus the relative route below. `:id` denotes a route parameter. The root and existing compatibility aliases redirect without creating business pages.

- `/super-admin/login`
- `/super-admin/dashboard`
- `/super-admin/customers`
- `/super-admin/customers/:id`
- `/super-admin/ecom/categories`
- `/super-admin/ecom/categories/create`
- `/super-admin/ecom/categories/:id/edit`
- `/super-admin/ecom/subcategories/create`
- `/super-admin/ecom/subcategories/:id/edit`
- `/super-admin/ecom/products`
- `/super-admin/ecom/products/create`
- `/super-admin/ecom/products/:id/edit`
- `/super-admin/ecom/orders`
- `/super-admin/ecom/orders/:id`
- `/super-admin/ecom/coupons`
- `/super-admin/ecom/coupons/create`
- `/super-admin/ecom/coupons/:id/edit`
- `/super-admin/ecom/returns`
- `/super-admin/services/categories`
- `/super-admin/services/categories/create`
- `/super-admin/services/categories/:id/edit`
- `/super-admin/services/catalog`
- `/super-admin/services/catalog/create`
- `/super-admin/services/catalog/:id/edit`
- `/super-admin/services/providers`
- `/super-admin/services/bookings`
- `/super-admin/services/time-slots`
- `/super-admin/services/time-slots/create`
- `/super-admin/services/time-slots/:id/edit`
- `/super-admin/delivery/partners`
- `/super-admin/delivery/assignments`
- `/super-admin/delivery/tracking`
- `/super-admin/payments`
- `/super-admin/commissions`
- `/super-admin/payouts`
- `/super-admin/reports`

## Scoped JSON API inventory

All paths use `/api/admin/portal/`. These are new scoped adapters around existing handlers, not 61 newly invented business operations. Session-based superuser authorization and CSRF apply. POST is form/multipart unless stated otherwise. GET read responses use `{status: "success", data: {...}}` for approved fields only, with `items`, `page`, `pages`, `total` for existing paginated contexts. Login/session/logout have separate response keys. CSV reports use existing export response. Ordinary mutations return status/message; dispatch returns existing JSON status/message and assignment/booking status. Blocked writes return 409.

| Path | Method | Handler | Behavior |
|---|---|---|---|
| `auth/session/` | GET | `session` | New session-only auth adapter; no mobile token exposure. |
| `auth/login/` | POST | `sign_in` | New session-only auth adapter; no mobile token exposure. |
| `auth/logout/` | POST | `sign_out` | New session-only auth adapter; no mobile token exposure. |
| `dashboard/` | GET | `super_admin_dashboard` | Existing HTML handler adapted to JSON. |
| `customers/` | GET | `super_admin_customers` | Existing HTML handler adapted to JSON. |
| `customers/&lt;int:user_id&gt;/` | GET | `super_admin_customer_detail` | Existing HTML handler adapted to JSON. |
| `customers/&lt;int:user_id&gt;/toggle/` | POST | `super_admin_customer_toggle` | Existing HTML handler adapted to JSON. |
| `ecom/categories/` | GET | `super_admin_ecom_categories` | Existing HTML handler adapted to JSON. |
| `ecom/categories/create/` | GET / POST | `super_admin_ecom_category_create` | Existing HTML handler adapted to JSON. |
| `ecom/categories/&lt;int:cat_id&gt;/edit/` | GET / POST | `super_admin_ecom_category_edit` | Existing HTML handler adapted to JSON. |
| `ecom/categories/&lt;int:cat_id&gt;/delete/` | POST | `super_admin_ecom_category_delete` | Existing HTML handler adapted to JSON. |
| `ecom/subcategories/create/` | GET / POST | `super_admin_ecom_subcategory_create` | Existing HTML handler adapted to JSON. |
| `ecom/subcategories/&lt;int:sub_id&gt;/edit/` | GET / POST | `super_admin_ecom_subcategory_edit` | Existing HTML handler adapted to JSON. |
| `ecom/subcategories/&lt;int:sub_id&gt;/delete/` | POST | `super_admin_ecom_subcategory_delete` | Existing HTML handler adapted to JSON. |
| `ecom/products/` | GET | `super_admin_ecom_products` | Existing HTML handler adapted to JSON. |
| `ecom/products/create/` | GET / POST | `super_admin_ecom_product_create` | Existing HTML handler adapted to JSON. |
| `ecom/products/&lt;int:product_id&gt;/edit/` | GET / POST | `super_admin_ecom_product_edit` | Existing HTML handler adapted to JSON. |
| `ecom/products/&lt;int:product_id&gt;/stock/` | POST | `super_admin_ecom_product_stock` | Existing HTML handler adapted to JSON. |
| `ecom/products/&lt;int:product_id&gt;/delete/` | POST | `super_admin_ecom_product_delete` | Existing HTML handler adapted to JSON. |
| `ecom/orders/` | GET | `super_admin_ecom_orders` | Existing HTML handler adapted to JSON. |
| `ecom/orders/&lt;int:order_id&gt;/` | GET | `super_admin_ecom_order_detail` | Existing HTML handler adapted to JSON. |
| `ecom/orders/&lt;int:order_id&gt;/pack/` | POST | `super_admin_ecom_order_pack` | Existing HTML handler adapted to JSON. |
| `ecom/orders/&lt;int:order_id&gt;/cancel/` | POST | `super_admin_ecom_order_cancel` | Blocked pending financial or cancellation rule (409). |
| `ecom/coupons/` | GET | `super_admin_ecom_coupons` | Existing HTML handler adapted to JSON. |
| `ecom/coupons/create/` | GET / POST | `super_admin_ecom_coupon_create` | Existing HTML handler adapted to JSON. |
| `ecom/coupons/&lt;int:coupon_id&gt;/edit/` | GET / POST | `super_admin_ecom_coupon_edit` | Existing HTML handler adapted to JSON. |
| `ecom/coupons/&lt;int:coupon_id&gt;/toggle/` | POST | `super_admin_ecom_coupon_toggle` | Existing HTML handler adapted to JSON. |
| `ecom/coupons/&lt;int:coupon_id&gt;/delete/` | POST | `super_admin_ecom_coupon_delete` | Existing HTML handler adapted to JSON. |
| `ecom/returns/` | GET | `super_admin_ecom_returns` | Existing HTML handler adapted to JSON. |
| `ecom/returns/&lt;int:return_id&gt;/&lt;str:action&gt;/` | POST | `super_admin_ecom_return_action` | Approval only for REQUESTED; rejection/refund blocked (409). |
| `services/categories/` | GET | `super_admin_service_categories` | Existing HTML handler adapted to JSON. |
| `services/categories/create/` | GET / POST | `super_admin_service_category_create` | Existing HTML handler adapted to JSON. |
| `services/categories/&lt;int:cat_id&gt;/edit/` | GET / POST | `super_admin_service_category_edit` | Existing HTML handler adapted to JSON. |
| `services/categories/&lt;int:cat_id&gt;/toggle/` | POST | `super_admin_service_category_toggle` | Existing HTML handler adapted to JSON. |
| `services/categories/&lt;int:cat_id&gt;/delete/` | POST | `super_admin_service_category_delete` | Existing HTML handler adapted to JSON. |
| `services/catalog/` | GET | `super_admin_service_catalog` | Existing HTML handler adapted to JSON. |
| `services/catalog/create/` | GET / POST | `super_admin_service_catalog_create` | Existing HTML handler adapted to JSON. |
| `services/catalog/&lt;int:service_id&gt;/edit/` | GET / POST | `super_admin_service_catalog_edit` | Existing HTML handler adapted to JSON. |
| `services/catalog/&lt;int:service_id&gt;/toggle/` | POST | `super_admin_service_catalog_toggle` | Existing HTML handler adapted to JSON. |
| `services/catalog/&lt;int:service_id&gt;/delete/` | POST | `super_admin_service_catalog_delete` | Existing HTML handler adapted to JSON. |
| `services/providers/` | GET | `super_admin_service_providers` | Existing HTML handler adapted to JSON. |
| `services/providers/&lt;int:user_id&gt;/toggle/` | POST | `super_admin_service_provider_toggle` | Existing HTML handler adapted to JSON. |
| `services/bookings/` | GET | `super_admin_service_bookings` | Existing HTML handler adapted to JSON. |
| `services/bookings/&lt;int:booking_id&gt;/assign/` | POST | `super_admin_service_booking_assign` | Guarded existing admin_assign_service_provider_api. |
| `services/bookings/&lt;int:booking_id&gt;/cancel/` | POST | `super_admin_service_booking_cancel` | Blocked pending financial or cancellation rule (409). |
| `services/time-slots/` | GET | `super_admin_service_time_slots` | Existing HTML handler adapted to JSON. |
| `services/time-slots/create/` | GET / POST | `super_admin_service_time_slot_create` | Existing HTML handler adapted to JSON. |
| `services/time-slots/&lt;int:slot_id&gt;/edit/` | GET / POST | `super_admin_service_time_slot_edit` | Existing HTML handler adapted to JSON. |
| `services/time-slots/&lt;int:slot_id&gt;/toggle/` | POST | `super_admin_service_time_slot_toggle` | Existing HTML handler adapted to JSON. |
| `services/time-slots/&lt;int:slot_id&gt;/delete/` | POST | `super_admin_service_time_slot_delete` | Existing HTML handler adapted to JSON. |
| `delivery/partners/` | GET | `super_admin_delivery_partners` | Existing HTML handler adapted to JSON. |
| `delivery/partners/&lt;int:partner_id&gt;/verify/` | POST | `super_admin_delivery_partner_verify` | Existing HTML handler adapted to JSON. |
| `delivery/partners/&lt;int:partner_id&gt;/toggle/` | POST | `super_admin_delivery_partner_toggle` | Existing HTML handler adapted to JSON. |
| `delivery/assignments/` | GET | `super_admin_delivery_assignments` | Existing HTML handler adapted to JSON. |
| `delivery/assignments/&lt;int:order_id&gt;/` | POST | `super_admin_delivery_assign` | Guarded existing admin_assign_delivery_partner_api. |
| `delivery/tracking/` | GET | `super_admin_delivery_tracking` | Read existing model delivery stages; includes ASSIGNED and PICKED_UP. |
| `payments/` | GET | `super_admin_payments` | Existing HTML handler adapted to JSON. |
| `commissions/` | GET / POST | `super_admin_commissions` | Read only; POST blocked (409). |
| `payouts/` | GET | `super_admin_payouts` | Existing HTML handler adapted to JSON. |
| `payouts/&lt;int:payout_id&gt;/&lt;str:action&gt;/` | POST | `super_admin_payout_action` | Blocked pending financial or cancellation rule (409). |
| `reports/` | GET | `super_admin_reports` | Existing HTML handler adapted to JSON. |

## Removed admin templates (38)

Includes the 23 Not Approved and 15 Verify templates. Exclusion from this development frontend does not authorize deleting all associated backend models.

- `templates/superadmin/bid_form.html`
- `templates/superadmin/bid_plans.html`
- `templates/superadmin/bids.html`
- `templates/superadmin/category_form.html`
- `templates/superadmin/cms_branding.html`
- `templates/superadmin/cms_card_form.html`
- `templates/superadmin/cms_categories.html`
- `templates/superadmin/cms_featured_projects.html`
- `templates/superadmin/cms_hero.html`
- `templates/superadmin/cms_landing_overview.html`
- `templates/superadmin/cms_locations.html`
- `templates/superadmin/cms_manager.html`
- `templates/superadmin/cms_packages.html`
- `templates/superadmin/cms_quick_services.html`
- `templates/superadmin/cms_testimonials.html`
- `templates/superadmin/cms_transform_video_form.html`
- `templates/superadmin/cms_transform_videos.html`
- `templates/superadmin/cms_why_choose.html`
- `templates/superadmin/cms_why_choose_form.html`
- `templates/superadmin/dispute_detail.html`
- `templates/superadmin/disputes.html`
- `templates/superadmin/job_bids.html`
- `templates/superadmin/job_form.html`
- `templates/superadmin/jobs.html`
- `templates/superadmin/kyc.html`
- `templates/superadmin/location_form.html`
- `templates/superadmin/messages.html`
- `templates/superadmin/qs_form.html`
- `templates/superadmin/quick_services.html`
- `templates/superadmin/settings.html`
- `templates/superadmin/state_form.html`
- `templates/superadmin/subcategory_form.html`
- `templates/superadmin/subscription_form.html`
- `templates/superadmin/subscriptions.html`
- `templates/superadmin/user_form.html`
- `templates/superadmin/user_manager.html`
- `templates/superadmin/vendor_form.html`
- `templates/superadmin/vendors.html`

## Removed legacy URL registrations

28 original path/handler pairs are no longer present; route aliases are counted separately.

- `api/jobs` → `Api_views.browse_jobs_api`
- `api/jobs/` → `Api_views.browse_jobs_api`
- `api/jobs/browse` → `Api_views.browse_jobs_api`
- `api/jobs/browse/` → `Api_views.browse_jobs_api`
- `api/user/jobs` → `Api_views.get_user_jobs_api`
- `api/user/jobs/` → `Api_views.get_user_jobs_api`
- `api/user/jobs/<int:job_id>/complete` → `Api_views.user_mark_job_complete_api`
- `api/user/jobs/<int:job_id>/complete/` → `Api_views.user_mark_job_complete_api`
- `api/user/jobs/<int:job_id>/images` → `Api_views.user_job_images_list_api`
- `api/user/jobs/<int:job_id>/images/` → `Api_views.user_job_images_list_api`
- `api/user/jobs/<int:job_id>/images/<int:image_id>` → `Api_views.user_job_image_delete_api`
- `api/user/jobs/<int:job_id>/images/<int:image_id>/` → `Api_views.user_job_image_delete_api`
- `api/user/jobs/<int:job_id>/images/<int:image_id>/delete` → `Api_views.user_job_image_delete_api`
- `api/user/jobs/<int:job_id>/images/<int:image_id>/delete/` → `Api_views.user_job_image_delete_api`
- `api/user/jobs/<int:job_id>/images/upload` → `Api_views.user_job_images_upload_api`
- `api/user/jobs/<int:job_id>/images/upload/` → `Api_views.user_job_images_upload_api`
- `api/user/jobs/<int:job_id>/proof` → `Api_views.user_view_completion_proof_api`
- `api/user/jobs/<int:job_id>/proof/` → `Api_views.user_view_completion_proof_api`
- `api/user/jobs/create` → `Api_views.user_post_job_api`
- `api/user/jobs/create/` → `Api_views.user_post_job_api`
- `api/user/post-job` → `Api_views.user_post_job_api`
- `api/user/post-job/` → `Api_views.user_post_job_api`
- `api/vendor/jobs` → `Api_views.vendor_jobs_api`
- `api/vendor/jobs/` → `Api_views.vendor_jobs_api`
- `api/vendor/jobs/<int:job_id>/submit-proof` → `Api_views.vendor_submit_completion_proof_api`
- `api/vendor/jobs/<int:job_id>/submit-proof/` → `Api_views.vendor_submit_completion_proof_api`
- `api/vendor/selected-jobs` → `Api_views.vendor_selected_jobs_api`
- `api/vendor/selected-jobs/` → `Api_views.vendor_selected_jobs_api`

## Removed definitions: `myapp/Api_views.py` (29)

- `_serialize_bid_detail`
- `bid_action_api`
- `bid_detail_api`
- `bid_withdraw_api`
- `bids_create_api`
- `bids_list_api`
- `browse_jobs_api`
- `credit_balance_api`
- `credit_claim_bonus_api`
- `credit_plans_api`
- `credit_purchase_api`
- `credit_summary_api`
- `credit_transactions_api`
- `get_job_bids_api`
- `get_user_jobs_api`
- `handle_bid_action_api`
- `job_bids_api`
- `user_job_image_delete_api`
- `user_job_images_list_api`
- `user_job_images_upload_api`
- `user_mark_job_complete_api`
- `user_post_job_api`
- `user_view_completion_proof_api`
- `vendor_bid_detail_api`
- `vendor_bids_api`
- `vendor_jobs_api`
- `vendor_selected_jobs_api`
- `vendor_send_quotation_api`
- `vendor_submit_completion_proof_api`

## Removed definitions: `myapp/super_admin_views.py` (103)

- `_build_vendors_metadata_map`
- `_get_area_admin_states`
- `sa_required`
- `super_admin_area_admin_create`
- `super_admin_area_admin_delete`
- `super_admin_area_admin_edit`
- `super_admin_area_admin_toggle`
- `super_admin_area_admins`
- `super_admin_bid_create`
- `super_admin_bid_delete`
- `super_admin_bid_edit`
- `super_admin_bid_plan_create`
- `super_admin_bid_plan_delete`
- `super_admin_bid_plan_edit`
- `super_admin_bid_plan_toggle`
- `super_admin_bid_plans`
- `super_admin_bid_settings_update`
- `super_admin_bids`
- `super_admin_categories`
- `super_admin_category_create`
- `super_admin_category_delete`
- `super_admin_category_edit`
- `super_admin_check`
- `super_admin_dashboard`
- `super_admin_dispute_detail`
- `super_admin_disputes`
- `super_admin_job_bids`
- `super_admin_job_create`
- `super_admin_job_delete`
- `super_admin_job_edit`
- `super_admin_jobs`
- `super_admin_kyc`
- `super_admin_kyc_approve`
- `super_admin_kyc_reject`
- `super_admin_landing_branding`
- `super_admin_landing_featured_project_create`
- `super_admin_landing_featured_project_delete`
- `super_admin_landing_featured_project_edit`
- `super_admin_landing_featured_project_toggle`
- `super_admin_landing_featured_projects`
- `super_admin_landing_hero`
- `super_admin_landing_overview`
- `super_admin_landing_package_create`
- `super_admin_landing_package_delete`
- `super_admin_landing_package_edit`
- `super_admin_landing_package_toggle`
- `super_admin_landing_packages`
- `super_admin_landing_quick_service_create`
- `super_admin_landing_quick_service_delete`
- `super_admin_landing_quick_service_edit`
- `super_admin_landing_quick_service_toggle`
- `super_admin_landing_quick_services`
- `super_admin_landing_testimonial_create`
- `super_admin_landing_testimonial_delete`
- `super_admin_landing_testimonial_edit`
- `super_admin_landing_testimonial_toggle`
- `super_admin_landing_testimonials`
- `super_admin_landing_transform_section_save`
- `super_admin_landing_transform_video_create`
- `super_admin_landing_transform_video_delete`
- `super_admin_landing_transform_video_edit`
- `super_admin_landing_transform_video_toggle`
- `super_admin_landing_transform_videos`
- `super_admin_landing_why_choose`
- `super_admin_landing_why_choose_create`
- `super_admin_landing_why_choose_delete`
- `super_admin_landing_why_choose_edit`
- `super_admin_landing_why_choose_section_save`
- `super_admin_landing_why_choose_toggle`
- `super_admin_location_create`
- `super_admin_location_delete`
- `super_admin_location_edit`
- `super_admin_locations`
- `super_admin_login_view`
- `super_admin_manual_bid_grant`
- `super_admin_message_delete`
- `super_admin_messages`
- `super_admin_payout_approve`
- `super_admin_payout_reject`
- `super_admin_payouts`
- `super_admin_qs_create`
- `super_admin_qs_delete`
- `super_admin_qs_edit`
- `super_admin_quick_services`
- `super_admin_settings`
- `super_admin_state_create`
- `super_admin_state_delete`
- `super_admin_state_edit`
- `super_admin_subcategory_create`
- `super_admin_subcategory_delete`
- `super_admin_subcategory_edit`
- `super_admin_subscription_create`
- `super_admin_subscription_delete`
- `super_admin_subscriptions`
- `super_admin_user_create`
- `super_admin_user_delete`
- `super_admin_user_edit`
- `super_admin_user_toggle`
- `super_admin_users`
- `super_admin_vendor_create`
- `super_admin_vendor_delete`
- `super_admin_vendor_edit`
- `super_admin_vendors`

## Removed definitions: `myapp/admin.py` (13)

- `BidAdmin`
- `DisputeMessageAdmin`
- `DisputeMessageInline`
- `DisputeTicketAdmin`
- `FeaturedProjectCardAdmin`
- `HeroSectionAdmin`
- `JobAdmin`
- `JobCompletionProofAdmin`
- `PackageCardAdmin`
- `QuickServiceCardAdmin`
- `SiteBrandingAdmin`
- `TestimonialAdmin`
- `TrustMetricAdmin`

## Other changes / retained dependencies

- Built-in Django Bid and Subscription registrations removed; shared VendorProfile and GlobalSettings admin forms omit bid-specific settings. The old unregistered `super_admin_views.py` module is removed.
- Product publish checkbox uses model-declared `draft` instead of invalid `inactive`; unchecked edits preserve `out_of_stock` when applicable. Stock updates do not invent automatic availability rules.
- `react_admin_api.py` implements explicit context selection, JSON serialization, form validation, transaction wrapping, method restrictions and CSRF-protected session mutations.
- `private_media.py` restricts KYC and delivery identity documents to active superusers or their recorded owner, using existing session/header authentication. Actual mobile download compatibility and reverse-proxy protection require tests.
- Existing mobile models, migrations, mixed wallet and job settlement helpers and customer/provider/delivery routes retained where dependencies are unresolved. The legacy CMS seed command remains in source and must not be run during fresh setup. No bid or credit operations are exposed in React. External consumers have not been verified.
- Existing old Django panel, approved templates and essential static assets retained. Original archive is not modified. No historical database or uploaded media included in the delivery.
- Development-only bootstrap and new local admin command; no default password or production database connection. No new schema migration.

## Migration integrity

Changed or missing original migration files: None.
