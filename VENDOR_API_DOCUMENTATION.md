Service Provider App API (aligned with Flowchart & Requirements role: SERVICE_PROVIDER)
Base URL: https://sindhigaenterprises.brightcodeapp.com (local: http://127.0.0.1:8000)

API: Service Provider Signup
url: http://127.0.0.1:8000/api/vendor/signup/
method: POST
status: 201
params:
name: Rajesh Sharma
company_name: Reliable Electricals
email: test.vendor.api@elecmart.test
mobile: 9876501234
password: Password123
location: Bengaluru
address: 12 MG Road, Bengaluru
dob: 1995-05-15
gender: male
id_proof: AADHAAR-123456
experience: 5
response:
{
  "status": "success",
  "message": "Service provider 'Reliable Electricals' registered successfully. Your profile is under verification by admins.",
  "token": "082b34bdcc7dc747c08627d26530cca34e12ca4006d0ef0b",
  "token_type": "Bearer",
  "role": "SERVICE_PROVIDER",
  "vendor": {
    "id": "VEN004",
    "vendor_id": 4,
    "vendor_code": "VEN004",
    "user_id": 8,
    "name": "Rajesh Sharma",
    "company_name": "Reliable Electricals",
    "contact": "9876501234",
    "mobile": "9876501234",
    "email": "test.vendor.api@elecmart.test",
    "location": "Bengaluru",
    "address": "12 MG Road, Bengaluru",
    "vendor_type": "company",
    "experience": 5,
    "dob": "1995-05-15",
    "gender": "male",
    "id_proof": "AADHAAR-123456",
    "about": "",
    "image": "",
    "profile_image": "",
    "role": "SERVICE_PROVIDER"
  }
}

API: Check Phone Number (Service Provider)
url: http://127.0.0.1:8000/api/auth/check-phone/
method: POST
status: 200
params:
mobile: 9876501234
role: SERVICE_PROVIDER
response:
{
  "status": "success",
  "is_registered": true,
  "mobile": "9876501234",
  "message": "Phone number '9876501234' is already registered.",
  "user": {
    "user_id": 8,
    "user_code": "VEN004",
    "name": "Rajesh Sharma",
    "role": "SERVICE_PROVIDER",
    "email": "test.vendor.api@elecmart.test"
  },
  "matches_role": true
}

API: Send OTP (Service Provider)
url: http://127.0.0.1:8000/api/auth/send-otp/
method: POST
status: 200
params:
mobile: 9876501234
purpose: login
role: SERVICE_PROVIDER
response:
{
  "status": "success",
  "message": "OTP sent successfully to 9876501234",
  "mobile": "9876501234",
  "otp": "662371",
  "purpose": "login",
  "expires_in_minutes": 10
}

API: Submit Verification Documents
url: http://127.0.0.1:8000/api/provider/documents/
method: POST
status: 200
headers:
Authorization: Bearer <token>
params:
id_type: aadhaar
id_number: 123456789012
response:
{
  "status": "success",
  "message": "Documents submitted for verification",
  "kyc_status": "pending"
}

API: Get Verification Documents
url: http://127.0.0.1:8000/api/provider/documents/
method: GET
status: 200
headers:
Authorization: Bearer <token>
response:
{
  "status": "success",
  "kyc_status": "pending",
  "document": {
    "id_type": "aadhaar",
    "id_number": "123456789012",
    "id_document_front": null,
    "id_document_back": null,
    "status": "pending"
  }
}

API: Unified Login
url: http://127.0.0.1:8000/api/auth/login/
method: POST
status: 200
params:
username: 9876501234
password: Password123
response:
{
  "status": "success",
  "message": "Welcome back, Rajesh Sharma!",
  "role": "SERVICE_PROVIDER",
  "token": "082b34bdcc7dc747c08627d26530cca34e12ca4006d0ef0b",
  "token_type": "Bearer",
  "user": {
    "id": "VEN004",
    "user_id": 8,
    "name": "Rajesh Sharma",
    "username": "ven_9876501234",
    "email": "test.vendor.api@elecmart.test",
    "role": "SERVICE_PROVIDER"
  }
}

