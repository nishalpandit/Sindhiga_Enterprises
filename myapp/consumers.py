import json
from channels.generic.websocket import AsyncWebsocketConsumer
from asgiref.sync import sync_to_async
from django.contrib.auth import get_user_model
from .models import Message

User = get_user_model()

class ChatConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.user = self.scope['user']
        if not self.user.is_authenticated:
            await self.close()
            return
            
        # URL route: ws/chat/<vendor_id>/
        # 'vendor_id' here acts as the other user's ID
        self.other_user_id = self.scope['url_route']['kwargs']['vendor_id']
        
        try:
            self.other_user_id = int(self.other_user_id)
        except ValueError:
            await self.close()
            return
            
        # Ensure a consistent room name regardless of who initiates
        user_ids = sorted([self.user.id, self.other_user_id])
        self.room_group_name = f'chat_{user_ids[0]}_{user_ids[1]}'
        
        # Join room group
        await self.channel_layer.group_add(
            self.room_group_name,
            self.channel_name
        )
        
        await self.accept()

    async def disconnect(self, close_code):
        # Leave room group
        if hasattr(self, 'room_group_name'):
            await self.channel_layer.group_discard(
                self.room_group_name,
                self.channel_name
            )

    # Receive message from WebSocket
    async def receive(self, text_data):
        text_data_json = json.loads(text_data)
        message_content = text_data_json.get('message', '')
        
        if not message_content:
            return
            
        # Save message to database
        saved_message = await self.save_message(self.user.id, self.other_user_id, message_content)
        
        # Send message to room group
        await self.channel_layer.group_send(
            self.room_group_name,
            {
                'type': 'chat_message',
                'id': saved_message.id if saved_message else 0,
                'message': saved_message.content if saved_message else message_content,
                'sender_id': self.user.id,
                'sender_name': self.user.get_full_name() or self.user.username,
                'time': saved_message.created_at.strftime("%I:%M %p").lstrip('0') if saved_message else ''
            }
        )

    # Receive message from room group
    async def chat_message(self, event):
        # Send message to WebSocket
        await self.send(text_data=json.dumps({
            'id': event.get('id', 0),
            'message': event['message'],
            'sender_id': event['sender_id'],
            'sender_name': event.get('sender_name', ''),
            'time': event.get('time', '')
        }))
        
    @sync_to_async
    def save_message(self, sender_id, receiver_id, content):
        try:
            sender = User.objects.get(id=sender_id)
            receiver = User.objects.get(id=receiver_id)
            return Message.objects.create(
                sender=sender,
                receiver=receiver,
                content=content
            )
        except User.DoesNotExist:
            return None


class BookingTrackingConsumer(AsyncWebsocketConsumer):
    """Real-time map tracking WebSocket room for Customer and Service Provider per booking."""

    async def connect(self):
        self.booking_id = self.scope['url_route']['kwargs']['booking_id']
        try:
            self.booking_id = int(self.booking_id)
        except (ValueError, TypeError):
            await self.close(code=4400)
            return

        user = await self._resolve_ws_user()
        if not user or not user.is_active:
            await self.close(code=4401)
            return
        self.user = user

        access = await self._authorize_booking_access(self.booking_id, self.user)
        if not access:
            await self.close(code=4403)
            return

        self.is_provider_actor = access['is_provider_actor']
        self.room_group_name = f"booking_track_{self.booking_id}"
        await self.channel_layer.group_add(self.room_group_name, self.channel_name)
        await self.accept()

        snapshot = await self._current_snapshot(self.booking_id)
        if snapshot:
            await self.send(text_data=json.dumps({
                'type': 'tracking_snapshot',
                **snapshot,
            }))

    async def disconnect(self, close_code):
        if hasattr(self, 'room_group_name'):
            await self.channel_layer.group_discard(self.room_group_name, self.channel_name)

    async def receive(self, text_data=None, bytes_data=None):
        if not text_data:
            return
        try:
            payload = json.loads(text_data)
        except (ValueError, TypeError):
            await self.send(text_data=json.dumps({'type': 'tracking_error', 'message': 'Invalid JSON payload.'}))
            return

        msg_type = str(payload.get('type') or 'location_update').strip().lower()
        if msg_type != 'location_update':
            return

        if not self.is_provider_actor:
            await self.send(text_data=json.dumps({
                'type': 'tracking_error',
                'message': 'Only the assigned service provider can publish live location updates.',
            }))
            return

        raw_lat = payload.get('latitude') if 'latitude' in payload else payload.get('lat')
        raw_lng = payload.get('longitude') if 'longitude' in payload else payload.get('lng')
        _, err_msg = await self._push_location(self.booking_id, raw_lat, raw_lng, payload.get('heading'))
        if err_msg:
            await self.send(text_data=json.dumps({'type': 'tracking_error', 'message': err_msg}))

    async def tracking_update(self, event):
        await self.send(text_data=json.dumps({
            'type': 'tracking_update',
            'booking_id': event.get('booking_id'),
            'booking_number': event.get('booking_number'),
            'status': event.get('status'),
            'map_tracking': event.get('map_tracking'),
        }))

    @sync_to_async
    def _resolve_ws_user(self):
        from urllib.parse import parse_qs
        from .models import AuthToken

        scope_user = self.scope.get('user')
        if scope_user and getattr(scope_user, 'is_authenticated', False):
            return scope_user

        token_key = ''
        query_str = (self.scope.get('query_string') or b'').decode('utf-8', errors='ignore')
        if query_str:
            qs = parse_qs(query_str)
            token_key = (qs.get('token') or [''])[0].strip()

        if not token_key:
            for hdr_name, hdr_val in self.scope.get('headers') or []:
                if hdr_name.lower() == b'authorization':
                    auth_txt = hdr_val.decode('utf-8', errors='ignore').strip()
                    if auth_txt.lower().startswith('bearer '):
                        token_key = auth_txt.split(' ', 1)[1].strip()
                    break

        if not token_key:
            return None
        auth_obj = AuthToken.objects.select_related('user').filter(key=token_key).first()
        return auth_obj.user if auth_obj and auth_obj.user.is_active else None

    @sync_to_async
    def _authorize_booking_access(self, booking_id, user):
        from .models import ServiceBooking

        booking = ServiceBooking.objects.filter(pk=booking_id).only('id', 'customer_id', 'vendor_id').first()
        if not booking:
            return None
        is_customer = booking.customer_id == user.id
        is_provider = booking.vendor_id == user.id
        if not (is_customer or is_provider or user.is_superuser):
            return None
        return {'is_provider_actor': bool(is_provider or user.is_superuser)}

    @sync_to_async
    def _current_snapshot(self, booking_id):
        from .models import ServiceBooking
        from .live_tracking import build_booking_map_tracking

        booking = ServiceBooking.objects.select_related('customer', 'vendor', 'vendor__vendor_profile').filter(pk=booking_id).first()
        if not booking:
            return None
        return {
            'booking_id': booking.id,
            'booking_number': booking.booking_number,
            'status': booking.status,
            'map_tracking': build_booking_map_tracking(booking),
        }

    @sync_to_async
    def _push_location(self, booking_id, raw_lat, raw_lng, heading):
        from .models import ServiceBooking
        from .live_tracking import update_booking_live_location

        booking = ServiceBooking.objects.select_related('customer', 'vendor', 'vendor__vendor_profile').filter(pk=booking_id).first()
        if not booking:
            return None, 'Booking not found.'
        return update_booking_live_location(booking, raw_lat, raw_lng, heading)
