API for Vendor Signup
url : (http://192.168.1.36:9000/api/vendor/signup/)
method : POST
params :-
name:Rajesh Sharma
company_name:Reliable Electricals
email:rajesh.doc@elecmart.test
mobile:9123400002
password:Password123
category:Electrical
location:Bengaluru
address:12 MG Road, Bengaluru
dob:1995-05-15
gender:male
id_proof:AADHAAR-123456
experience:5
response :-
{
  "status": "success",
  "message": "Vendor 'Reliable Electricals' registered successfully. Your profile is under verification by admins.",
  "token": "5a9b371953303060e96c3b8546bf5952691403a39a7ed5a1",
  "token_type": "Bearer",
  "role": "VENDOR",
  "vendor": {
    "id": "VEN047",
    "vendor_id": 47,
    "vendor_code": "VEN047",
    "user_id": 145,
    "name": "Rajesh Sharma",
    "company_name": "Reliable Electricals",
    "contact": "9123400002",
    "mobile": "9123400002",
    "email": "rajesh.doc@elecmart.test",
    "category": "Electrical",
    "location": "Bengaluru",
    "address": "12 MG Road, Bengaluru",
    "vendor_type": "company",
    "experience": 5,
    "dob": "1995-05-15",
    "gender": "male",
    "id_proof": "AADHAAR-123456",
    "about": "",
    "profile_image": "",
    "role": "VENDOR"
  }
}


API for Check Phone Number (Vendor)
url : (http://192.168.1.36:9000/api/auth/check-phone/)
method : POST
params :-
mobile:9123400002
role:VENDOR
response :-
{
  "status": "success",
  "is_registered": true,
  "mobile": "9123400002",
  "message": "Phone number '9123400002' is already registered.",
  "user": {
    "user_id": 145,
    "user_code": "VEN047",
    "name": "Rajesh Sharma",
    "role": "VENDOR",
    "email": "rajesh.doc@elecmart.test"
  },
  "matches_role": true
}


API for Send OTP (Vendor)
url : (http://192.168.1.36:9000/api/auth/send-otp/)
method : POST
params :-
mobile:9123400002
purpose:login
role:VENDOR
response :-
{
  "status": "success",
  "message": "OTP sent successfully to 9123400002",
  "mobile": "9123400002",
  "otp": "979594",
  "purpose": "login",
  "expires_in_minutes": 10
}


API for Unified Login (Email / Mobile + Password)
url : (http://192.168.1.36:9000/api/auth/login/)
method : POST
params :-
username:9123400002
password:Password123
response :-
{
  "status": "success",
  "message": "Welcome back, Rajesh Sharma!",
  "role": "VENDOR",
  "token": "5a9b371953303060e96c3b8546bf5952691403a39a7ed5a1",
  "token_type": "Bearer",
  "user": {
    "id": "VEN047",
    "user_id": 145,
    "name": "Rajesh Sharma",
    "username": "ven_9123400002",
    "email": "rajesh.doc@elecmart.test",
    "role": "VENDOR"
  }
}


API for Unified OTP Login (Vendor)
url : (http://192.168.1.36:9000/api/auth/otp-login/)
method : POST
params :-
mobile:9123400002
otp:123456
role:VENDOR
response :-
{
  "status": "success",
  "message": "Welcome back, Rajesh Sharma!",
  "role": "VENDOR",
  "token": "5a9b371953303060e96c3b8546bf5952691403a39a7ed5a1",
  "token_type": "Bearer",
  "user": {
    "id": "VEN047",
    "user_id": 145,
    "name": "Rajesh Sharma",
    "username": "ven_9123400002",
    "email": "rajesh.doc@elecmart.test",
    "mobile": "9123400002",
    "role": "VENDOR"
  }
}


API for Vendor Login
url : (http://192.168.1.36:9000/api/vendor/login/)
method : POST
params :-
username:9123400002
password:Password123
response :-
{
  "status": "success",
  "message": "Vendor 'Reliable Electricals' logged in successfully",
  "token": "5a9b371953303060e96c3b8546bf5952691403a39a7ed5a1",
  "token_type": "Bearer",
  "role": "VENDOR",
  "vendor": {
    "id": "VEN047",
    "vendor_id": 47,
    "vendor_code": "VEN047",
    "user_id": 145,
    "name": "Rajesh Sharma",
    "company_name": "Reliable Electricals",
    "contact": "9123400002",
    "mobile": "9123400002",
    "email": "rajesh.doc@elecmart.test",
    "category": "Electrical",
    "location": "Bengaluru",
    "address": "12 MG Road, Bengaluru",
    "vendor_type": "company",
    "experience": 5,
    "dob": "1995-05-15",
    "gender": "male",
    "id_proof": "AADHAAR-123456",
    "about": "",
    "profile_image": "",
    "role": "VENDOR"
  }
}


API for Service Category Selection (List Categories)
url : (http://192.168.1.36:9000/api/provider/categories/)
method : GET
headers :-
Authorization: Bearer <token>
response :-
{
  "status": "success",
  "categories": [
    {
      "id": 28,
      "name": "AC & Appliance"
    },
    {
      "id": 31,
      "name": "Carpentry"
    },
    {
      "id": 29,
      "name": "Cleaning"
    },
    {
      "id": 27,
      "name": "Electrical"
    },
    {
      "id": 33,
      "name": "Home Renovation"
    },
    {
      "id": 30,
      "name": "Painting"
    },
    {
      "id": 32,
      "name": "Pest Control"
    },
    {
      "id": 26,
      "name": "Plumbing"
    }
  ]
}


API for Update Provider Profile
url : (http://192.168.1.36:9000/api/provider/profile/)
method : POST
headers :-
Authorization: Bearer <token>
params :-
business_name:Reliable Electricals
contact_phone:9123400002
city:Bengaluru
category:Electrical
experience_years:5
bio:Licensed residential electrician
response :-
{
  "status": "success",
  "message": "Provider profile updated successfully"
}


API for Get Provider Profile
url : (http://192.168.1.36:9000/api/provider/profile/)
method : GET
headers :-
Authorization: Bearer <token>
response :-
{
  "status": "success",
  "provider": {
    "id": 47,
    "name": "Rajesh Sharma",
    "business_name": "Reliable Electricals",
    "email": "rajesh.doc@elecmart.test",
    "phone": "9123400002",
    "city": "Bengaluru",
    "category": "Electrical",
    "experience_years": 5,
    "bio": "Licensed residential electrician",
    "profile_image": null,
    "is_verified": true,
    "is_available": true,
    "kyc_status": "approved",
    "rating": 4.8
  }
}


API for Submit Verification Documents
url : (http://192.168.1.36:9000/api/provider/documents/)
method : POST
headers :-
Authorization: Bearer <token>
params :-
id_type:aadhaar
id_number:123456789012
response :-
{
  "status": "success",
  "message": "Documents submitted for verification",
  "kyc_status": "pending"
}


API for Get Verification Documents
url : (http://192.168.1.36:9000/api/provider/documents/)
method : GET
headers :-
Authorization: Bearer <token>
response :-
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


API for Toggle Service Availability
url : (http://192.168.1.36:9000/api/provider/availability/toggle/)
method : POST
headers :-
Authorization: Bearer <token>
params :-
is_available:True
response :-
{
  "status": "success",
  "is_available": true,
  "message": "Status set to ONLINE & AVAILABLE"
}


API for List Assigned Bookings
url : (http://192.168.1.36:9000/api/provider/bookings/?tab=pending)
method : GET
headers :-
Authorization: Bearer <token>
response :-
{
  "status": "success",
  "tab": "pending",
  "count": 1,
  "bookings": [
    {
      "booking_id": 26,
      "service_name": "Kitchen Sink Repair",
      "customer_name": "Amit Kumar",
      "customer_phone": "",
      "service_location": "Flat 304, 5th Main, Bengaluru 560034",
      "booking_date": "2026-12-20",
      "time_slot": "09:00 AM - 11:00 AM",
      "status": "assigned",
      "status_display": "Provider Assigned / Awaiting Acceptance",
      "total_amount": 300.0,
      "payment_mode": "COD",
      "payment_status": "pending",
      "created_at": "2026-12-03 15:12"
    }
  ]
}


API for View Booking & Customer Details
url : (http://192.168.1.36:9000/api/provider/bookings/26/)
method : GET
headers :-
Authorization: Bearer <token>
response :-
{
  "status": "success",
  "booking": {
    "booking_id": 26,
    "service_name": "Kitchen Sink Repair",
    "customer_name": "Amit Kumar",
    "customer_phone": "",
    "service_location": "Flat 304, 5th Main, Bengaluru 560034",
    "booking_date": "2026-12-20",
    "time_slot": "09:00 AM - 11:00 AM",
    "status": "assigned",
    "status_display": "Provider Assigned / Awaiting Acceptance",
    "total_amount": 300.0,
    "payment_mode": "COD",
    "payment_status": "pending",
    "customer_notes": "Ring doorbell twice"
  }
}


API for Accept / Reject Booking
url : (http://192.168.1.36:9000/api/provider/bookings/26/respond/)
method : POST
headers :-
Authorization: Bearer <token>
params :-
action:accept
response :-
{
  "status": "success",
  "message": "Booking accepted. Customer has been notified."
}


API for Update Job Status (Heading)
url : (http://192.168.1.36:9000/api/provider/bookings/26/status/)
method : POST
headers :-
Authorization: Bearer <token>
params :-
status:heading
response :-
{
  "status": "success",
  "message": "Status updated: You are on the way to the customer location.",
  "booking_status": "heading"
}


API for Update Job Status (In Progress)
url : (http://192.168.1.36:9000/api/provider/bookings/26/status/)
method : POST
headers :-
Authorization: Bearer <token>
params :-
status:in_progress
response :-
{
  "status": "success",
  "message": "Status updated: Service work started.",
  "booking_status": "in_progress"
}


API for Complete Service with 6-Digit OTP
url : (http://192.168.1.36:9000/api/provider/bookings/26/complete/)
method : POST
headers :-
Authorization: Bearer <token>
params :-
otp:654321
response :-
{
  "status": "success",
  "message": "Service marked as Completed! \u20b9240.00 credited to your wallet.",
  "payout_credited": 240.0,
  "wallet_balance": 240.0
}


API for Booking History (Completed)
url : (http://192.168.1.36:9000/api/provider/bookings/?tab=completed)
method : GET
headers :-
Authorization: Bearer <token>
response :-
{
  "status": "success",
  "tab": "completed",
  "count": 1,
  "bookings": [
    {
      "booking_id": 26,
      "service_name": "Kitchen Sink Repair",
      "customer_name": "Amit Kumar",
      "customer_phone": "",
      "service_location": "Flat 304, 5th Main, Bengaluru 560034",
      "booking_date": "2026-12-20",
      "time_slot": "09:00 AM - 11:00 AM",
      "status": "completed",
      "status_display": "Service Completed",
      "total_amount": 300.0,
      "payment_mode": "COD",
      "payment_status": "PAID",
      "created_at": "2026-12-03 15:12"
    }
  ]
}


API for Earnings Summary
url : (http://192.168.1.36:9000/api/provider/earnings/)
method : GET
headers :-
Authorization: Bearer <token>
response :-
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
      "id": 83,
      "amount": 240.0,
      "type": "credit",
      "description": "Earnings for Service Booking #26",
      "created_at": "2026-12-03 15:12"
    }
  ]
}
