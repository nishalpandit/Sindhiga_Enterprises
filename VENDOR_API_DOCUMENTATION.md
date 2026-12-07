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

API: Update Job Status (Heading)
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

API: Update Job Status (In Progress)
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