API: Unified OTP Login (Service Provider)
url: http://127.0.0.1:8000/api/auth/otp-login/
method: POST
status: 200
params:
mobile: 9876501234
otp: 662371
role: SERVICE_PROVIDER
response:
{
  "status": "success",
  "message": "Welcome back, Rajesh Sharma!",
  "role": "SERVICE_PROVIDER",
  "token": "082b34bdcc7dc747c08627d26530cca34e12ca4006d0ef0b",
  "token_type": "Bearer",
  "user": {
    "id": "VEN004",
    "user_id": 8,
    "name": "Rajesh Sharma",
    "username": "ven_9876501234",
    "email": "test.vendor.api@elecmart.test",
    "mobile": "9876501234",
    "role": "SERVICE_PROVIDER"
  }
}

API: Service Provider Login
url: http://127.0.0.1:8000/api/vendor/login/
method: POST
status: 200
params:
username: 9876501234
password: Password123
response:
{
  "status": "success",
  "message": "Vendor 'Reliable Electricals' logged in successfully",
  "token": "082b34bdcc7dc747c08627d26530cca34e12ca4006d0ef0b",
  "token_type": "Bearer",
  "role": "SERVICE_PROVIDER",
  "vendor": {
    "id": "VEN004",
    "vendor_id": 4,
    "vendor_code": "VEN004",
    "user_id": 8,
    "name": "Rajesh Sharma",
    "company_name": "Reliable Electricals",
    "contact": "9876501234",
    "mobile": "9876501234",
    "email": "test.vendor.api@elecmart.test",
    "location": "Bengaluru",
    "address": "12 MG Road, Bengaluru",
    "vendor_type": "company",
    "experience": 5,
    "dob": "1995-05-15",
    "gender": "male",
    "id_proof": "AADHAAR-123456",
    "about": "",
    "image": "",
    "profile_image": "",
    "role": "SERVICE_PROVIDER"
  }
}

API: List Service Categories
url: http://127.0.0.1:8000/api/provider/categories/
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
      "name": "Electrical Repair",
      "image": "http://127.0.0.1:8000/media/categories/electrical.jpg"
    }
  ]
}

API: Update Provider Profile
url: http://127.0.0.1:8000/api/provider/profile/
method: POST (multipart/form-data)
status: 200
headers:
Authorization: Bearer <token>
params:
business_name: Reliable Electricals
contact_phone: 9876501234
city: Bengaluru
experience_years: 5
bio: Licensed residential electrician
image: <image file>
response:
{
  "status": "success",
  "message": "Provider profile updated successfully",
  "image": "http://127.0.0.1:8000/media/vendor_profiles/profile.jpg"
}


API: Get Provider Profile
url: http://127.0.0.1:8000/api/provider/profile/
method: GET
status: 200
headers:
Authorization: Bearer <token>
response:
{
  "status": "success",
  "provider": {
    "id": 4,
    "name": "Rajesh Sharma",
    "business_name": "Reliable Electricals",
    "email": "test.vendor.api@elecmart.test",
    "phone": "9876501234",
    "city": "Bengaluru",
    "experience_years": 5,
    "bio": "Licensed residential electrician",
    "image": "http://127.0.0.1:8000/media/vendor_profiles/profile.jpg",
    "profile_image": "http://127.0.0.1:8000/media/vendor_profiles/profile.jpg",
    "is_verified": true,
    "is_available": true,
    "kyc_status": "approved",
    "rating": 4.8,
    "role": "SERVICE_PROVIDER"
  }
}

API: Toggle Service Availability
url: http://127.0.0.1:8000/api/provider/availability/toggle/
method: POST
status: 200
headers:
Authorization: Bearer <token>
params:
is_available: True
response:
{
  "status": "success",
  "is_available": true,
  "message": "Status set to ONLINE & AVAILABLE"
}

API: List Assigned Bookings (Pending)
url: http://127.0.0.1:8000/api/provider/bookings/?tab=pending
method: GET
status: 200
headers:
Authorization: Bearer <token>
response:
{
  "status": "success",
  "tab": "pending",
  "count": 1,
  "bookings": [
    {
      "booking_id": 1,
      "service_name": "Home Service",
      "customer_name": "Amit Kumar",
      "customer_phone": "",
      "service_location": "Flat 304, 5th Main, Bengaluru 560034",
      "booking_date": "2026-12-04",
      "time_slot": "09:00 AM - 11:00 AM",
      "status": "assigned",
      "status_display": "Provider Assigned / Awaiting Acceptance",
      "total_amount": 300.0,
      "payment_mode": "COD",
      "payment_status": "pending",
      "created_at": "2026-12-04 16:23"
    }
  ]
}

