from django.urls import re_path

from . import consumers

websocket_urlpatterns = [
    re_path(r'ws/chat/(?P<vendor_id>\w+)/?$', consumers.ChatConsumer.as_asgi()),
    re_path(r'ws/booking-tracking/(?P<booking_id>\d+)/?$', consumers.BookingTrackingConsumer.as_asgi()),
]
