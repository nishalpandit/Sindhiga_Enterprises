"""Shared live map-tracking helpers and Channels broadcast utilities for ServiceBookings."""

from decimal import Decimal
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.utils import timezone

from .customer_services import (
    parse_geo_pair,
    resolve_booking_customer_coords,
    resolve_provider_coords,
)


def _to_dec6(val):
    return Decimal(f"{float(val):.6f}")


def tracking_group_name(booking_id):
    return f"booking_track_{booking_id}"


def build_booking_map_tracking(booking, request=None):
    """Build structured map-tracking payload for both Customer and Service Provider apps.

    Map tracking auto-triggers whenever booking.status == 'heading' ('On The Way').
    """
    is_heading = booking.status == 'heading'

    cust_lat = float(booking.customer_latitude) if booking.customer_latitude is not None else None
    cust_lng = float(booking.customer_longitude) if booking.customer_longitude is not None else None
    if cust_lat is None or cust_lng is None:
        cust_lat, cust_lng = resolve_booking_customer_coords(booking)

    prov_lat = float(booking.provider_live_latitude) if booking.provider_live_latitude is not None else None
    prov_lng = float(booking.provider_live_longitude) if booking.provider_live_longitude is not None else None
    if (prov_lat is None or prov_lng is None) and is_heading and booking.vendor_id:
        prov_lat, prov_lng = resolve_provider_coords(booking.vendor, allow_text_fallback=True)

    dist_km = None
    eta_minutes = None
    if cust_lat is not None and cust_lng is not None and prov_lat is not None and prov_lng is not None:
        from .views import haversine_distance_km
        raw_dist = haversine_distance_km(prov_lat, prov_lng, cust_lat, cust_lng)
        if raw_dist is not None:
            dist_km = round(float(raw_dist), 1)
            eta_minutes = max(1, int(round((float(raw_dist) / 25.0) * 60)))

    directions_url = None
    if cust_lat is not None and cust_lng is not None:
        if prov_lat is not None and prov_lng is not None:
            directions_url = (
                f"https://www.google.com/maps/dir/?api=1"
                f"&origin={prov_lat},{prov_lng}&destination={cust_lat},{cust_lng}&travelmode=driving"
            )
        else:
            directions_url = f"https://www.google.com/maps/search/?api=1&query={cust_lat},{cust_lng}"

    ws_path = f"/ws/booking-tracking/{booking.id}/"
    if request is not None:
        scheme = 'wss' if request.is_secure() else 'ws'
        ws_url = f"{scheme}://{request.get_host()}{ws_path}"
    else:
        ws_url = ws_path

    return {
        'auto_triggered': is_heading,
        'tracking_active': is_heading,
        'trigger_status': booking.status,
        'step': 'On The Way' if is_heading else booking.get_status_display(),
        'websocket_path': ws_path,
        'websocket_url': ws_url,
        'poll_interval_seconds': 5,
        'tracking_started_at': booking.tracking_started_at.isoformat() if booking.tracking_started_at else None,
        'provider_location': {
            'latitude': round(prov_lat, 6) if prov_lat is not None else None,
            'longitude': round(prov_lng, 6) if prov_lng is not None else None,
            'heading': booking.provider_heading_deg,
            'updated_at': booking.location_updated_at.isoformat() if booking.location_updated_at else None,
        },
        'customer_location': {
            'latitude': round(cust_lat, 6) if cust_lat is not None else None,
            'longitude': round(cust_lng, 6) if cust_lng is not None else None,
            'address': booking.service_address or '',
        },
        'distance_remaining_km': dist_km,
        'eta_minutes': eta_minutes,
        'directions_url': directions_url,
    }