API: View Booking & Customer Details
url: http://127.0.0.1:8000/api/provider/bookings/1/
method: GET
status: 200
headers:
Authorization: Bearer <token>
response:
{
  "status": "success",
  "booking": {
    "booking_id": 1,
    "service_name": "Home Service",
    "customer_name": "Amit Kumar",
    "customer_phone": "",
    "service_location": "Flat 304, 5th Main, Bengaluru 560034",
    "booking_date": "2026-12-04",
    "time_slot": "09:00 AM - 11:00 AM",
    "status": "assigned",
    "status_display": "Provider Assigned / Awaiting Acceptance",
    "total_amount": 300.0,
    "payment_mode": "COD",
    "payment_status": "pending",
    "customer_notes": "Ring doorbell twice"
  }
}

API: Accept / Reject Booking
url: http://127.0.0.1:8000/api/provider/bookings/1/respond/
method: POST
status: 200
headers:
Authorization: Bearer <token>
params:
action: accept
response:
{
  "status": "success",
  "message": "Booking accepted. Customer has been notified."
}

API: Update Service Status (Heading)
url: http://127.0.0.1:8000/api/provider/bookings/1/status/
method: POST
status: 200
headers:
Authorization: Bearer <token>
params:
status: heading
response:
{
  "status": "success",
  "message": "Status updated: You are on the way to the customer location.",
  "booking_status": "heading"
}

API: Update Service Status (In Progress)
url: http://127.0.0.1:8000/api/provider/bookings/1/status/
method: POST
status: 200
headers:
Authorization: Bearer <token>
params:
status: in_progress
response:
{
  "status": "success",
  "message": "Status updated: Service work started.",
  "booking_status": "in_progress"
}

API: Complete Service with OTP
url: http://127.0.0.1:8000/api/provider/bookings/1/complete/
method: POST
status: 200
headers:
Authorization: Bearer <token>
params:
otp: 654321
response:
{
  "status": "success",
  "message": "Service marked as Completed! \u20b9240.00 credited to your wallet.",
  "payout_credited": 240.0,
  "wallet_balance": 240.0
}

API: Booking History (Completed)
url: http://127.0.0.1:8000/api/provider/bookings/?tab=completed
method: GET
status: 200
headers:
Authorization: Bearer <token>
response:
{
  "status": "success",
  "tab": "completed",
  "count": 1,
  "bookings": [
    {
      "booking_id": 1,
      "service_name": "Home Service",
      "customer_name": "Amit Kumar",
      "customer_phone": "",
      "service_location": "Flat 304, 5th Main, Bengaluru 560034",
      "booking_date": "2026-12-04",
      "time_slot": "09:00 AM - 11:00 AM",
      "status": "completed",
      "status_display": "Service Completed",
      "total_amount": 300.0,
      "payment_mode": "COD",
      "payment_status": "PAID",
      "created_at": "2026-12-04 16:23"
    }
  ]
}

API: Earnings Summary
url: http://127.0.0.1:8000/api/provider/earnings/
method: GET
status: 200
headers:
Authorization: Bearer <token>
response:
{
  "status": "success",
  "summary": {
    "wallet_balance": 240.0,
    "total_earned": 240.0,
    "completed_bookings": 1,
    "rating": 4.8
  },
  "transactions": [
    {
      "id": 1,
      "amount": 240.0,
      "type": "credit",
      "description": "Earnings for Service Booking #1",
      "created_at": "2026-12-04 16:23"
    }
  ]
}

