Service Provider App API (aligned with Flowchart & Requirements role: SERVICE_PROVIDER)
Base URL: https://sindhigaenterprise.brightcodeapp.com (local: http://127.0.0.1:8000)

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
latitude: 12.971600 (optional, required together with longitude for 10 km geo matching)
longitude: 77.594600 (optional)
experience_years: 5
bio: Licensed residential electrician
image: <image file>
response:
{
  "status": "success",
  "message": "Provider profile updated successfully",
  "image": "http://127.0.0.1:8000/media/vendor_profiles/profile.jpg",
  "latitude": 12.9716,
  "longitude": 77.5946,
  "service_radius_km": 10.0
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
    "latitude": 12.9716,
    "longitude": 77.5946,
    "service_radius_km": 10.0,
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
aliases: /api/vendor/availability/toggle/ | /api/provider/toggle-online/
method: POST (also supports PUT, PATCH)
status: 200
headers:
Authorization: Bearer <token>
params:
is_available: true (or is_online: true/false; omit to toggle current status)
response:
{
  "status": "success",
  "is_available": true,
  "is_online": true,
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

API: Update Service Status (Heading — Auto-Triggers Live Map Tracking)
url: http://127.0.0.1:8000/api/provider/bookings/1/status/
method: POST
status: 200
headers:
Authorization: Bearer <token>
params:
status: heading
latitude: 23.360000 (optional initial provider GPS latitude; falls back to VendorProfile)
longitude: 85.320000 (optional initial provider GPS longitude)
heading: 45 (optional bearing degrees 0-360)
response:
{
  "status": "success",
  "message": "Status updated: You are on the way to the customer location. Live map tracking started.",
  "booking_status": "heading",
  "map_tracking": {
    "auto_triggered": true,
    "tracking_active": true,
    "trigger_status": "heading",
    "step": "On The Way",
    "websocket_path": "/ws/booking-tracking/1/",
    "websocket_url": "ws://127.0.0.1:8000/ws/booking-tracking/1/",
    "poll_interval_seconds": 5,
    "tracking_started_at": "2026-12-16T11:15:00",
    "provider_location": {
      "latitude": 23.36,
      "longitude": 85.32,
      "heading": 45.0,
      "updated_at": "2026-12-16T11:15:00"
    },
    "customer_location": {
      "latitude": 23.39,
      "longitude": 85.34,
      "address": "15 Kanke Road, Ranchi"
    },
    "distance_remaining_km": 3.9,
    "eta_minutes": 9,
    "directions_url": "https://www.google.com/maps/dir/?api=1&origin=23.36,85.32&destination=23.39,85.34&travelmode=driving"
  }
}

API: Push Live Provider Location (While Status = "heading")
url: http://127.0.0.1:8000/api/provider/bookings/1/location/
aliases: /api/vendor/bookings/1/location/ | WS ws://<host>/ws/booking-tracking/1/?token=<token>
method: POST (also supports PUT, PATCH; or WebSocket JSON message {"type":"location_update","latitude":...,"longitude":...,"heading":...})
status: 200 (409 if booking status is not "heading")
headers:
Authorization: Bearer <token>
params:
latitude: 23.385000
longitude: 85.338000
heading: 15.0 (optional)
response:
{
  "status": "success",
  "message": "Live location updated",
  "booking_id": 1,
  "booking_status": "heading",
  "map_tracking": {
    "auto_triggered": true,
    "tracking_active": true,
    "trigger_status": "heading",
    "step": "On The Way",
    "websocket_path": "/ws/booking-tracking/1/",
    "websocket_url": "ws://127.0.0.1:8000/ws/booking-tracking/1/",
    "poll_interval_seconds": 5,
    "tracking_started_at": "2026-12-16T11:15:00",
    "provider_location": {
      "latitude": 23.385,
      "longitude": 85.338,
      "heading": 15.0,
      "updated_at": "2026-12-16T11:16:10"
    },
    "customer_location": {
      "latitude": 23.39,
      "longitude": 85.34,
      "address": "15 Kanke Road, Ranchi"
    },
    "distance_remaining_km": 0.6,
    "eta_minutes": 1,
    "directions_url": "https://www.google.com/maps/dir/?api=1&origin=23.385,85.338&destination=23.39,85.34&travelmode=driving"
  }
}

API: Update Service Status (In Progress — Stops Map Tracking)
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
  "booking_status": "in_progress",
  "map_tracking": {
    "auto_triggered": false,
    "tracking_active": false,
    "trigger_status": "in_progress",
    "step": "Service In Progress"
  }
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
Authorization: Bearer <token> (optional; omit to view all active services without login)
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
      "latitude": 12.9716,
      "longitude": 77.5946,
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
latitude: 12.971600 (optional; defaults to provider profile latitude on create)
longitude: 77.594600 (optional; defaults to provider profile longitude on create)
service_radius_km: 10 (max 10 km)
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



SERVICE APPROVAL & MANDATORY KYC VERIFICATION UPDATES

Note:
- Provider-created or edited services (/api/vendor/services/) now enter status='pending_approval' and approval_status='pending' until approved by Super Admin. Unapproved/rejected services are hidden from customers.
- Only KYC-verified providers (VendorKYC.status='approved') can see unassigned pending bookings, accept bookings, or be assigned by Admin. Unverified providers receive kyc_verified=false on GET /api/provider/bookings/?tab=pending and HTTP 403 on POST /api/provider/bookings/<id>/respond/ (action=accept).
- Nearby KYC-verified online providers within 10 km see unassigned pending bookings in tab=pending and accept atomically.

API: Admin - Approve Provider Service
url: http://127.0.0.1:8000/api/admin/portal/services/catalog/9/approve/
method: POST
status: 200
headers:
Cookie: sessionid=<admin_session>
X-CSRFToken: <csrf>
response:
{
  "status": "success",
  "message": "Service \"Req1 Fan Install Pro\" approved and published."
}

API: Admin - Reject Provider Service
url: http://127.0.0.1:8000/api/admin/portal/services/catalog/9/reject/
method: POST
status: 200
headers:
Cookie: sessionid=<admin_session>
X-CSRFToken: <csrf>
params:
reason: Need warranty note
response:
{
  "status": "success",
  "message": "Service \"Req1 Fan Install\" rejected."
}

API: Provider Pending Bookings (Unverified KYC Blocked)
url: http://127.0.0.1:8000/api/provider/bookings/?tab=pending
method: GET
status: 200
headers:
Authorization: Bearer <token>
response:
{
  "status": "success",
  "tab": "pending",
  "kyc_verified": false,
  "message": "Complete KYC verification to receive bookings.",
  "count": 0,
  "bookings": []
}

API: Admin - Serviceable Pincodes CRUD
url: http://127.0.0.1:8000/api/admin/portal/pincodes/
method: GET (create: POST /pincodes/create/, edit: POST /pincodes/<id>/edit/, toggle: POST /pincodes/<id>/toggle/, delete: POST /pincodes/<id>/delete/)
status: 200
headers:
Cookie: sessionid=<admin_session>
X-CSRFToken: <csrf>
params:
pincode: 834001 (required on create)
city: Ranchi (optional)
state: Jharkhand (optional)
products_available: true (optional)
services_available: true (optional)
is_active: true (optional)
coming_soon_message: (optional)
response:
{
  "status": "success",
  "data": {
    "pincodes": {
      "items": [
        {
          "id": 1,
          "pincode": "834001",
          "city": "Ranchi",
          "state": "Jharkhand",
          "products_available": true,
          "services_available": true,
          "is_active": true,
          "coming_soon_message": ""
        }
      ],
      "page": 1,
      "pages": 1,
      "total": 1
    },
    "summary": {
      "all": 1,
      "active": 1,
      "inactive": 0,
      "products": 1,
      "services": 1
    }
  }
}