def broadcast_booking_tracking(booking):
    """Push live tracking update to connected WebSocket clients if channel layer is configured."""
    channel_layer = get_channel_layer()
    if not channel_layer:
        return
    payload = build_booking_map_tracking(booking)
    try:
        async_to_sync(channel_layer.group_send)(
            tracking_group_name(booking.id),
            {
                'type': 'tracking_update',
                'booking_id': booking.id,
                'booking_number': booking.booking_number,
                'status': booking.status,
                'map_tracking': payload,
            },
        )
    except Exception:
        # Fallback cleanly if channel layer is unreachable; REST polling still receives DB state.
        pass


def _parse_heading(raw_val):
    if raw_val is None or str(raw_val).strip() == '':
        return None
    try:
        return round(float(raw_val) % 360.0, 1)
    except (ValueError, TypeError):
        return None


def apply_booking_status_tracking(booking, new_status, data=None):
    """Apply status change and start/stop map tracking automatically."""
    data = data or {}
    now = timezone.now()
    update_fields = ['status']
    booking.status = new_status

    if new_status == 'heading':
        if not booking.tracking_started_at:
            booking.tracking_started_at = now
            update_fields.append('tracking_started_at')

        if booking.customer_latitude is None or booking.customer_longitude is None:
            c_lat, c_lng = resolve_booking_customer_coords(booking)
            if c_lat is not None and c_lng is not None:
                booking.customer_latitude = _to_dec6(c_lat)
                booking.customer_longitude = _to_dec6(c_lng)
                update_fields.extend(['customer_latitude', 'customer_longitude'])

        raw_lat = data.get('latitude') if 'latitude' in data else data.get('lat')
        raw_lng = data.get('longitude') if 'longitude' in data else data.get('lng')
        p_lat, p_lng, geo_err = parse_geo_pair(raw_lat, raw_lng)
        if geo_err:
            return geo_err
        if (p_lat is None or p_lng is None) and booking.vendor_id:
            p_lat, p_lng = resolve_provider_coords(booking.vendor, allow_text_fallback=True)
        if p_lat is not None and p_lng is not None:
            booking.provider_live_latitude = _to_dec6(p_lat)
            booking.provider_live_longitude = _to_dec6(p_lng)
            booking.location_updated_at = now
            update_fields.extend(['provider_live_latitude', 'provider_live_longitude', 'location_updated_at'])

        hdg = _parse_heading(data.get('heading'))
        if hdg is not None:
            booking.provider_heading_deg = hdg
            update_fields.append('provider_heading_deg')

    booking.save(update_fields=list(dict.fromkeys(update_fields)))
    broadcast_booking_tracking(booking)
    return None


def update_booking_live_location(booking, lat_val, lng_val, heading_val=None):
    """Persist provider's live GPS ping while booking is 'heading' and broadcast it."""
    if booking.status != 'heading':
        return None, "Live location tracking is only active while booking status is 'heading' (On The Way)."

    p_lat, p_lng, geo_err = parse_geo_pair(lat_val, lng_val)
    if geo_err:
        return None, geo_err
    if p_lat is None or p_lng is None:
        return None, 'Both latitude and longitude are required.'

    now = timezone.now()
    update_fields = ['provider_live_latitude', 'provider_live_longitude', 'location_updated_at']
    booking.provider_live_latitude = _to_dec6(p_lat)
    booking.provider_live_longitude = _to_dec6(p_lng)
    booking.location_updated_at = now

    if booking.customer_latitude is None or booking.customer_longitude is None:
        c_lat, c_lng = resolve_booking_customer_coords(booking)
        if c_lat is not None and c_lng is not None:
            booking.customer_latitude = _to_dec6(c_lat)
            booking.customer_longitude = _to_dec6(c_lng)
            update_fields.extend(['customer_latitude', 'customer_longitude'])

    hdg = _parse_heading(heading_val)
    if hdg is not None:
        booking.provider_heading_deg = hdg
        update_fields.append('provider_heading_deg')

    booking.save(update_fields=update_fields)
    broadcast_booking_tracking(booking)
    return build_booking_map_tracking(booking), None