API: List Vendor Services
url: http://127.0.0.1:8000/api/vendor/services/
method: GET
status: 200
headers:
Authorization: Bearer <token>
response:
{
  "status": "success",
  "services": [
    {
      "id": 1,
      "title": "Switchboard & MCB Repair",
      "description": "Complete switchboard and MCB inspection & repair.",
      "category": "Electrical Repair",
      "category_id": 2,
      "duration": "45 mins",
      "brand_name": "Havells",
      "base_price": "299.00",
      "vendor_payout": "299.00",
      "service_packages": [],
      "inclusions": ["Safety check", "MCB testing"],
      "exclusions": ["Spare parts cost"],
      "tags": "switchboard, mcb, electrician",
      "status": "active",
      "locality": "Indiranagar",
      "service_radius_km": 10.0,
      "image_url": "http://127.0.0.1:8000/media/quick_services/main.jpg",
      "images": [
        "http://127.0.0.1:8000/media/quick_services/main.jpg",
        "http://127.0.0.1:8000/media/quick_services/gallery/img1.jpg",
        "http://127.0.0.1:8000/media/quick_services/gallery/img2.jpg"
      ],
      "created_at": "2026-12-08T10:30:00+05:30"
    }
  ]
}

API: Create / Edit Vendor Service (Multiple Images Supported)
url: http://127.0.0.1:8000/api/vendor/services/
method: POST
status: 200
headers:
Authorization: Bearer <token>
Content-Type: multipart/form-data
params:
action: edit_service (optional, for edit; omit for create)
service_id: 1 (required for edit)
title: Switchboard & MCB Repair
category_id: 2
base_price: 299.00
duration: 45 mins
brand_name: Havells
locality: Indiranagar
service_radius_km: 10
tags: switchboard, mcb
description: Complete switchboard and MCB inspection & repair.
inclusions: ["Safety check", "MCB testing"]
exclusions: ["Spare parts cost"]
status: active
images[]: <file1>, <file2> (supports single or multiple images; first image is used as cover)
remove_gallery_ids: [3, 4] (optional, for edit)
response:
{
  "status": "success",
  "message": "Service updated successfully.",
  "service": {
    "id": 1,
    "title": "Switchboard & MCB Repair",
    "images": [
      "http://127.0.0.1:8000/media/quick_services/main.jpg",
      "http://127.0.0.1:8000/media/quick_services/gallery/img1.jpg"
    ]
  }
}

---
E-COMMERCE MANAGEMENT (VENDOR)
---

API: List E-Commerce Categories, Subcategories & Unit Options
url: http://127.0.0.1:8000/api/vendor/ecom/categories/
method: GET
status: 200
headers: None (Public — no token required)
response:
{
  "status": "success",
  "categories": [
    {
      "id": 1,
      "name": "Switches & Sockets",
      "status": "active",
      "subcategories": [
        {
          "id": 2,
          "name": "Modular Switches",
          "status": "active"
        }
      ]
    }
  ],
  "unit_options": ["1 Unit", "Piece", "Box", "Pack", "Set", "Meter", "Coil", "Roll", "Pair"]
}

API: List Vendor Products
url: http://127.0.0.1:8000/api/vendor/ecom/products/
method: GET
status: 200
headers:
Authorization: Bearer <token> (optional — no token required for public active products; vendor token scopes to own products)
query params (optional): q, category_id, subcategory_id, vendor_id, status (active|draft|out_of_stock), stock (out|low|in_stock)
response:
{
  "status": "success",
  "count": 1,
  "products": [
    {
      "id": 10,
      "title": "6A 1-Way Modular Switch",
      "sku": "SKU-20261208124500-A1B2",
      "category_id": 1,
      "category_name": "Switches & Sockets",
      "subcategory_id": 2,
      "subcategory_name": "Modular Switches",
      "sale_price": 580.0,
      "mrp_price": 720.0,
      "discount_percent": 19,
      "stock_quantity": 25,
      "unit": "Box",
      "status": "active",
      "description": "Box of 10 modular switches.",
      "specifications": {},
      "is_featured": false,
      "images": [
        "http://127.0.0.1:8000/media/products/switch1.jpg",
        "http://127.0.0.1:8000/media/products/gallery/switch2.jpg"
      ],
      "created_at": "2026-12-08T12:45:00+05:30",
      "updated_at": "2026-12-08T12:45:00+05:30"
    }
  ]
}

