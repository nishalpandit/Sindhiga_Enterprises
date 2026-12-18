Multi-Vendor E-Commerce Vendor App API Documentation
Base URL: https://sindhigaenterprise.brightcodeapp.com (local: http://127.0.0.1:8000)

Important Architecture Note:
- E-Commerce Vendor features share the SAME unified Vendor / Service Provider account, OTP Login, Profile, KYC, and Wallet (role: SERVICE_PROVIDER or VENDOR).
- There is NO separate Seller login or signup API. During OTP signup (/api/vendor/otp-signup/) or anytime via Profile (/api/provider/profile/), the partner selects one of:
  1. service_provider (Home Services only: is_service_provider=true, is_ecom_vendor=false)
  2. ecom_vendor (E-Commerce Seller only: is_service_provider=false, is_ecom_vendor=true)
  3. both (Service Provider + E-Commerce Vendor: is_service_provider=true, is_ecom_vendor=true)
- Calling /api/vendor/ecommerce/* requires Authorization: Bearer <token> from OTP Login AND is_ecom_vendor=true (returns 403 otherwise).
- Vendor-added or edited products enter approval_status='pending' (status='pending_approval') until approved by Super Admin. Stock updates preserve existing approval.
- Combined customer checkouts automatically split into per-vendor SellerOrders (ORD-...-S1, ORD-...-S2) supporting 3rd-party courier tracking, self-delivery, or platform delivery fallback.


====================================================================
SECTION A: PARTNER MODE SELECTION (UNIFIED OTP AUTH & PROFILE)
====================================================================

API: Vendor / Service Provider OTP Signup (with Partner Mode Selection)
url: http://127.0.0.1:8000/api/vendor/otp-signup/
method: POST
status: 201
params:
mobile: 9811111111
otp: 767948
name: Arun Seller
dob: 15-05-1995 (dd-mm-yyyy)
company_name: Spark Electricals
city: Ranchi (optional if location provided)
location: Ranchi (optional if city provided)
address: 12 Main Rd, Ranchi (optional)
partner_mode: both (optional: service_provider | ecom_vendor | both; default: service_provider)
is_service_provider: true (optional boolean alternative to partner_mode)
is_ecom_vendor: true (optional boolean alternative to partner_mode)
email: vendor@elecmart.test (optional)
experience: 0 (optional)
id_type: aadhaar (optional: aadhaar | pan | voter_id | driving_license | passport)
id_proof: AADHAAR-123456 (optional)
id_document_front: <file> (optional multipart file)
id_document_back: <file> (optional multipart file)
business_license: <file> (optional multipart file)
response:
{
  "status": "success",
  "message": "Service provider 'Spark Electricals' registered successfully. Your profile is under verification by admins.",
  "token": "44b1c460e07cb6648b0194ea3be1d9948e4e0909f98b9abf",
  "token_type": "Bearer",
  "role": "SERVICE_PROVIDER",
  "vendor": {
    "id": "VEN014",
    "vendor_id": 14,
    "vendor_code": "VEN014",
    "user_id": 33,
    "name": "Arun Seller",
    "company_name": "Spark Electricals",
    "contact": "9811111111",
    "mobile": "9811111111",
    "email": "",
    "location": "Ranchi",
    "address": "—",
    "vendor_type": "company",
    "experience": 0,
    "dob": "1995-05-15",
    "gender": "",
    "id_proof": "",
    "about": "",
    "image": "",
    "profile_image": "",
    "is_service_provider": true,
    "is_ecom_vendor": true,
    "partner_modes": [
      "service_provider",
      "ecom_vendor"
    ],
    "role": "SERVICE_PROVIDER"
  }
}

API: Unified OTP Login (Returns Vendor Modes)
url: http://127.0.0.1:8000/api/auth/otp-login/
method: POST
status: 200
params:
mobile: 9811111111
otp: 938307
role: SERVICE_PROVIDER
response:
{
  "status": "success",
  "message": "Welcome back, Arun Seller!",
  "role": "SERVICE_PROVIDER",
  "token": "44b1c460e07cb6648b0194ea3be1d9948e4e0909f98b9abf",
  "token_type": "Bearer",
  "is_verified": false,
  "user": {
    "id": "VEN014",
    "user_id": 33,
    "name": "Arun Seller",
    "username": "ven_9811111111",
    "email": "",
    "mobile": "9811111111",
    "role": "SERVICE_PROVIDER",
    "vendor_id": 14,
    "vendor_code": "VEN014",
    "company_name": "Spark Electricals",
    "is_service_provider": true,
    "is_ecom_vendor": true,
    "partner_modes": [
      "service_provider",
      "ecom_vendor"
    ]
  },
  "kyc_status": "not_submitted"
}

API: Get Provider / E-Commerce Vendor Profile & Capabilities
url: http://127.0.0.1:8000/api/provider/profile/
method: GET
status: 200
headers:
Authorization: Bearer <token>
response:
{
  "status": "success",
  "provider": {
    "id": 14,
    "name": "Arun Seller",
    "business_name": "Spark Electricals",
    "email": "",
    "phone": "9811111111",
    "city": "Ranchi",
    "latitude": null,
    "longitude": null,
    "service_radius_km": 10.0,
    "experience_years": 0,
    "bio": "",
    "image": null,
    "profile_image": null,
    "is_verified": false,
    "is_available": true,
    "is_service_provider": true,
    "is_ecom_vendor": true,
    "partner_modes": [
      "service_provider",
      "ecom_vendor"
    ],
    "kyc_status": "not_submitted",
    "rating": 4.8,
    "role": "SERVICE_PROVIDER"
  }
}

API: Switch or Enable Partner Modes (Service Provider / E-Commerce Vendor / Both)
url: http://127.0.0.1:8000/api/provider/profile/
method: POST
status: 200
headers:
Authorization: Bearer <token>
params:
partner_mode: both (optional: service_provider | ecom_vendor | both)
is_service_provider: true (optional boolean if partner_mode omitted)
is_ecom_vendor: true (optional boolean if partner_mode omitted)
business_name: Spark Electricals (optional)
city: Ranchi (optional)
latitude: 23.3441 (optional)
longitude: 85.3096 (optional)
response:
{
  "status": "success",
  "message": "Provider profile updated successfully",
  "image": null,
  "latitude": null,
  "longitude": null,
  "service_radius_km": 10.0,
  "is_service_provider": true,
  "is_ecom_vendor": true,
  "partner_modes": [
    "service_provider",
    "ecom_vendor"
  ]
}


====================================================================
SECTION B: VENDOR E-COMMERCE DASHBOARD & CATEGORIES
====================================================================

API: Vendor E-Commerce Dashboard
url: http://127.0.0.1:8000/api/vendor/ecommerce/dashboard/
method: GET
status: 200
headers:
Authorization: Bearer <token>
response:
{
  "status": "success",
  "vendor": {
    "id": "VEN014",
    "vendor_id": 14,
    "vendor_code": "VEN014",
    "user_id": 33,
    "name": "Arun Seller",
    "company_name": "Spark Electricals",
    "contact": "9811111111",
    "mobile": "9811111111",
    "email": "",
    "location": "Ranchi",
    "city": "Ranchi",
    "state": "",
    "address": "",
    "vendor_type": "company",
    "experience": 0,
    "dob": "1995-05-15",
    "gender": "",
    "id_proof": "",
    "employee_code": "",
    "employee_details": "",
    "latitude": null,
    "longitude": null,
    "about": "",
    "image": "",
    "profile_image": "",
    "rating": 0.0,
    "kyc_status": "not_submitted",
    "registered_date": "2026-12-18 13:36:59",
    "is_online": true,
    "is_service_provider": true,
    "is_ecom_vendor": true,
    "partner_modes": [
      "service_provider",
      "ecom_vendor"
    ],
    "role": "SERVICE_PROVIDER"
  },
  "partner_modes": [
    "service_provider",
    "ecom_vendor"
  ],
  "summary": {
    "products": {
      "total": 1,
      "active": 1,
      "pending_approval": 0,
      "rejected": 0,
      "out_of_stock": 0
    },
    "orders": {
      "total": 1,
      "pending": 0,
      "confirmed": 0,
      "packed": 0,
      "shipped": 0,
      "delivered": 1,
      "cancelled": 0
    },
    "wallet": {
      "available_balance": 250.0,
      "total_earned": 450.0,
      "total_withdrawn": 200.0,
      "delivered_payout_total": 450.0,
      "commission_percent": 10.0
    }
  }
}

API: List Active E-Commerce Categories & Subcategories
url: http://127.0.0.1:8000/api/vendor/ecommerce/categories/
method: GET
status: 200
headers:
Authorization: Bearer <token>
response:
{
  "status": "success",
  "categories": [
    {
      "id": 1,
      "name": "Electrical & Wiring",
      "image": "",
      "subcategories": [
        {
          "id": 1,
          "name": "Wires & Cables"
        },
        {
          "id": 2,
          "name": "MCBs & Distribution Boards"
        },
        {
          "id": 3,
          "name": "Voltage Stabilizers"
        },
        {
          "id": 16,
          "name": "Conduits & Pipes"
        },
        {
          "id": 17,
          "name": "Earthing & Surge Protectors"
        },
        {
          "id": 18,
          "name": "Industrial Plugs"
        }
      ]
    },
    {
      "id": 2,
      "name": "Lighting & Fixtures",
      "image": "",
      "subcategories": [
        {
          "id": 4,
          "name": "LED Bulbs & Tubes"
        },
        {
          "id": 5,
          "name": "Ceiling & Panel Lights"
        },
        {
          "id": 6,
          "name": "Smart & Decorative Lights"
        }
      ]
    },
    {
      "id": 4,
      "name": "Fans & Cooling",
      "image": "",
      "subcategories": [
        {
          "id": 10,
          "name": "Ceiling Fans"
        },
        {
          "id": 11,
          "name": "Exhaust & Table Fans"
        },
        {
          "id": 12,
          "name": "Air Coolers"
        }
      ]
    },
    {
      "id": 5,
      "name": "Home Appliances",
      "image": "",
      "subcategories": [
        {
          "id": 19,
          "name": "cooker"
        },
        {
          "id": 13,
          "name": "Water Heaters & Geysers"
        },
        {
          "id": 14,
          "name": "Irons & Kettles"
        },
        {
          "id": 15,
          "name": "Inverters & Batteries"
        }
      ]
    }
  ]
}


====================================================================
SECTION C: VENDOR PRODUCTS & ADMIN APPROVAL WORKFLOW
====================================================================

API: List Vendor Products
url: http://127.0.0.1:8000/api/vendor/ecommerce/products/
method: GET
status: 200
headers:
Authorization: Bearer <token>
params:
status: pending_approval (optional: pending_approval | active | out_of_stock | rejected | inactive)
approval_status: pending (optional: pending | approved | rejected)
search: Socket (optional: searches title, sku, brand)
page: 1 (optional)
limit: 20 (optional)
response:
{
  "status": "success",
  "pagination": {
    "page": 1,
    "page_size": 20,
    "total": 2,
    "total_pages": 1,
    "has_next": false,
    "has_previous": false
  },
  "products": [
    {
      "id": 7,
      "title": "DB Temp Switch",
      "brand": "Spark Electricals",
      "sku": "SPA-ELE-1A2",
      "category_id": 1,
      "category_name": "Electrical & Wiring",
      "subcategory_id": null,
      "subcategory_name": "",
      "mrp_price": 150.0,
      "sale_price": 120.0,
      "discount_percent": 20,
      "stock_quantity": 5,
      "unit": "1 Unit",
      "status": "pending_approval",
      "approval_status": "pending",
      "rejection_reason": "",
      "reviewed_at": null,
      "description": "",
      "specifications": {},
      "image": "",
      "gallery_images": [],
      "is_featured": false,
      "created_at": "2026-12-18 13:36",
      "updated_at": "2026-12-18 13:36"
    },
    {
      "id": 6,
      "title": "DB Test 16A Socket",
      "brand": "Anchor",
      "sku": "ANC-ELE-04B",
      "category_id": 1,
      "category_name": "Electrical & Wiring",
      "subcategory_id": 1,
      "subcategory_name": "Wires & Cables",
      "mrp_price": 300.0,
      "sale_price": 250.0,
      "discount_percent": 17,
      "stock_quantity": 20,
      "unit": "Box",
      "status": "pending_approval",
      "approval_status": "pending",
      "rejection_reason": "",
      "reviewed_at": null,
      "description": "",
      "specifications": {},
      "image": "",
      "gallery_images": [],
      "is_featured": false,
      "created_at": "2026-12-18 13:36",
      "updated_at": "2026-12-18 13:36"
    }
  ]
}

API: Add New Vendor Product (Enters Pending Admin Approval)
url: http://127.0.0.1:8000/api/vendor/ecommerce/products/
method: POST
status: 201
headers:
Authorization: Bearer <token>
params:
title: DB Test 16A Socket
category_id: 1
subcategory_id: 1 (optional)
sale_price: 250
mrp_price: 300 (optional; defaults to sale_price)
stock_quantity: 20 (optional; default: 10)
brand: Anchor (optional; defaults to store/company name)
sku: ANC-ELE-04B (optional; auto-generated if omitted)
unit: Box (optional; default: 1 Unit)
description: Heavy-duty 16A socket (optional)
specifications: {"Ampere Rating": "16A"} (optional JSON)
image: <file> (optional multipart file)
gallery_images: <files> (optional multiple multipart files)
response:
{
  "status": "success",
  "message": "Product submitted for admin approval.",
  "product": {
    "id": 6,
    "title": "DB Test 16A Socket",
    "brand": "Anchor",
    "sku": "ANC-ELE-04B",
    "category_id": 1,
    "category_name": "Electrical & Wiring",
    "subcategory_id": 1,
    "subcategory_name": "Wires & Cables",
    "mrp_price": 300.0,
    "sale_price": 250.0,
    "discount_percent": 17,
    "stock_quantity": 20,
    "unit": "Box",
    "status": "pending_approval",
    "approval_status": "pending",
    "rejection_reason": "",
    "reviewed_at": null,
    "description": "",
    "specifications": {},
    "image": "",
    "gallery_images": [],
    "is_featured": false,
    "created_at": "2026-12-18 13:36",
    "updated_at": "2026-12-18 13:36"
  }
}

API: Get Vendor Product Detail
url: http://127.0.0.1:8000/api/vendor/ecommerce/products/6/
method: GET
status: 200
headers:
Authorization: Bearer <token>
response:
{
  "status": "success",
  "product": {
    "id": 6,
    "title": "DB Test 16A Socket",
    "brand": "Anchor",
    "sku": "ANC-ELE-04B",
    "category_id": 1,
    "category_name": "Electrical & Wiring",
    "subcategory_id": 1,
    "subcategory_name": "Wires & Cables",
    "mrp_price": 300.0,
    "sale_price": 250.0,
    "discount_percent": 17,
    "stock_quantity": 20,
    "unit": "Box",
    "status": "active",
    "approval_status": "approved",
    "rejection_reason": "",
    "reviewed_at": "2026-12-18 13:36",
    "description": "",
    "specifications": {},
    "image": "",
    "gallery_images": [],
    "is_featured": false,
    "created_at": "2026-12-18 13:36",
    "updated_at": "2026-12-18 13:36"
  }
}

API: Edit Vendor Product (Resubmits for Admin Approval)
url: http://127.0.0.1:8000/api/vendor/ecommerce/products/7/
method: POST
status: 200
headers:
Authorization: Bearer <token>
params:
title: DB Temp Switch Updated (optional)
sale_price: 130 (optional)
mrp_price: 150 (optional)
stock_quantity: 5 (optional)
description: Updated switch details (optional)
response:
{
  "status": "success",
  "message": "Product updated and submitted for admin approval.",
  "product": {
    "id": 7,
    "title": "DB Temp Switch Updated",
    "brand": "Spark Electricals",
    "sku": "SPA-ELE-1A2",
    "category_id": 1,
    "category_name": "Electrical & Wiring",
    "subcategory_id": null,
    "subcategory_name": "",
    "mrp_price": 150.0,
    "sale_price": 130.0,
    "discount_percent": 13,
    "stock_quantity": 5,
    "unit": "1 Unit",
    "status": "pending_approval",
    "approval_status": "pending",
    "rejection_reason": "",
    "reviewed_at": "2026-12-18 13:36",
    "description": "",
    "specifications": {},
    "image": "",
    "gallery_images": [],
    "is_featured": false,
    "created_at": "2026-12-18 13:36",
    "updated_at": "2026-12-18 13:36"
  }
}

API: Update Vendor Product Stock Only (Preserves Admin Approval)
url: http://127.0.0.1:8000/api/vendor/ecommerce/products/6/stock/
method: POST
status: 200
headers:
Authorization: Bearer <token>
params:
stock_quantity: 25
response:
{
  "status": "success",
  "message": "Stock updated to 25.",
  "product": {
    "id": 6,
    "title": "DB Test 16A Socket",
    "brand": "Anchor",
    "sku": "ANC-ELE-04B",
    "category_id": 1,
    "category_name": "Electrical & Wiring",
    "subcategory_id": 1,
    "subcategory_name": "Wires & Cables",
    "mrp_price": 300.0,
    "sale_price": 250.0,
    "discount_percent": 17,
    "stock_quantity": 25,
    "unit": "Box",
    "status": "active",
    "approval_status": "approved",
    "rejection_reason": "",
    "reviewed_at": "2026-12-18 13:36",
    "description": "",
    "specifications": {},
    "image": "",
    "gallery_images": [],
    "is_featured": false,
    "created_at": "2026-12-18 13:36",
    "updated_at": "2026-12-18 13:37"
  }
}

API: Delete Vendor Product
url: http://127.0.0.1:8000/api/vendor/ecommerce/products/7/
method: DELETE
status: 200
headers:
Authorization: Bearer <token>
response:
{
  "status": "success",
  "message": "Product \"DB Temp Switch Updated\" deleted."
}


====================================================================
SECTION D: VENDOR SUB-ORDERS & 3RD-PARTY COURIER TRACKING
====================================================================

API: List Vendor Sub-Orders
url: http://127.0.0.1:8000/api/vendor/ecommerce/orders/
method: GET
status: 200
headers:
Authorization: Bearer <token>
params:
status: CONFIRMED (optional: PENDING | CONFIRMED | PACKED | SHIPPED | OUT_FOR_DELIVERY | DELIVERED | CANCELLED)
search: ORD-20261218-0007 (optional: searches sub_order_number, order_number, customer_name, tracking_number)
page: 1 (optional)
limit: 20 (optional)
response:
{
  "status": "success",
  "pagination": {
    "page": 1,
    "page_size": 20,
    "total": 1,
    "total_pages": 1,
    "has_next": false,
    "has_previous": false
  },
  "orders": [
    {
      "sub_order_id": 1,
      "sub_order_number": "ORD-20261218-0007-S1",
      "order_id": 7,
      "order_number": "ORD-20261218-0007",
      "status": "CONFIRMED",
      "status_display": "Confirmed by Seller",
      "parent_order_status": "CONFIRMED",
      "payment_method": "ONLINE",
      "payment_status": "PAID",
      "customer_name": "admin",
      "customer_phone": "9876543210",
      "shipping_address": {
        "address": "14 Main Rd",
        "city": "Ranchi",
        "state": "Jharkhand",
        "pincode": "834001"
      },
      "items_subtotal": 500.0,
      "coupon_discount": 0.0,
      "commission_percent": 10.0,
      "commission_amount": 50.0,
      "net_seller_payout": 450.0,
      "payout_credited": false,
      "fulfillment_mode": "third_party",
      "courier_name": "",
      "tracking_number": "",
      "tracking_url": "",
      "dispatch_notes": "",
      "delivery_partner": null,
      "items": [
        {
          "id": 7,
          "product_id": 6,
          "product_title": "DB Test 16A Socket",
          "product_image": "",
          "unit_price": 250.0,
          "quantity": 2,
          "total_price": 500.0
        }
      ],
      "packed_at": null,
      "shipped_at": null,
      "delivered_at": null,
      "created_at": "2026-12-18 13:37"
    }
  ]
}

API: Get Vendor Sub-Order Detail
url: http://127.0.0.1:8000/api/vendor/ecommerce/orders/1/
method: GET
status: 200
headers:
Authorization: Bearer <token>
response:
{
  "status": "success",
  "order": {
    "sub_order_id": 1,
    "sub_order_number": "ORD-20261218-0007-S1",
    "order_id": 7,
    "order_number": "ORD-20261218-0007",
    "status": "CONFIRMED",
    "status_display": "Confirmed by Seller",
    "parent_order_status": "CONFIRMED",
    "payment_method": "ONLINE",
    "payment_status": "PAID",
    "customer_name": "admin",
    "customer_phone": "9876543210",
    "shipping_address": {
      "address": "14 Main Rd",
      "city": "Ranchi",
      "state": "Jharkhand",
      "pincode": "834001"
    },
    "items_subtotal": 500.0,
    "coupon_discount": 0.0,
    "commission_percent": 10.0,
    "commission_amount": 50.0,
    "net_seller_payout": 450.0,
    "payout_credited": false,
    "fulfillment_mode": "third_party",
    "courier_name": "",
    "tracking_number": "",
    "tracking_url": "",
    "dispatch_notes": "",
    "delivery_partner": null,
    "items": [
      {
        "id": 7,
        "product_id": 6,
        "product_title": "DB Test 16A Socket",
        "product_image": "",
        "unit_price": 250.0,
        "quantity": 2,
        "total_price": 500.0
      }
    ],
    "packed_at": null,
    "shipped_at": null,
    "delivered_at": null,
    "created_at": "2026-12-18 13:37"
  }
}

API: Update Sub-Order Status & Attach 3rd-Party Courier Tracking
url: http://127.0.0.1:8000/api/vendor/ecommerce/orders/1/status/
method: POST
status: 200
headers:
Authorization: Bearer <token>
params:
status: SHIPPED (valid transitions: PENDING->CONFIRMED|PACKED|CANCELLED; CONFIRMED->PACKED|SHIPPED|CANCELLED; PACKED->SHIPPED|OUT_FOR_DELIVERY; SHIPPED->OUT_FOR_DELIVERY|DELIVERED; OUT_FOR_DELIVERY->DELIVERED)
fulfillment_mode: third_party (optional: third_party | self_delivery | platform_delivery)
courier_name: Delhivery (required when status=SHIPPED and fulfillment_mode=third_party)
tracking_number: DLV889900 (required when status=SHIPPED and fulfillment_mode=third_party)
tracking_url: https://www.delhivery.com/track/package/DLV889900 (optional)
dispatch_notes: Dispatched via Delhivery (optional)
response:
{
  "status": "success",
  "message": "ORD-20261218-0007-S1 updated to SHIPPED.",
  "order": {
    "sub_order_id": 1,
    "sub_order_number": "ORD-20261218-0007-S1",
    "order_id": 7,
    "order_number": "ORD-20261218-0007",
    "status": "SHIPPED",
    "status_display": "Shipped via Courier",
    "parent_order_status": "PICKED_UP",
    "payment_method": "ONLINE",
    "payment_status": "PAID",
    "customer_name": "admin",
    "customer_phone": "9876543210",
    "shipping_address": {
      "address": "14 Main Rd",
      "city": "Ranchi",
      "state": "Jharkhand",
      "pincode": "834001"
    },
    "items_subtotal": 500.0,
    "coupon_discount": 0.0,
    "commission_percent": 10.0,
    "commission_amount": 50.0,
    "net_seller_payout": 450.0,
    "payout_credited": false,
    "fulfillment_mode": "third_party",
    "courier_name": "Delhivery",
    "tracking_number": "DLV889900",
    "tracking_url": "https://www.delhivery.com/track/package/DLV889900",
    "dispatch_notes": "",
    "delivery_partner": null,
    "items": [
      {
        "id": 7,
        "product_id": 6,
        "product_title": "DB Test 16A Socket",
        "product_image": "",
        "unit_price": 250.0,
        "quantity": 2,
        "total_price": 500.0
      }
    ],
    "packed_at": "2026-12-18 13:37",
    "shipped_at": "2026-12-18 13:37",
    "delivered_at": null,
    "created_at": "2026-12-18 13:37"
  }
}


====================================================================
SECTION E: VENDOR E-COMMERCE WALLET, EARNINGS & PAYOUTS
====================================================================

API: Get Vendor Earnings & Commission Ledger
url: http://127.0.0.1:8000/api/vendor/ecommerce/earnings/
method: GET
status: 200
headers:
Authorization: Bearer <token>
response:
{
  "status": "success",
  "earnings": {
    "available_balance": 450.0,
    "total_earned": 450.0,
    "total_withdrawn": 0.0,
    "commission_percent": 10.0,
    "transactions": [
      {
        "id": 4,
        "amount": 450.0,
        "transaction_type": "credit",
        "description": "Earnings for Seller Order ORD-20261218-0007-S1 (Order ORD-20261218-0007)",
        "created_at": "2026-12-18 13:37"
      }
    ]
  }
}

API: List Vendor Payout Requests
url: http://127.0.0.1:8000/api/vendor/ecommerce/payouts/
method: GET
status: 200
headers:
Authorization: Bearer <token>
response:
{
  "status": "success",
  "payouts": [
    {
      "id": 6,
      "amount": 200.0,
      "payout_method": "upi",
      "status": "pending",
      "admin_notes": "",
      "requested_at": "2026-12-18 13:37",
      "processed_at": null
    }
  ],
  "available_balance": 250.0
}

API: Request E-Commerce Payout Withdrawal
url: http://127.0.0.1:8000/api/vendor/ecommerce/payouts/
method: POST
status: 201
headers:
Authorization: Bearer <token>
params:
amount: 200
payout_method: upi (bank | upi)
upi_id: arun@okaxis (required when payout_method=upi)
account_holder_name: Arun Seller (required when payout_method=bank)
account_number: 123456789012 (required when payout_method=bank)
ifsc_code: HDFC0000123 (required when payout_method=bank)
response:
{
  "status": "success",
  "message": "Payout request of ₹200.00 submitted.",
  "payout_id": 6,
  "available_balance": 250.0
}


====================================================================
SECTION F: CUSTOMER ORDER SUB-ORDER VIEW & ADMIN PORTAL CONTROLS
====================================================================

API: Customer Order Detail (Includes Split Seller Sub-Orders & Tracking)
url: http://127.0.0.1:8000/api/customer/ecommerce/orders/7/
method: GET
status: 200
headers:
Authorization: Bearer <token>
response:
{
  "status": "success",
  "order": {
    "order_id": 7,
    "order_number": "ORD-20261218-0007",
    "order_status": "DELIVERED",
    "status_display": "Delivered",
    "delivery_otp": "634691",
    "customer_name": "admin",
    "customer_phone": "9876543210",
    "delivery_address": "14 Main Rd, Ranchi, Jharkhand - 834001",
    "items_subtotal": 900.0,
    "coupon_code": null,
    "coupon_discount": 0.0,
    "delivery_fee": 0.0,
    "total_amount": 900.0,
    "payment_method": "ONLINE",
    "payment_status": "PAID",
    "transaction_id": "TXN-DB-CHK",
    "items": [
      {
        "id": 7,
        "product_id": 6,
        "product_title": "DB Test 16A Socket",
        "product_image": "",
        "product_images": [],
        "seller_id": 33,
        "seller_name": "Spark Electricals",
        "sub_order_number": "ORD-20261218-0007-S1",
        "unit_price": 250.0,
        "quantity": 2,
        "total_price": 500.0
      },
      {
        "id": 8,
        "product_id": 8,
        "product_title": "Volt Breaker",
        "product_image": "",
        "product_images": [],
        "seller_id": 34,
        "seller_name": "Volt Hub",
        "sub_order_number": "ORD-20261218-0007-S2",
        "unit_price": 400.0,
        "quantity": 1,
        "total_price": 400.0
      }
    ],
    "sub_orders": [
      {
        "sub_order_id": 1,
        "sub_order_number": "ORD-20261218-0007-S1",
        "seller_id": 33,
        "seller_name": "Spark Electricals",
        "status": "DELIVERED",
        "status_display": "Delivered",
        "fulfillment_mode": "third_party",
        "courier_name": "Delhivery",
        "tracking_number": "DLV889900",
        "tracking_url": "https://www.delhivery.com/track/package/DLV889900",
        "dispatch_notes": "",
        "items_subtotal": 500.0,
        "coupon_discount": 0.0,
        "items": [
          {
            "id": 7,
            "product_id": 6,
            "product_title": "DB Test 16A Socket",
            "product_image": "",
            "product_images": [],
            "seller_id": 33,
            "seller_name": "Spark Electricals",
            "sub_order_number": "ORD-20261218-0007-S1",
            "unit_price": 250.0,
            "quantity": 2,
            "total_price": 500.0
          }
        ]
      },
      {
        "sub_order_id": 2,
        "sub_order_number": "ORD-20261218-0007-S2",
        "seller_id": 34,
        "seller_name": "Volt Hub",
        "status": "DELIVERED",
        "status_display": "Delivered",
        "fulfillment_mode": "third_party",
        "courier_name": "BlueDart",
        "tracking_number": "BD112233",
        "tracking_url": "",
        "dispatch_notes": "",
        "items_subtotal": 400.0,
        "coupon_discount": 0.0,
        "items": [
          {
            "id": 8,
            "product_id": 8,
            "product_title": "Volt Breaker",
            "product_image": "",
            "product_images": [],
            "seller_id": 34,
            "seller_name": "Volt Hub",
            "sub_order_number": "ORD-20261218-0007-S2",
            "unit_price": 400.0,
            "quantity": 1,
            "total_price": 400.0
          }
        ]
      }
    ],
    "delivery_partner": null,
    "delivery_assignment_status": "PENDING",
    "timeline": [
      {
        "step": "Placed",
        "status": "PENDING",
        "done": true,
        "timestamp": "2026-12-18 13:37"
      },
      {
        "step": "Confirmed",
        "status": "CONFIRMED",
        "done": true,
        "timestamp": "2026-12-18 13:37"
      },
      {
        "step": "Packed",
        "status": "PACKED",
        "done": true,
        "timestamp": null
      },
      {
        "step": "Picked Up",
        "status": "PICKED_UP",
        "done": true,
        "timestamp": "2026-12-18 13:37"
      },
      {
        "step": "Out for Delivery",
        "status": "OUT_FOR_DELIVERY",
        "done": true,
        "timestamp": null
      },
      {
        "step": "Delivered",
        "status": "DELIVERED",
        "done": true,
        "timestamp": "2026-12-18 13:37"
      }
    ],
    "return_request": null,
    "gst_summary": {
      "invoice_number": "INV-ORD-20261218-0007",
      "tax_type": "CGST+SGST",
      "gstin": "",
      "place_of_supply": "Jharkhand",
      "price_inclusive": true,
      "taxable_amount": 762.71,
      "cgst_percent": 9.0,
      "cgst_amount": 68.65,
      "sgst_percent": 9.0,
      "sgst_amount": 68.64,
      "igst_percent": 0.0,
      "igst_amount": 0.0,
      "total_tax_amount": 137.29,
      "grand_total": 900.0
    },
    "invoice_available": true,
    "can_cancel": false,
    "can_return": true,
    "can_confirm_payment": false,
    "created_at": "2026-12-18 13:37"
  }
}

API: Admin - Toggle Partner Modes & Commission Override
url: http://127.0.0.1:8000/api/admin/portal/services/providers/33/modes/
method: POST
status: 200
headers:
Cookie: sessionid=<admin_session>
X-CSRFToken: <csrf>
params:
is_service_provider: true
is_ecom_vendor: true
ecom_commission_percent: 10.0 (optional; blank uses global commission)
response:
{
  "status": "success",
  "message": "Spark Electricals enabled as Service Provider & E-Commerce Vendor.",
  "is_service_provider": true,
  "is_ecom_vendor": true,
  "partner_modes": [
    "service_provider",
    "ecom_vendor"
  ]
}

API: Admin - Approve Vendor Product
url: http://127.0.0.1:8000/api/admin/portal/ecom/products/6/approve/
method: POST
status: 200
headers:
Cookie: sessionid=<admin_session>
X-CSRFToken: <csrf>
response:
{
  "status": "success",
  "message": "Product \"DB Test 16A Socket\" approved and published."
}

API: Admin - Reject Vendor Product
url: http://127.0.0.1:8000/api/admin/portal/ecom/products/7/reject/
method: POST
status: 200
headers:
Cookie: sessionid=<admin_session>
X-CSRFToken: <csrf>
params:
reason: Add clearer specs
response:
{
  "status": "success",
  "message": "Product \"DB Temp Switch\" rejected."
}

API: Admin - Update Sub-Order 3rd-Party Courier or Platform Delivery Fallback
url: http://127.0.0.1:8000/api/admin/portal/ecom/sub-orders/2/dispatch/
method: POST
status: 200
headers:
Cookie: sessionid=<admin_session>
X-CSRFToken: <csrf>
params:
fulfillment_mode: third_party (third_party | self_delivery | platform_delivery)
status: DELIVERED (optional: CONFIRMED | PACKED | SHIPPED | OUT_FOR_DELIVERY | DELIVERED | CANCELLED)
courier_name: BlueDart (optional)
tracking_number: BD112233 (optional)
tracking_url: (optional)
partner_id: (optional; verified delivery partner ID for platform_delivery fallback)
dispatch_notes: (optional)
response:
{
  "status": "success",
  "message": "Sub-order ORD-20261218-0007-S2 updated."
}
