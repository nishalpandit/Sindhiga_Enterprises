import tempfile
import shutil
from datetime import date, timedelta
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from .models import (
    Category,
    Coupon,
    CustomerAddress,
    CustomerNotification,
    DeliveryPartnerProfile,
    Product,
    ProductCategory,
    ProductImage,
    ProductOrder,
    ProductSubCategory,
    PromotionalBanner,
    QuickService,
    ServiceBooking,
    ServiceTimeSlot,
    SubCategory,
    VendorProfile,
)

User = get_user_model()


class CustomerFlowchartAPITests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin = User.objects.create_superuser(
            username='admin_test',
            email='admin@test.local',
            password='Password123!',
            role='ADMIN',
        )
        self.provider = User.objects.create_user(
            username='prov_test',
            email='prov@test.local',
            password='Password123!',
            role='SERVICE_PROVIDER',
            first_name='Ramesh',
            last_name='Verma',
        )
        VendorProfile.objects.create(
            user=self.provider,
            mobile='9876540001',
            company_name='Verma Electricals',
            location='Ranchi',
            experience=6,
        )
        self.rider = User.objects.create_user(
            username='rider_test',
            email='rider@test.local',
            password='Password123!',
            role='DELIVERY_PARTNER',
            first_name='Vikash',
            last_name='Kumar',
        )
        DeliveryPartnerProfile.objects.create(
            user=self.rider,
            phone_number='9876540002',
            vehicle_type='Bike',
            vehicle_number='JH-01-AB-1234',
            is_verified=True,
        )

        # Product Catalog setup
        self.pcat = ProductCategory.objects.create(name='Switches & Sockets', slug='switches-sockets')
        self.psub = ProductSubCategory.objects.create(category=self.pcat, name='Modular Switches', slug='modular-switches')
        self.product = Product.objects.create(
            title='Anchor Roma 6A Switch',
            slug='anchor-roma-6a-switch',
            category=self.pcat,
            subcategory=self.psub,
            brand='Anchor',
            mrp_price=Decimal('500.00'),
            sale_price=Decimal('300.00'),
            stock_quantity=5,
            sku='ANC-6A-001',
            image_url='https://cdn.example.com/switch-main.jpg',
            is_featured=True,
        )
        self.draft_product = Product.objects.create(
            title='Draft Item',
            slug='draft-item',
            category=self.pcat,
            mrp_price=Decimal('100.00'),
            sale_price=Decimal('80.00'),
            stock_quantity=10,
            status='draft',
        )
        self.coupon = Coupon.objects.create(
            code='SAVE50',
            description='Flat â‚¹50 off',
            discount_type='fixed',
            discount_value=Decimal('50.00'),
            min_order_amount=Decimal('200.00'),
        )
        self.future_coupon = Coupon.objects.create(
            code='FUTURE20',
            description='Starts next week',
            discount_type='percentage',
            discount_value=Decimal('20.00'),
            min_order_amount=Decimal('100.00'),
            valid_from=timezone.now() + timedelta(days=3),
        )

        # Home Services setup (mix of subcategory-linked, category-direct, and legacy job category)
        self.scat = Category.objects.create(name='Electrician', service_type='quick_service', status='active')
        self.ssub = SubCategory.objects.create(category=self.scat, name='Wiring & Switches', status='active')
        self.job_cat = Category.objects.create(name='Legacy Construction Bidding', service_type='job', status='active')

        self.service_sub = QuickService.objects.create(
            vendor=self.provider,
            title='Switchboard Repair',
            category=self.scat,
            subcategory=self.ssub,
            base_price=Decimal('299.00'),
            service_packages=[{'name': 'Standard Check', 'price': 299}, {'name': 'Full Board Replace', 'price': 599}],
            inclusions=['Safety check', 'Testing'],
            exclusions=['Spare hardware cost'],
            duration='45 mins',
            status='active',
        )
        self.service_direct = QuickService.objects.create(
            vendor=self.provider,
            title='MCB Trip Inspection',
            category=self.scat,
            subcategory=None,
            base_price=Decimal('249.00'),
            duration='30 mins',
            status='active',
        )
        self.job_only_service = QuickService.objects.create(
            vendor=self.provider,
            title='Building Contract',
            category=self.job_cat,
            base_price=Decimal('5000.00'),
            status='active',
        )
        self.slot = ServiceTimeSlot.objects.create(
            start_time='10:00 AM',
            end_time='12:00 PM',
            label='10:00 AM - 12:00 PM (Morning)',
            order=1,
            is_active=True,
        )

    def _auth_customer(self, mobile='9876500111', name='Ananya Sen'):
        r1 = self.client.post('/api/customer/auth/send-otp/', {'mobile': mobile})
        self.assertEqual(r1.status_code, 200)
        otp = r1.json()['otp']
        r2 = self.client.post('/api/customer/auth/verify-otp/', {'mobile': mobile, 'otp': otp, 'name': name})
        self.assertEqual(r2.status_code, 200)
        data = r2.json()
        return data['user']['user_id'], {'HTTP_AUTHORIZATION': f"Bearer {data['token']}"}

    def test_section_a_auth_profile_addresses_and_block(self):
        uid, headers = self._auth_customer()

        # Profile GET & UPDATE
        res_p = self.client.get('/api/customer/profile/', **headers)
        self.assertEqual(res_p.status_code, 200)
        self.assertEqual(res_p.json()['profile']['role'], 'CUSTOMER')

        res_upd = self.client.post(
            '/api/customer/profile/',
            {'name': 'Ananya Roy', 'email': 'ananya@example.com', 'city': 'Ranchi'},
            **headers,
        )
        self.assertEqual(res_upd.status_code, 200)
        self.assertEqual(res_upd.json()['profile']['name'], 'Ananya Roy')

        # Dashboard accepts CUSTOMER role as well as USER
        res_dash = self.client.get('/api/user/dashboard/', **headers)
        self.assertEqual(res_dash.status_code, 200)

        # Multiple Addresses: first auto-default, second set-default, delete default promotes first
        a1 = self.client.post(
            '/api/customer/addresses/',
            {'title': 'Home', 'address_line_1': '12 Main Rd', 'city': 'Ranchi', 'state': 'Jharkhand', 'pincode': '834001', 'latitude': '23.3441'},
            **headers,
        )
        self.assertEqual(a1.status_code, 201)
        a1_id = a1.json()['address_id']
        self.assertTrue(a1.json()['address']['is_default'])

        a2 = self.client.post(
            '/api/customer/addresses/',
            {'title': 'Office', 'address_line_1': 'Tech Park', 'city': 'Ranchi', 'state': 'Jharkhand', 'pincode': '834002', 'is_default': 'true'},
            **headers,
        )
        self.assertEqual(a2.status_code, 201)
        a2_id = a2.json()['address_id']
        self.assertTrue(a2.json()['address']['is_default'])

        # Delete current default -> a1 should automatically become default
        res_del = self.client.delete(f'/api/customer/addresses/{a2_id}/', **headers)
        self.assertEqual(res_del.status_code, 200)
        self.assertTrue(CustomerAddress.objects.get(id=a1_id).is_default)

        # Invalid coordinate validation returns 400 cleanly
        bad_addr = self.client.post(
            '/api/customer/addresses/',
            {'title': 'Bad', 'address_line_1': 'X', 'city': 'R', 'state': 'J', 'pincode': '834001', 'latitude': 'not-a-number'},
            **headers,
        )
        self.assertEqual(bad_addr.status_code, 400)

        # Block customer enforcement (Admin block)
        user_obj = User.objects.get(id=uid)
        user_obj.is_active = False
        user_obj.save(update_fields=['is_active'])
        self.assertEqual(self.client.get('/api/customer/profile/', **headers).status_code, 401)
        self.assertEqual(self.client.post('/api/customer/auth/send-otp/', {'mobile': '9876500111'}).status_code, 403)

        # Unblock and test Logout revokes Bearer token
        user_obj.is_active = True
        user_obj.save(update_fields=['is_active'])
        self.assertEqual(self.client.post('/api/customer/auth/logout/', **headers).status_code, 200)
        self.assertEqual(self.client.get('/api/customer/profile/', **headers).status_code, 401)

    def test_section_b_ecommerce_full_flow(self):
        uid, headers = self._auth_customer(mobile='9876500222', name='Rohan Das')
        addr_res = self.client.post(
            '/api/customer/addresses/',
            {'title': 'Home', 'address_line_1': '44 Circular Rd', 'city': 'Ranchi', 'state': 'Jharkhand', 'pincode': '834001'},
            **headers,
        )
        addr_id = addr_res.json()['address_id']

        # Categories & Products filter (draft excluded)
        cats = self.client.get('/api/ecommerce/categories/').json()
        self.assertEqual(len(cats['categories']), 1)

        prods = self.client.get('/api/ecommerce/products/?brand=Anchor&in_stock=true').json()
        self.assertEqual(prods['count'], 1)
        self.assertEqual(prods['products'][0]['id'], self.product.id)

        # Wishlist toggle & Move to cart
        wt = self.client.post('/api/ecommerce/wishlist/toggle/', {'product_id': self.product.id}, **headers)
        self.assertTrue(wt.json()['is_in_wishlist'])
        mtc = self.client.post('/api/ecommerce/wishlist/move-to-cart/', {'product_id': self.product.id}, **headers)
        self.assertEqual(mtc.status_code, 200)

        # Bad quantity validation -> 400
        self.assertEqual(self.client.post('/api/ecommerce/cart/add/', {'product_id': self.product.id, 'quantity': 'abc'}, **headers).status_code, 400)

        # Update cart qty to 2 -> subtotal 600 (free delivery >= 499)
        upd = self.client.post('/api/ecommerce/cart/update/', {'product_id': self.product.id, 'quantity': 2}, **headers)
        self.assertEqual(upd.status_code, 200)

        # Coupon validation (future valid_from rejected; valid coupon uses cart fallback)
        self.assertEqual(self.client.post('/api/ecommerce/coupons/apply/', {'code': 'FUTURE20'}, **headers).status_code, 400)
        c_ok = self.client.post('/api/ecommerce/coupons/apply/', {'code': 'SAVE50'}, **headers)
        self.assertEqual(c_ok.status_code, 200)
        self.assertEqual(c_ok.json()['final_amount'], 550.0)

        # Unpurchased/undelivered review rejected (403)
        rev_blocked = self.client.post(f'/api/ecommerce/products/{self.product.id}/review/', {'rating': 5}, **headers)
        self.assertEqual(rev_blocked.status_code, 403)

        # Add money to wallet & checkout using WALLET
        self.client.post('/api/customer/wallet/add-money/', {'amount': '600.00', 'reference_id': 'TOPUP1'}, **headers)
        chk = self.client.post(
            '/api/ecommerce/checkout/',
            {'address_id': addr_id, 'payment_method': 'WALLET', 'coupon_code': 'SAVE50'},
            **headers,
        )
        self.assertEqual(chk.status_code, 201)
        order_id = chk.json()['order_id']
        self.assertEqual(chk.json()['payment_status'], 'PAID')
        self.assertEqual(chk.json()['total_amount'], 550.0)

        # Wallet balance decreased from 600 to 50
        self.assertEqual(self.client.get('/api/customer/wallet/', **headers).json()['wallet']['balance'], 50.0)

        # Cancel paid order -> stock restored (5) + â‚¹550 refunded to wallet
        can = self.client.post(f'/api/ecommerce/orders/{order_id}/cancel/', {'reason': 'Ordered by mistake'}, **headers)
        self.assertEqual(can.status_code, 200)
        self.assertTrue(can.json()['refunded_to_wallet'])
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 5)
        self.assertEqual(self.client.get('/api/customer/wallet/', **headers).json()['wallet']['balance'], 600.0)

        # Second order: ONLINE pending -> confirm payment -> Admin pack & assign -> Rider deliver -> Return & Review
        self.client.post('/api/ecommerce/cart/add/', {'product_id': self.product.id, 'quantity': 1}, **headers)
        chk2 = self.client.post('/api/ecommerce/checkout/', {'address_id': addr_id, 'payment_method': 'ONLINE'}, **headers)
        self.assertEqual(chk2.status_code, 201)
        self.assertEqual(chk2.json()['payment_status'], 'PENDING')
        o2_id = chk2.json()['order_id']
        otp = chk2.json()['delivery_otp']

        pconf = self.client.post(f'/api/ecommerce/orders/{o2_id}/payment/confirm/', {'transaction_id': 'RAZOR_12345'}, **headers)
        self.assertEqual(pconf.status_code, 200)
        self.assertEqual(pconf.json()['order']['payment_status'], 'PAID')

        # Admin packs + assigns rider, Rider picks up & delivers
        admin_hdrs = {'HTTP_AUTHORIZATION': f"Bearer {self._token_for(self.admin)}"}
        rider_hdrs = {'HTTP_AUTHORIZATION': f"Bearer {self._token_for(self.rider)}"}
        self.assertEqual(self.client.post(f'/api/admin/orders/{o2_id}/status/', {'status': 'PACKED'}, **admin_hdrs).status_code, 200)
        self.assertEqual(self.client.post(f'/api/admin/orders/{o2_id}/assign-delivery/', {'partner_id': self.rider.id}, **admin_hdrs).status_code, 200)
        self.assertEqual(self.client.post(f'/api/delivery/orders/{o2_id}/respond/', {'action': 'accept'}, **rider_hdrs).status_code, 200)
        self.assertEqual(self.client.post(f'/api/delivery/orders/{o2_id}/pickup/', **rider_hdrs).status_code, 200)
        self.assertEqual(self.client.post(f'/api/delivery/orders/{o2_id}/out-for-delivery/', **rider_hdrs).status_code, 200)
        self.assertEqual(self.client.post(f'/api/delivery/orders/{o2_id}/verify-complete/', {'otp': otp}, **rider_hdrs).status_code, 200)

        # Tracking endpoint shows timeline & DELIVERED + notification sent
        trk = self.client.get(f'/api/ecommerce/orders/{o2_id}/track/', **headers)
        self.assertEqual(trk.status_code, 200)
        self.assertEqual(trk.json()['tracking']['order_status'], 'DELIVERED')

        # Verified product review allowed now
        self.assertEqual(self.client.get('/api/ecommerce/reviews/pending/', **headers).json()['count'], 1)
        rev_ok = self.client.post(f'/api/ecommerce/products/{self.product.id}/review/', {'rating': 5, 'review_text': 'Solid quality!'}, **headers)
        self.assertEqual(rev_ok.status_code, 201)
        self.assertEqual(self.client.get(f'/api/ecommerce/products/{self.product.id}/reviews/').json()['reviews_count'], 1)
        self.assertEqual(self.client.get('/api/ecommerce/reviews/pending/', **headers).json()['count'], 0)

        # Return request flow + Customer GET returns + Admin refund to wallet
        ret = self.client.post(f'/api/ecommerce/orders/{o2_id}/return/', {'reason': 'Wrong variant delivered'}, **headers)
        self.assertEqual(ret.status_code, 201)
        ret_id = ret.json()['return_id']
        self.assertEqual(self.client.post(f'/api/ecommerce/orders/{o2_id}/return/', {'reason': 'Duplicate'}, **headers).status_code, 409)

        rets = self.client.get('/api/ecommerce/returns/', **headers)
        self.assertEqual(rets.status_code, 200)
        self.assertEqual(len(rets.json()['returns']), 1)

        self.assertEqual(self.client.post(f'/api/admin/returns/{ret_id}/action/', {'action': 'refund'}, **admin_hdrs).status_code, 200)
        self.assertEqual(self.client.get('/api/customer/wallet/', **headers).json()['wallet']['balance'], 940.0)  # 600 + (300 + 40 delivery)

    def test_section_c_home_services_full_flow(self):
        _, headers = self._auth_customer(mobile='9876500333', name='Meera Joshi')
        self.client.post(
            '/api/customer/addresses/',
            {'title': 'Home', 'address_line_1': '78 Bariatu', 'city': 'Ranchi', 'state': 'Jharkhand', 'pincode': '834009'},
            **headers,
        )

        # Catalog works cleanly (no Category.is_active crash), includes direct + subcategory services, excludes job category
        cat_res = self.client.get('/api/services/catalog/')
        self.assertEqual(cat_res.status_code, 200)
        cats = cat_res.json()['catalog']
        self.assertEqual(len(cats), 1)
        self.assertEqual(cats[0]['name'], 'Electrician')
        self.assertEqual(len(cats[0]['subcategories'][0]['services']), 1)
        self.assertEqual(len(cats[0]['services']), 1)

        # Browse /api/services/ does not hide admin services when no location is given
        browse = self.client.get('/api/services/')
        self.assertEqual(browse.status_code, 200)
        ids = {s['id'] for s in browse.json()['services']}
        self.assertIn(self.service_direct.id, ids)
        self.assertNotIn(self.job_only_service.id, ids)

        # Service pricing endpoint computes selected package + coupon
        pricing = self.client.get(f'/api/services/{self.service_sub.id}/pricing/?package_name=Full+Board+Replace&coupon_code=SAVE50')
        self.assertEqual(pricing.status_code, 200)
        self.assertEqual(pricing.json()['pricing']['subtotal'], 599.0)
        self.assertEqual(pricing.json()['pricing']['final_amount'], 549.0)

        # Past date rejected
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        self.assertEqual(
            self.client.post('/api/services/book-with-slot/', {'service_id': self.service_sub.id, 'booking_date': yesterday, 'time_slot_id': self.slot.id}, **headers).status_code,
            400,
        )

        # Top up wallet & book for tomorrow using WALLET with package variant
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        self.client.post('/api/customer/wallet/add-money/', {'amount': '700.00'}, **headers)
        bk1 = self.client.post(
            '/api/services/book-with-slot/',
            {
                'service_id': self.service_sub.id,
                'booking_date': tomorrow,
                'time_slot_id': self.slot.id,
                'package_name': 'Full Board Replace',
                'payment_method': 'WALLET',
            },
            **headers,
        )
        self.assertEqual(bk1.status_code, 201)
        b1_id = bk1.json()['booking_id']
        self.assertEqual(bk1.json()['total_amount'], 599.0)
        self.assertEqual(bk1.json()['payment_status'], 'PAID')

        # Cancel paid booking -> refunds to wallet
        b_cancel = self.client.post(f'/api/services/my-bookings/{b1_id}/cancel/', {'reason': 'Rescheduling'}, **headers)
        self.assertEqual(b_cancel.status_code, 200)
        self.assertTrue(b_cancel.json()['refunded_to_wallet'])
        self.assertEqual(self.client.get('/api/customer/wallet/', **headers).json()['wallet']['balance'], 700.0)

        # Second booking -> COD -> Admin assigns provider -> Provider accepts/heads/completes -> Pending review & submit review
        bk2 = self.client.post(
            '/api/services/book-with-slot/',
            {'service_id': self.service_direct.id, 'booking_date': tomorrow, 'time_slot_id': self.slot.id, 'payment_method': 'COD'},
            **headers,
        )
        self.assertEqual(bk2.status_code, 201)
        b2_id = bk2.json()['booking_id']
        otp = bk2.json()['otp_code']

        admin_hdrs = {'HTTP_AUTHORIZATION': f"Bearer {self._token_for(self.admin)}"}
        prov_hdrs = {'HTTP_AUTHORIZATION': f"Bearer {self._token_for(self.provider)}"}
        self.assertEqual(self.client.post(f'/api/admin/service-bookings/{b2_id}/assign-provider/', {'provider_id': self.provider.id}, **admin_hdrs).status_code, 200)
        self.assertEqual(self.client.post(f'/api/provider/bookings/{b2_id}/respond/', {'action': 'accept'}, **prov_hdrs).status_code, 200)
        self.assertEqual(self.client.post(f'/api/provider/bookings/{b2_id}/status/', {'status': 'heading'}, **prov_hdrs).status_code, 200)
        self.assertEqual(self.client.post(f'/api/provider/bookings/{b2_id}/status/', {'status': 'in_progress'}, **prov_hdrs).status_code, 200)
        self.assertEqual(self.client.post(f'/api/provider/bookings/{b2_id}/complete/', {'otp': otp}, **prov_hdrs).status_code, 200)

        bdet = self.client.get(f'/api/services/my-bookings/{b2_id}/', **headers).json()['booking']
        self.assertEqual(bdet['status'], 'completed')
        self.assertTrue(bdet['can_review'])

        pend = self.client.get('/api/customer/services/reviews/pending/', **headers)
        self.assertEqual(pend.status_code, 200)
        self.assertEqual(pend.json()['count'], 1)

        srev = self.client.post('/api/customer/services/reviews/submit/', {'booking_id': b2_id, 'rating': 5, 'comment': 'Quick fix!'}, **headers)
        self.assertEqual(srev.status_code, 201)
        self.assertEqual(self.client.get(f'/api/services/{self.service_direct.id}/reviews/').json()['total_reviews'], 1)

        # Unified History includes booking
        hist = self.client.get('/api/customer/history/?type=booking', **headers)
        self.assertEqual(hist.status_code, 200)
        self.assertEqual(len(hist.json()['history']), 2)

    def test_section_d_common_features(self):
        _, headers = self._auth_customer(mobile='9876500444', name='Kabir Lal')
        PromotionalBanner.objects.create(
            title='Monsoon Electrical Sale',
            subtitle='Up to 25% OFF on switches',
            badge_text='SALE',
            banner_type='ecommerce',
            coupon=self.coupon,
            is_active=True,
        )
        PromotionalBanner.objects.create(
            title='Expired Banner',
            banner_type='ecommerce',
            is_active=True,
            valid_until=timezone.now() - timedelta(days=1),
        )

        # Banners & Offers
        offers = self.client.get('/api/customer/offers/?banner_type=ecommerce')
        self.assertEqual(offers.status_code, 200)
        self.assertEqual(len(offers.json()['banners']), 1)
        self.assertEqual(offers.json()['banners'][0]['title'], 'Monsoon Electrical Sale')
        self.assertTrue(any(c['code'] == 'SAVE50' for c in offers.json()['offers']))

        # Device registration & notifications
        reg = self.client.post('/api/customer/notifications/register-device/', {'token': 'fcm_tok_123', 'platform': 'android'}, **headers)
        self.assertEqual(reg.status_code, 200)

        self.client.post('/api/customer/wallet/add-money/', {'amount': '150.00'}, **headers)
        notifs = self.client.get('/api/customer/notifications/?unread_only=true', **headers).json()
        self.assertGreaterEqual(notifs['unread_count'], 1)
        read_all = self.client.post('/api/customer/notifications/read/', {'mark_all': 'true'}, **headers).json()
        self.assertEqual(read_all['unread_count'], 0)

        # Support Info, Support Ticket + Reply, Feedback & Complaints + Admin response
        self.assertEqual(self.client.get('/api/customer/support/info/').status_code, 200)

        t_res = self.client.post(
            '/api/customer/support/tickets/',
            {'category': 'payment', 'subject': 'Wallet inquiry', 'message': 'Checking my balance'},
            **headers,
        )
        self.assertEqual(t_res.status_code, 201)
        t_num = t_res.json()['ticket']['ticket_number']

        rep = self.client.post(f'/api/customer/support/tickets/{t_num}/reply/', {'message': 'Thanks, please check.'}, **headers)
        self.assertEqual(rep.status_code, 201)

        fb = self.client.post(
            '/api/customer/feedback/',
            {'ticket_type': 'feedback', 'subject': 'Great app', 'message': 'Smooth experience', 'rating': 5},
            **headers,
        )
        self.assertEqual(fb.status_code, 201)
        self.assertEqual(len(self.client.get('/api/customer/feedback/', **headers).json()['items']), 1)

        admin_hdrs = {'HTTP_AUTHORIZATION': f"Bearer {self._token_for(self.admin)}"}
        alist = self.client.get('/api/admin/support-feedback/', **admin_hdrs)
        self.assertEqual(alist.status_code, 200)
        self.assertEqual(len(alist.json()['tickets']), 2)

        aresp = self.client.post(
            f'/api/admin/support-feedback/{t_num}/respond/',
            {'status': 'resolved', 'admin_response': 'Your wallet balance has been verified.'},
            **admin_hdrs,
        )
        self.assertEqual(aresp.status_code, 200)
        self.assertEqual(aresp.json()['ticket']['status'], 'resolved')
        self.assertEqual(self.client.get(f'/api/customer/support/tickets/{t_num}/', **headers).json()['ticket']['status'], 'resolved')

        # Cross-user isolation checks
        _, other_headers = self._auth_customer(mobile='9876500999', name='Intruder User')
        self.assertEqual(self.client.get(f'/api/customer/support/tickets/{t_num}/', **other_headers).status_code, 404)
        self.assertEqual(self.client.post(f'/api/customer/support/tickets/{t_num}/reply/', {'message': 'Hijack'}, **other_headers).status_code, 404)

    def test_cross_user_and_insufficient_balance_guards(self):
        _, hdrs_a = self._auth_customer(mobile='9876500555', name='User A')
        _, hdrs_b = self._auth_customer(mobile='9876500666', name='User B')

        addr_a = self.client.post(
            '/api/customer/addresses/',
            {'title': 'Home', 'address_line_1': 'A Street', 'city': 'Ranchi', 'state': 'Jharkhand', 'pincode': '834001'},
            **hdrs_a,
        ).json()['address_id']

        # User B cannot access, modify, or set default User A's address
        self.assertEqual(self.client.get(f'/api/customer/addresses/{addr_a}/', **hdrs_b).status_code, 404)
        self.assertEqual(self.client.post(f'/api/customer/addresses/{addr_a}/set-default/', **hdrs_b).status_code, 404)

        # User A adds product exceeding stock -> 400
        self.assertEqual(self.client.post('/api/ecommerce/cart/add/', {'product_id': self.product.id, 'quantity': 99}, **hdrs_a).status_code, 400)

        # User A tries WALLET checkout with â‚¹0 balance -> 400 & stock unchanged
        self.assertEqual(self.client.post('/api/ecommerce/cart/add/', {'product_id': self.product.id, 'quantity': 1}, **hdrs_a).status_code, 200)
        fail_chk = self.client.post('/api/ecommerce/checkout/', {'address_id': addr_a, 'payment_method': 'WALLET'}, **hdrs_a)
        self.assertEqual(fail_chk.status_code, 400)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 5)

        # Place COD order for User A, verify User B cannot view/track/cancel it
        ok_chk = self.client.post('/api/ecommerce/checkout/', {'address_id': addr_a, 'payment_method': 'COD'}, **hdrs_a)
        self.assertEqual(ok_chk.status_code, 201)
        oid = ok_chk.json()['order_id']
        self.assertEqual(self.client.get(f'/api/ecommerce/orders/{oid}/', **hdrs_b).status_code, 404)
        self.assertEqual(self.client.post(f'/api/ecommerce/orders/{oid}/cancel/', **hdrs_b).status_code, 404)

    def test_service_provider_role_consistency(self):
        # 1. Unified OTP login with role=SERVICE_PROVIDER creates SERVICE_PROVIDER (never CUSTOMER/USER or VENDOR)
        s_otp = self.client.post('/api/auth/send-otp/', {'mobile': '9876599001'}).json()['otp']
        prov_login = self.client.post(
            '/api/auth/otp-login/',
            {'mobile': '9876599001', 'otp': s_otp, 'role': 'SERVICE_PROVIDER'},
        )
        self.assertEqual(prov_login.status_code, 200)
        self.assertEqual(prov_login.json()['role'], 'SERVICE_PROVIDER')
        self.assertEqual(User.objects.get(id=prov_login.json()['user']['user_id']).role, 'SERVICE_PROVIDER')

        # 2. Check-phone & login OTP work with role=SERVICE_PROVIDER
        chk = self.client.post('/api/auth/check-phone/', {'mobile': '9876599001', 'role': 'SERVICE_PROVIDER'})
        self.assertTrue(chk.json()['matches_role'])
        self.assertEqual(self.client.post('/api/auth/send-otp/', {'mobile': '9876599001', 'purpose': 'login', 'role': 'SERVICE_PROVIDER'}).status_code, 200)

        # 3. Signup endpoint assigns role=SERVICE_PROVIDER and does NOT accept or return category
        signup = self.client.post(
            '/api/vendor/signup/',
            {'name': 'Kiran Electrics', 'mobile': '9876599002', 'password': 'Password123', 'dob': '1994-03-10', 'category': 'Switches & Sockets'},
        )
        self.assertEqual(signup.status_code, 201)
        self.assertEqual(signup.json()['role'], 'SERVICE_PROVIDER')
        self.assertEqual(signup.json()['vendor']['role'], 'SERVICE_PROVIDER')
        self.assertNotIn('category', signup.json()['vendor'])

        # 4. Existing SERVICE_PROVIDER user accesses provider/vendor endpoints cleanly (no jobs/bids/credits/category)
        prov_hdrs = {'HTTP_AUTHORIZATION': f"Bearer {self._token_for(self.provider)}"}
        p_prof = self.client.get('/api/provider/profile/', **prov_hdrs)
        self.assertEqual(p_prof.status_code, 200)
        self.assertEqual(p_prof.json()['provider']['role'], 'SERVICE_PROVIDER')
        self.assertNotIn('category', p_prof.json()['provider'])
        self.assertNotIn('category_id', p_prof.json()['provider'])
        prof_v2 = self.client.get('/api/vendor/profile/', **prov_hdrs)
        self.assertEqual(prof_v2.status_code, 200)
        self.assertNotIn('available_bids', prof_v2.json()['vendor'])
        self.assertNotIn('category', prof_v2.json()['vendor'])

        dash_res = self.client.get('/api/vendor/dashboard/', **prov_hdrs)
        self.assertEqual(dash_res.status_code, 200)
        dash_json = dash_res.json()
        self.assertNotIn('jobs', dash_json)
        self.assertNotIn('remaining_credits', dash_json['stats'])
        self.assertNotIn('active_bids_count', dash_json['stats'])

        self.assertEqual(self.client.post('/api/vendor/toggle-online/', {'is_online': True}, **prov_hdrs).status_code, 200)
        self.assertEqual(self.client.get('/api/vendor/schedule/', **prov_hdrs).status_code, 200)
        self.assertEqual(self.client.get('/api/vendor/kyc/status/', **prov_hdrs).status_code, 200)
        earn = self.client.get('/api/vendor/earnings/', **prov_hdrs)
        self.assertEqual(earn.status_code, 200)
        self.assertNotIn('completed_jobs_count', earn.json()['data'])

        # 4b. Service categories endpoint excludes legacy job-only categories
        cats_res = self.client.get('/api/provider/categories/', **prov_hdrs)
        self.assertEqual(cats_res.status_code, 200)
        cat_names = [c['name'] for c in cats_res.json()['categories']]
        self.assertIn('Electrician', cat_names)
        self.assertNotIn('Legacy Construction Bidding', cat_names)

        # 5. Customer cannot access /api/provider/profile/, and customer dashboard has no jobs/bids
        _, cust_hdrs = self._auth_customer(mobile='9876599003', name='Customer Only')
        self.assertEqual(self.client.get('/api/provider/profile/', **cust_hdrs).status_code, 403)
        cdash = self.client.get('/api/user/dashboard/', **cust_hdrs)
        self.assertEqual(cdash.status_code, 200)
        self.assertNotIn('recent_jobs', cdash.json()['data'])
        self.assertNotIn('pending_bids_count', cdash.json()['data'])

    def test_admin_service_provider_verification(self):
        tmp_media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp_media, True)
        tiny_png = (
            b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01'
            b'\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc`\x00\x00'
            b'\x00\x02\x00\x01H\xaf\xa4q\x00\x00\x00\x00IEND\xaeB`\x82'
        )
        with override_settings(MEDIA_ROOT=tmp_media):
            prov_hdrs = {'HTTP_AUTHORIZATION': f"Bearer {self._token_for(self.provider)}"}
            sub = self.client.post(
                '/api/provider/documents/',
                {
                    'id_type': 'aadhaar',
                    'id_number': '123456789012',
                    'id_document_front': SimpleUploadedFile('front.png', tiny_png, content_type='image/png'),
                    'id_document_back': SimpleUploadedFile('back.png', tiny_png, content_type='image/png'),
                },
                **prov_hdrs,
            )
            self.assertEqual(sub.status_code, 200)
            self.assertEqual(sub.json()['kyc_status'], 'pending')

            admin = User.objects.create_superuser(
                username='superadmin_test',
                email='admin@test.local',
                password='AdminPassword123!',
                role='ADMIN',
            )
            admin_client = Client()
            login_res = admin_client.post('/api/admin/portal/auth/login/', {
                'username': 'superadmin_test',
                'password': 'AdminPassword123!',
            })
            self.assertEqual(login_res.status_code, 200)

            # List pending service providers and inspect KYC doc metadata
            listing = admin_client.get('/api/admin/portal/services/providers/', {'status': 'pending'})
            self.assertEqual(listing.status_code, 200)
            items = listing.json()['data']['providers']['items']
            self.assertEqual(len(items), 1)
            row = items[0]
            self.assertEqual(row['id'], self.provider.id)
            self.assertEqual(row['kyc_status'], 'pending')
            self.assertFalse(row['is_verified'])
            self.assertEqual(row['id_number'], '123456789012')
            self.assertEqual(len(row['kyc_documents']), 2)
            self.assertTrue(all(d['is_image'] for d in row['kyc_documents']))

            # Protected media check works for superuser and blocks anonymous
            doc_url = row['kyc_documents'][0]['url']
            self.assertEqual(self.client.get(doc_url).status_code, 404)
            self.assertEqual(admin_client.get(doc_url).status_code, 200)

            # Reject KYC with admin notes
            rej = admin_client.post(
                f'/api/admin/portal/services/providers/{self.provider.id}/verify/',
                {'action': 'reject', 'admin_notes': 'Back photo unreadable'},
            )
            self.assertEqual(rej.status_code, 200)
            prof_rej = self.client.get('/api/provider/profile/', **prov_hdrs).json()['provider']
            self.assertEqual(prof_rej['kyc_status'], 'rejected')
            self.assertFalse(prof_rej['is_verified'])

            # Approve / Verify KYC
            app = admin_client.post(
                f'/api/admin/portal/services/providers/{self.provider.id}/verify/',
                {'action': 'approve', 'admin_notes': 'All documents verified'},
            )
            self.assertEqual(app.status_code, 200)
            prof_app = self.client.get('/api/provider/profile/', **prov_hdrs).json()['provider']
            self.assertEqual(prof_app['kyc_status'], 'approved')
            self.assertTrue(prof_app['is_verified'])

            # Revoke verification returns status back to pending
            rev = admin_client.post(
                f'/api/admin/portal/services/providers/{self.provider.id}/verify/',
                {'action': 'revoke'},
            )
            self.assertEqual(rev.status_code, 200)
            prof_rev = self.client.get('/api/provider/profile/', **prov_hdrs).json()['provider']
            self.assertEqual(prof_rev['kyc_status'], 'pending')
            self.assertFalse(prof_rev['is_verified'])

    def test_provider_profile_update_and_get_image(self):
        tmp_media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp_media, True)
        tiny_png = (
            b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01'
            b'\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc`\x00\x00'
            b'\x00\x02\x00\x01H\xaf\xa4q\x00\x00\x00\x00IEND\xaeB`\x82'
        )
        with override_settings(MEDIA_ROOT=tmp_media):
            prov_hdrs = {'HTTP_AUTHORIZATION': f"Bearer {self._token_for(self.provider)}"}
            initial = self.client.get('/api/provider/profile/', **prov_hdrs)
            self.assertEqual(initial.status_code, 200)
            self.assertIsNone(initial.json()['provider']['image'])

            upd = self.client.post(
                '/api/provider/profile/',
                {
                    'business_name': 'Reliable Electricals',
                    'contact_phone': '9876501234',
                    'city': 'Bengaluru',
                    'experience_years': '5',
                    'bio': 'Licensed residential electrician',
                    'image': SimpleUploadedFile('provider_avatar.png', tiny_png, content_type='image/png'),
                },
                **prov_hdrs,
            )
            self.assertEqual(upd.status_code, 200)
            upd_body = upd.json()
            self.assertEqual(upd_body['status'], 'success')
            self.assertIn('/media/vendor_profiles/', upd_body['image'])

            self.provider.vendor_profile.refresh_from_db()
            self.assertTrue(bool(self.provider.vendor_profile.image))
            self.assertEqual(
                self.provider.vendor_profile.image.name,
                self.provider.vendor_profile.profile_image.name,
            )

            got = self.client.get('/api/provider/profile/', **prov_hdrs)
            self.assertEqual(got.status_code, 200)
            prov = got.json()['provider']
            self.assertEqual(prov['business_name'], 'Reliable Electricals')
            self.assertEqual(prov['phone'], '9876501234')
            self.assertEqual(prov['city'], 'Bengaluru')
            self.assertNotIn('category', prov)
            self.assertNotIn('category_id', prov)
            self.assertEqual(prov['experience_years'], 5)
            self.assertEqual(prov['bio'], 'Licensed residential electrician')
            self.assertEqual(prov['image'], upd_body['image'])
            self.assertEqual(prov['profile_image'], upd_body['image'])

            # Public vendor profile and admin portal provider listing both expose the uploaded image
            pub = self.client.get(f'/api/vendors/{self.provider.id}/profile/')
            self.assertEqual(pub.status_code, 200)
            self.assertEqual(pub.json()['vendor']['image'], upd_body['image'])
            self.assertEqual(pub.json()['vendor']['profile_image'], upd_body['image'])

            admin = User.objects.create_superuser(
                username='superadmin_avatar_test',
                email='avataradmin@test.local',
                password='AdminPassword123!',
                role='ADMIN',
            )
            admin_client = Client()
            self.assertEqual(
                admin_client.post('/api/admin/portal/auth/login/', {
                    'username': admin.username,
                    'password': 'AdminPassword123!',
                }).status_code,
                200,
            )
            listing = admin_client.get('/api/admin/portal/services/providers/')
            self.assertEqual(listing.status_code, 200)
            items = listing.json()['data']['providers']['items']
            row = next(x for x in items if x['id'] == self.provider.id)
            self.assertIn('/media/vendor_profiles/', row['image'])
            self.assertEqual(row['profile_image'], row['image'])
            self.assertEqual(admin_client.get(row['image']).status_code, 200)

    def test_admin_product_management_robustness(self):
        import io
        from PIL import Image
        tmp_media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp_media, True)
        buf = io.BytesIO()
        Image.new('RGB', (4, 4), color=(130, 36, 56)).save(buf, format='PNG')
        tiny_png = buf.getvalue()
        admin = User.objects.create_superuser(
            username='superadmin_prod_test',
            email='prodadmin@test.local',
            password='AdminPassword123!',
            role='ADMIN',
        )
        admin_client = Client()
        self.assertEqual(
            admin_client.post('/api/admin/portal/auth/login/', {
                'username': admin.username,
                'password': 'AdminPassword123!',
            }).status_code,
            200,
        )
        sub = ProductSubCategory.objects.create(
            category=self.pcat,
            name='Ceiling Fans',
            slug='ceiling-fans',
        )
        with override_settings(MEDIA_ROOT=tmp_media):
            # Reject invalid MRP < price cleanly
            bad_mrp = admin_client.post('/api/admin/portal/ecom/products/create/', {
                'title': 'Test Fan',
                'category': self.pcat.id,
                'price': '1500.00',
                'mrp': '1200.00',
                'stock_quantity': '5',
                'sku': 'TEST-FAN-01',
            })
            self.assertEqual(bad_mrp.status_code, 400)
            self.assertIn('MRP', bad_mrp.json()['message'])

            # Reject duplicate SKU cleanly
            dup_sku = admin_client.post('/api/admin/portal/ecom/products/create/', {
                'title': 'Dup Switch',
                'category': self.pcat.id,
                'price': '400.00',
                'stock_quantity': '5',
                'sku': self.product.sku,
            })
            self.assertEqual(dup_sku.status_code, 400)
            self.assertIn('SKU', dup_sku.json()['message'])

            # Create product with main image + gallery images + featured + subcategory
            created = admin_client.post('/api/admin/portal/ecom/products/create/', {
                'title': 'Crompton HighSpeed Fan',
                'category': self.pcat.id,
                'subcategory': sub.id,
                'brand': 'Crompton',
                'price': '2400.00',
                'mrp': '3000.00',
                'stock_quantity': '7',
                'sku': 'CROMP-FAN-01',
                'unit': '1 Unit',
                'status': 'active',
                'is_featured': 'on',
                'main_image': SimpleUploadedFile('main.png', tiny_png, content_type='image/png'),
                'gallery_images': [
                    SimpleUploadedFile('gal1.png', tiny_png, content_type='image/png'),
                    SimpleUploadedFile('gal2.png', tiny_png, content_type='image/png'),
                ],
            })
            self.assertEqual(created.status_code, 200, created.content)

            listing = admin_client.get('/api/admin/portal/ecom/products/', {'status': 'active'})
            self.assertEqual(listing.status_code, 200)
            data = listing.json()['data']
            summary = data['inventory_summary']
            self.assertGreaterEqual(summary['total'], 2)
            self.assertGreaterEqual(summary['low_stock'], 1)

            row = next(x for x in data['products']['items'] if x['sku'] == 'CROMP-FAN-01')
            self.assertEqual(row['subcategory_name'], 'Ceiling Fans')
            self.assertTrue(row['is_featured'])
            self.assertEqual(row['discount_percent'], 20)
            self.assertEqual(len(row['images']), 3)
            self.assertEqual(len(row['gallery_images']), 2)
            self.assertEqual(admin_client.get(row['image']).status_code, 200)

            # Remove one gallery image & update status to draft
            gal_remove_id = row['gallery_images'][0]['id']
            edited = admin_client.post(f"/api/admin/portal/ecom/products/{row['id']}/edit/", {
                'title': 'Crompton HighSpeed Fan',
                'category': self.pcat.id,
                'subcategory': sub.id,
                'brand': 'Crompton',
                'price': '2400.00',
                'mrp': '3000.00',
                'stock_quantity': '7',
                'sku': 'CROMP-FAN-01',
                'status': 'draft',
                'remove_gallery_ids': [str(gal_remove_id)],
            })
            self.assertEqual(edited.status_code, 200)

            drafts = admin_client.get('/api/admin/portal/ecom/products/', {'status': 'draft'})
            self.assertEqual(drafts.status_code, 200)
            edited_row = next(x for x in drafts.json()['data']['products']['items'] if x['id'] == row['id'])
            self.assertEqual(edited_row['status'], 'draft')
            self.assertEqual(len(edited_row['gallery_images']), 1)

            # Inline stock adjustment
            stk = admin_client.post(f"/api/admin/portal/ecom/products/{row['id']}/stock/", {'stock_quantity': '22'})
            self.assertEqual(stk.status_code, 200)

            # Service bookings portal serialization and provider assignment/reassignment
            cust = User.objects.create_user(
                username='bk_cust_test',
                email='bkcust@test.local',
                password='Password123!',
                role='CUSTOMER',
                first_name='Asha',
            )
            booking = ServiceBooking.objects.create(
                customer=cust,
                vendor=self.provider,
                quick_service=self.service_sub,
                package_name='Standard Check',
                total_amount=Decimal('299.00'),
                scheduled_date=date.today() + timedelta(days=1),
                time_slot='09:00 AM - 11:00 AM',
                service_address='12 MG Road',
                customer_notes='Call on arrival',
                status='assigned',
            )
            b_list = admin_client.get('/api/admin/portal/services/bookings/')
            self.assertEqual(b_list.status_code, 200)
            b_row = next(x for x in b_list.json()['data']['bookings']['items'] if x['id'] == booking.id)
            self.assertEqual(b_row['customer_notes'], 'Call on arrival')
            second_prov = User.objects.create_user(
                username='prov2_test',
                email='prov2@test.local',
                password='Password123!',
                role='SERVICE_PROVIDER',
                first_name='Kiran',
            )
            reassign = admin_client.post(
                f'/api/admin/portal/services/bookings/{booking.id}/assign/',
                {'provider_id': str(second_prov.id)},
            )
            self.assertEqual(reassign.status_code, 200)
            booking.refresh_from_db()
            self.assertEqual(booking.vendor_id, second_prov.id)

            booking.status = 'accepted'
            booking.save(update_fields=['status'])
            blocked_reassign = admin_client.post(
                f'/api/admin/portal/services/bookings/{booking.id}/assign/',
                {'provider_id': str(self.provider.id)},
            )
            self.assertEqual(blocked_reassign.status_code, 409)

    def test_admin_customers_payments_and_reports(self):
        admin = User.objects.create_superuser(
            username='superadmin_apr_test',
            email='apr@test.local',
            password='AdminPassword123!',
            role='ADMIN',
        )
        admin_client = Client()
        self.assertEqual(
            admin_client.post('/api/admin/portal/auth/login/', {
                'username': admin.username,
                'password': 'AdminPassword123!',
            }).status_code,
            200,
        )

        # Customer edit + delete safety
        cust_clean = User.objects.create_user(
            username='clean_cust',
            email='clean@test.local',
            password='Password123!',
            role='CUSTOMER',
            first_name='Clean',
        )
        cust_with_order = User.objects.create_user(
            username='order_cust',
            email='ordercust@test.local',
            password='Password123!',
            role='CUSTOMER',
            first_name='HasOrder',
        )
        edit_res = admin_client.post(f'/api/admin/portal/customers/{cust_clean.id}/edit/', {
            'first_name': 'UpdatedClean',
            'last_name': 'User',
            'email': 'clean_updated@test.local',
            'phone': '9876511111',
            'city': 'Ranchi',
            'state': 'Jharkhand',
            'is_active': 'on',
        })
        self.assertEqual(edit_res.status_code, 200)
        cust_clean.refresh_from_db()
        self.assertEqual(cust_clean.first_name, 'UpdatedClean')
        self.assertEqual(cust_clean.user_profile.city, 'Ranchi')

        # Create paid order & booking for cust_with_order
        order = ProductOrder.objects.create(
            order_number='ORD-TEST-901',
            customer=cust_with_order,
            customer_name='HasOrder',
            customer_phone='9876522222',
            delivery_address_text='10 Main Rd',
            delivery_city='Ranchi',
            delivery_state='JH',
            delivery_pincode='834001',
            items_subtotal=Decimal('300.00'),
            total_amount=Decimal('300.00'),
            payment_method='ONLINE',
            payment_status='PAID',
            order_status='DELIVERED',
        )
        from .models import OrderItem
        OrderItem.objects.create(
            order=order,
            product=self.product,
            product_title=self.product.title,
            unit_price=Decimal('300.00'),
            quantity=1,
            total_price=Decimal('300.00'),
        )
        ServiceBooking.objects.create(
            customer=cust_with_order,
            vendor=self.provider,
            quick_service=self.service_sub,
            package_name='Standard Check',
            total_amount=Decimal('299.00'),
            scheduled_date=date.today(),
            time_slot='09:00 AM - 11:00 AM',
            service_address='10 Main Rd',
            payment_method='WALLET',
            payment_status='PAID',
            status='completed',
        )

        # Customer with orders cannot be deleted; clean customer can be deleted
        blocked_del = admin_client.post(f'/api/admin/portal/customers/{cust_with_order.id}/delete/')
        self.assertEqual(blocked_del.status_code, 400)
        ok_del = admin_client.post(f'/api/admin/portal/customers/{cust_clean.id}/delete/')
        self.assertEqual(ok_del.status_code, 200)
        self.assertFalse(User.objects.filter(pk=cust_clean.id).exists())

        # E-Commerce category create works without image
        cat_res = admin_client.post('/api/admin/portal/ecom/categories/create/', {
            'name': 'Cables & Conduits',
            'is_active': 'on',
        })
        self.assertEqual(cat_res.status_code, 200)

        # Unified payments ledger & filters
        pay_res = admin_client.get('/api/admin/portal/payments/')
        self.assertEqual(pay_res.status_code, 200)
        pay_data = pay_res.json()['data']
        self.assertIn('transactions', pay_data)
        self.assertIn('summary', pay_data)
        self.assertEqual(float(pay_data['summary']['total_collected']), 599.0)
        tx_items = pay_data['transactions']['items']
        self.assertEqual({x['source'] for x in tx_items}, {'order', 'booking'})
        wallet_res = admin_client.get('/api/admin/portal/payments/', {'method': 'WALLET'})
        self.assertEqual(wallet_res.status_code, 200)
        self.assertEqual(len(wallet_res.json()['data']['transactions']['items']), 1)

        # Whole-website reports analytics & CSV
        rep_res = admin_client.get('/api/admin/portal/reports/')
        self.assertEqual(rep_res.status_code, 200)
        rep = rep_res.json()['data']
        self.assertEqual(float(rep['grand_total']), 599.0)
        self.assertTrue(len(rep['revenue_series']) >= 1)
        self.assertTrue(len(rep['payment_breakdown']) >= 2)
        self.assertTrue(len(rep['top_products']) >= 1)
        self.assertTrue(len(rep['top_services']) >= 1)
        self.assertTrue(len(rep['top_providers']) >= 1)
        csv_res = admin_client.get('/api/admin/portal/reports/', {'export': 'csv'})
        self.assertEqual(csv_res.status_code, 200)
        self.assertIn('text/csv', csv_res['Content-Type'])

        # Commissions GET/POST & provider earnings breakdown
        comm_get = admin_client.get('/api/admin/portal/commissions/')
        self.assertEqual(comm_get.status_code, 200)
        comm_data = comm_get.json()['data']
        self.assertIsNotNone(comm_data['settings_obj'])
        self.assertIn('summary', comm_data)
        self.assertTrue(len(comm_data['provider_earnings']) >= 1)
        bad_comm = admin_client.post('/api/admin/portal/commissions/', {
            'qs_commission_percent': '120',
        })
        self.assertEqual(bad_comm.status_code, 400)
        ok_comm = admin_client.post('/api/admin/portal/commissions/', {
            'qs_commission_percent': '15.00',
            'qs_flat_fee': '10.00',
            'qs_cgst_percent': '9.00',
            'qs_sgst_percent': '9.00',
            'qs_tax_mode': 'commission_only',
            'platform_commission_percent': '12.00',
            'platform_flat_fee': '5.00',
            'cgst_percent': '9.00',
            'sgst_percent': '9.00',
            'tax_calculation_mode': 'commission_only',
        })
        self.assertEqual(ok_comm.status_code, 200)
        comm_after = admin_client.get('/api/admin/portal/commissions/').json()['data']
        self.assertEqual(float(comm_after['settings_obj']['qs_commission_percent']), 15.0)
        self.assertEqual(float(comm_after['settings_obj']['qs_flat_fee']), 10.0)

    def test_app_api_configuration_coupons_tracking_and_cors(self):
        # 1. CORS preflight and headers on /api/customer/* (and NOT on /api/admin/portal/*)
        preflight = self.client.options('/api/customer/profile')
        self.assertEqual(preflight.status_code, 200)
        self.assertEqual(preflight['Access-Control-Allow-Origin'], '*')
        self.assertIn('Authorization', preflight['Access-Control-Allow-Headers'])

        admin_preflight = self.client.get('/api/admin/portal/auth/session/')
        self.assertFalse(admin_preflight.has_header('Access-Control-Allow-Origin'))

        # 2. Non-trailing-slash POST auth + unified /api/customer/ namespace
        otp_res = self.client.post('/api/customer/auth/send-otp', {'mobile': '9876500777'})
        self.assertEqual(otp_res.status_code, 200)
        otp = otp_res.json()['otp']
        ver_res = self.client.post('/api/customer/auth/verify-otp', {'mobile': '9876500777', 'otp': otp, 'name': 'Neha Verma'})
        self.assertEqual(ver_res.status_code, 200)
        self.assertEqual(ver_res['Access-Control-Allow-Origin'], '*')
        headers = {'HTTP_AUTHORIZATION': f"Bearer {ver_res.json()['token']}"}

        chk = self.client.post('/api/customer/auth/check-phone', {'mobile': '9876500777', 'role': 'CUSTOMER'})
        self.assertEqual(chk.status_code, 200)
        self.assertTrue(chk.json()['is_registered'])

        # 3. Unified /api/customer/addresses + dashboard + ecommerce aliases without trailing slash
        addr_res = self.client.post(
            '/api/customer/addresses',
            {'title': 'Home', 'address_line_1': '22 Station Rd', 'city': 'Ranchi', 'state': 'Jharkhand', 'pincode': '834001'},
            **headers,
        )
        self.assertEqual(addr_res.status_code, 201)
        addr_id = addr_res.json()['address_id']

        dash = self.client.get('/api/customer/dashboard', **headers)
        self.assertEqual(dash.status_code, 200)

        self.assertEqual(self.client.get('/api/customer/ecommerce/categories', **headers).status_code, 200)
        self.assertEqual(
            self.client.post('/api/customer/ecommerce/cart/add', {'product_id': self.product.id, 'quantity': 1}, **headers).status_code,
            200,
        )

        # 4. Zero-total WALLET checkout via 100% coupon
        free_coupon = Coupon.objects.create(
            code='FREEALL',
            description='100% off up to 1000',
            discount_type='percentage',
            discount_value=Decimal('100.00'),
            min_order_amount=Decimal('0.00'),
            max_discount_amount=Decimal('1000.00'),
        )
        # Subtotal 300 -> 100% discount = 300; delivery_fee 40 still applies (< 499). Make cart qty 2 (600 >= 499, free delivery)
        self.client.post('/api/customer/ecommerce/cart/update', {'product_id': self.product.id, 'quantity': 2}, **headers)
        zero_chk = self.client.post(
            '/api/customer/ecommerce/checkout',
            {'address_id': addr_id, 'payment_method': 'WALLET', 'coupon_code': free_coupon.code},
            **headers,
        )
        self.assertEqual(zero_chk.status_code, 201)
        self.assertEqual(zero_chk.json()['total_amount'], 0.0)
        self.assertEqual(zero_chk.json()['payment_status'], 'PAID')

        # 5. Service booking with coupon_code + dedicated booking /track/ endpoint
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        self.client.post('/api/customer/wallet/add-money', {'amount': '600.00'}, **headers)
        bk_res = self.client.post(
            '/api/customer/services/book-with-slot',
            {
                'service_id': self.service_sub.id,
                'booking_date': tomorrow,
                'time_slot_id': self.slot.id,
                'address_id': addr_id,
                'package_name': 'Full Board Replace',
                'coupon_code': 'SAVE50',
                'payment_method': 'WALLET',
            },
            **headers,
        )
        self.assertEqual(bk_res.status_code, 201)
        bk_data = bk_res.json()
        self.assertEqual(bk_data['subtotal'], 599.0)
        self.assertEqual(bk_data['coupon_code'], 'SAVE50')
        self.assertEqual(bk_data['discount_amount'], 50.0)
        self.assertEqual(bk_data['total_amount'], 549.0)
        self.assertEqual(bk_data['payment_status'], 'PAID')

        bid = bk_data['booking_id']
        trk1 = self.client.get(f'/api/services/my-bookings/{bid}/track/', **headers)
        trk2 = self.client.get(f'/api/customer/services/bookings/{bid}/track', **headers)
        self.assertEqual(trk1.status_code, 200)
        self.assertEqual(trk2.status_code, 200)
        self.assertEqual(trk1.json()['tracking']['booking_id'], bid)
        self.assertEqual(len(trk1.json()['tracking']['timeline']), 6)

    def test_admin_portal_support_banners_and_reviews(self):
        from .models import ProductReview, PromotionalBanner, ServiceReview, SupportFeedbackTicket

        admin = User.objects.create_superuser(
            username='portal_superadmin',
            email='portaladmin@test.local',
            password='AdminPassword123!',
            role='ADMIN',
        )
        admin_client = Client()
        self.assertEqual(
            admin_client.post('/api/admin/portal/auth/login/', {
                'username': admin.username,
                'password': 'AdminPassword123!',
            }).status_code,
            200,
        )

        # 1. Support, Feedback & Complaints in React Admin Portal
        cust_id, cust_hdrs = self._auth_customer(mobile='9876500888', name='Kavya Rao')
        t_res = self.client.post(
            '/api/customer/support/tickets',
            {'category': 'app', 'subject': 'Invoice copy', 'message': 'Need GST bill'},
            **cust_hdrs,
        )
        self.assertEqual(t_res.status_code, 201)
        t_num = t_res.json()['ticket']['ticket_number']

        sup_list = admin_client.get('/api/admin/portal/support/tickets/')
        self.assertEqual(sup_list.status_code, 200)
        self.assertEqual(sup_list.json()['data']['summary']['all'], 1)

        sup_det = admin_client.get(f'/api/admin/portal/support/tickets/{t_num}/')
        self.assertEqual(sup_det.status_code, 200)
        self.assertEqual(sup_det.json()['data']['ticket']['ticket_number'], t_num)

        sup_resp = admin_client.post(
            f'/api/admin/portal/support/tickets/{t_num}/respond/',
            {'status': 'resolved', 'admin_response': 'Invoice sent to your email.'},
        )
        self.assertEqual(sup_resp.status_code, 200)
        self.assertEqual(sup_resp.json()['data']['ticket']['status'], 'resolved')
        self.assertTrue(
            CustomerNotification.objects.filter(user_id=cust_id, reference_id=t_num, notification_type='support').exists()
        )

        # 2. Promotional Banners CRUD & visibility in Customer /offers
        ban_create = admin_client.post('/api/admin/portal/ecom/banners/create/', {
            'title': 'Monsoon Offer',
            'subtitle': 'Flat ₹50 off',
            'badge_text': 'HOT',
            'banner_type': 'ecommerce',
            'target_type': 'coupon',
            'coupon_id': str(self.coupon.id),
            'order': '1',
            'is_active': 'on',
        })
        self.assertEqual(ban_create.status_code, 200)
        banner_id = ban_create.json()['data']['banner']['id']

        offers_on = self.client.get('/api/customer/offers').json()
        self.assertTrue(any(b['title'] == 'Monsoon Offer' for b in offers_on['banners']))

        self.assertEqual(admin_client.post(f'/api/admin/portal/ecom/banners/{banner_id}/toggle/').status_code, 200)
        offers_off = self.client.get('/api/customer/offers').json()
        self.assertFalse(any(b['title'] == 'Monsoon Offer' for b in offers_off['banners']))

        self.assertEqual(
            admin_client.post(f'/api/admin/portal/ecom/banners/{banner_id}/edit/', {
                'title': 'Monsoon Mega Offer',
                'banner_type': 'general',
                'target_type': 'none',
                'order': '2',
                'is_active': 'on',
            }).status_code,
            200,
        )
        self.assertEqual(PromotionalBanner.objects.get(pk=banner_id).title, 'Monsoon Mega Offer')
        self.assertEqual(admin_client.post(f'/api/admin/portal/ecom/banners/{banner_id}/delete/').status_code, 200)
        self.assertFalse(PromotionalBanner.objects.filter(pk=banner_id).exists())

        # 3. Reviews listing & moderation (Product + Service)
        cust_obj = User.objects.get(pk=cust_id)
        pr = ProductReview.objects.create(product=self.product, customer=cust_obj, rating=4, review_text='Good switch')
        self.product.rating = Decimal('4.0')
        self.product.reviews_count = 1
        self.product.save(update_fields=['rating', 'reviews_count'])

        sr = ServiceReview.objects.create(
            quick_service=self.service_sub,
            customer=cust_obj,
            vendor=self.provider,
            rating=5,
            review_title='Great job',
            comment='Clean work',
            status='published',
        )

        rev_list = admin_client.get('/api/admin/portal/reviews/')
        self.assertEqual(rev_list.status_code, 200)
        self.assertEqual(rev_list.json()['data']['summary']['all'], 2)

        # Hide service review -> hidden from customer reviews list
        hide_res = admin_client.post(f'/api/admin/portal/reviews/service/{sr.id}/status/', {'status': 'hidden'})
        self.assertEqual(hide_res.status_code, 200)
        self.assertEqual(self.client.get(f'/api/customer/services/{self.service_sub.id}/reviews').json()['total_reviews'], 0)

        # Delete product review -> product rating & count recomputed to 0
        del_pr = admin_client.post(f'/api/admin/portal/reviews/product/{pr.id}/delete/')
        self.assertEqual(del_pr.status_code, 200)
        self.product.refresh_from_db()
        self.assertEqual(self.product.reviews_count, 0)
        self.assertEqual(float(self.product.rating), 0.0)

    def test_10km_service_radius_end_to_end(self):
        # Ranchi center ~ (23.3697, 85.3346); ~3km away (23.3900, 85.3400); ~120km away Jamshedpur (22.8046, 86.2029)
        prov_hdrs = {'HTTP_AUTHORIZATION': f"Bearer {self._token_for(self.provider)}"}

        # 1. Invalid single coordinate rejected on provider profile
        bad_prof = self.client.post('/api/provider/profile/', {'latitude': '23.3697'}, **prov_hdrs)
        self.assertEqual(bad_prof.status_code, 400)

        # 2. Provider saves latitude/longitude via /api/provider/profile/
        ok_prof = self.client.post(
            '/api/provider/profile/',
            {'latitude': '23.369700', 'longitude': '85.334600'},
            **prov_hdrs,
        )
        self.assertEqual(ok_prof.status_code, 200)
        self.assertAlmostEqual(ok_prof.json()['latitude'], 23.3697, places=4)
        self.assertEqual(ok_prof.json()['service_radius_km'], 10.0)

        # 3. Vendor creates a service without explicit coords -> inherits VendorProfile coords
        srv_create = self.client.post(
            '/api/vendor/services/',
            {
                'title': 'Earthing Check',
                'category_id': self.scat.id,
                'base_price': '399',
            },
            **prov_hdrs,
        )
        self.assertEqual(srv_create.status_code, 201)
        srv_id = srv_create.json()['service']['id']
        self.assertAlmostEqual(srv_create.json()['service']['latitude'], 23.3697, places=4)

        # 4. Customer nearby (<=10km) sees service in /api/customer/services and /api/customer/services/catalog
        near_list = self.client.get(f'/api/customer/services?lat=23.3900&lng=85.3400')
        self.assertEqual(near_list.status_code, 200)
        self.assertTrue(any(s['id'] == srv_id for s in near_list.json()['services']))

        near_cat = self.client.get('/api/customer/services/catalog?lat=23.3900&lng=85.3400')
        self.assertEqual(near_cat.status_code, 200)
        self.assertTrue(any(s['id'] == srv_id for s in near_cat.json()['catalog'][0]['services']))

        # Customer far (>10km) does NOT see service
        far_list = self.client.get('/api/customer/services?lat=22.8046&lng=86.2029')
        self.assertEqual(far_list.status_code, 200)
        self.assertFalse(any(s['id'] == srv_id for s in far_list.json()['services']))

        far_cat = self.client.get('/api/customer/services/catalog?lat=22.8046&lng=86.2029')
        self.assertEqual(far_cat.status_code, 200)
        self.assertFalse(any(s['id'] == srv_id for s in far_cat.json()['catalog'][0]['services']))

        # 5. Customer booking enforcement (>10km rejected, <=10km allowed)
        _, cust_hdrs = self._auth_customer(mobile='9876501122', name='Geo Customer')
        far_addr = self.client.post(
            '/api/customer/addresses',
            {
                'title': 'Far Site',
                'address_line_1': 'Bistupur',
                'city': 'Jamshedpur',
                'state': 'Jharkhand',
                'pincode': '831001',
                'latitude': '22.804600',
                'longitude': '86.202900',
            },
            **cust_hdrs,
        ).json()['address_id']
        near_addr = self.client.post(
            '/api/customer/addresses',
            {
                'title': 'Near Home',
                'address_line_1': 'Kanke Rd',
                'city': 'Ranchi',
                'state': 'Jharkhand',
                'pincode': '834008',
                'latitude': '23.390000',
                'longitude': '85.340000',
            },
            **cust_hdrs,
        ).json()['address_id']

        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        far_bk = self.client.post(
            '/api/customer/services/book-with-slot',
            {
                'service_id': srv_id,
                'booking_date': tomorrow,
                'time_slot_id': self.slot.id,
                'address_id': far_addr,
                'payment_method': 'COD',
            },
            **cust_hdrs,
        )
        self.assertEqual(far_bk.status_code, 400)
        self.assertIn('10 km', far_bk.json()['message'])

        near_bk = self.client.post(
            '/api/customer/services/book-with-slot',
            {
                'service_id': srv_id,
                'booking_date': tomorrow,
                'time_slot_id': self.slot.id,
                'address_id': near_addr,
                'payment_method': 'COD',
            },
            **cust_hdrs,
        )
        self.assertEqual(near_bk.status_code, 201)
        bid = near_bk.json()['booking_id']

        # 6. Admin assignment rejects provider > 10km away and allows nearby provider
        far_prov = User.objects.create_user(
            username='far_prov_test',
            email='farprov@test.local',
            password='Password123!',
            role='SERVICE_PROVIDER',
            first_name='FarTech',
        )
        VendorProfile.objects.create(
            user=far_prov,
            mobile='9876549999',
            location='Jamshedpur',
            latitude=Decimal('22.804600'),
            longitude=Decimal('86.202900'),
        )
        admin_hdrs = {'HTTP_AUTHORIZATION': f"Bearer {self._token_for(self.admin)}"}
        bad_assign = self.client.post(
            f'/api/admin/service-bookings/{bid}/assign-provider/',
            {'provider_id': far_prov.id},
            **admin_hdrs,
        )
        self.assertEqual(bad_assign.status_code, 400)

        ok_assign = self.client.post(
            f'/api/admin/service-bookings/{bid}/assign-provider/',
            {'provider_id': self.provider.id},
            **admin_hdrs,
        )
        self.assertEqual(ok_assign.status_code, 200)

    def _token_for(self, user):
        from .Api_views import _get_or_create_auth_token
        return _get_or_create_auth_token(user)