API: Create / Edit Vendor Product (Auto SKU & Multiple Images)
url: http://127.0.0.1:8000/api/vendor/ecom/products/
method: POST (or PUT/PATCH to /api/vendor/ecom/products/<product_id>/)
status: 201 (create) / 200 (edit)
headers:
Authorization: Bearer <token>
Content-Type: multipart/form-data
params:
action: edit_product (optional; omit for create)
product_id: 10 (required for edit via POST)
title: 6A 1-Way Modular Switch
category_id: 1
subcategory_id: 2 (optional)
sale_price: 580.00
mrp_price: 720.00 (optional, must be >= sale_price)
stock_quantity: 25
unit: Box (1 Unit | Piece | Box | Pack | Set | Meter | Coil | Roll | Pair)
status: active (active | draft | out_of_stock)
description: Box of 10 modular switches.
specifications: {"Color": "White"} (optional JSON)
is_featured: false (optional)
images[]: <file1>, <file2> (single or multiple; first image becomes cover, SKU is auto-generated)
remove_images: ["http://127.0.0.1:8000/media/products/gallery/switch2.jpg"] (optional, for edit)
response:
{
  "status": "success",
  "message": "Product created successfully.",
  "product": {
    "id": 10,
    "title": "6A 1-Way Modular Switch",
    "sku": "SKU-20261208124500-A1B2",
    "unit": "Box",
    "images": [
      "http://127.0.0.1:8000/media/products/switch1.jpg",
      "http://127.0.0.1:8000/media/products/gallery/switch2.jpg"
    ]
  }
}

API: Quick Update Product Stock
url: http://127.0.0.1:8000/api/vendor/ecom/products/10/stock/
method: POST
status: 200
headers:
Authorization: Bearer <token>
params:
stock_quantity: 40
response:
{
  "status": "success",
  "message": "Stock updated.",
  "product": {
    "id": 10,
    "stock_quantity": 40
  }
}

API: Delete Vendor Product
url: http://127.0.0.1:8000/api/vendor/ecom/products/10/
method: DELETE
status: 200
headers:
Authorization: Bearer <token>
response:
{
  "status": "success",
  "message": "Product deleted successfully."
}

API: List Vendor E-Commerce Orders
url: http://127.0.0.1:8000/api/vendor/ecom/orders/
method: GET
status: 200
headers:
Authorization: Bearer <token>
query params (optional): status (PENDING|CONFIRMED|PACKED|ASSIGNED|PICKED_UP|OUT_FOR_DELIVERY|DELIVERED|CANCELLED)
response:
{
  "status": "success",
  "count": 1,
  "orders": [
    {
      "id": 12,
      "order_number": "ORD-20261208-0012",
      "customer_name": "Vikram Rao",
      "customer_phone": "9845011105",
      "delivery_address": "12 MG Road, Ranchi",
      "delivery_city": "Ranchi",
      "delivery_state": "Jharkhand",
      "delivery_pincode": "834001",
      "vendor_items_subtotal": 1160.0,
      "total_amount": 1160.0,
      "payment_method": "ONLINE",
      "payment_status": "PAID",
      "order_status": "PENDING",
      "items": [
        {
          "id": 15,
          "product_id": 10,
          "product_title": "6A 1-Way Modular Switch",
          "unit_price": 580.0,
          "quantity": 2,
          "total_price": 1160.0
        }
      ],
      "created_at": "2026-12-08 12:46"
    }
  ]
}

API: Confirm / Pack Vendor E-Commerce Order
url: http://127.0.0.1:8000/api/vendor/ecom/orders/12/
method: POST
status: 200
headers:
Authorization: Bearer <token>
params:
action: confirm | pack
response:
{
  "status": "success",
  "message": "Order marked as PACKED.",
  "order": {
    "id": 12,
    "order_number": "ORD-20261208-0012",
    "order_status": "PACKED"
  }
}

API: List Vendor E-Commerce Return Requests
url: http://127.0.0.1:8000/api/vendor/ecom/returns/
method: GET
status: 200
headers:
Authorization: Bearer <token>
response:
{
  "status": "success",
  "count": 1,
  "returns": [
    {
      "id": 3,
      "order_id": 12,
      "order_number": "ORD-20261208-0012",
      "customer_name": "Vikram Rao",
      "reason": "Damaged box",
      "status": "REQUESTED",
      "refund_amount": 580.0,
      "created_at": "2026-12-08 12:50"
    }
  ]
}



