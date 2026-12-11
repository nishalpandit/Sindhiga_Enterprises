"""Lightweight middleware for mobile/web app API and hosted React admin CORS configuration."""

from urllib.parse import urlparse
from django.conf import settings
from django.http import HttpResponse
from django.utils.cache import patch_vary_headers


class AppApiCorsMiddleware:
    """Add CORS headers and preflight support for /api/ endpoints.

    - Token-authenticated app APIs (/api/... excluding /api/admin/portal/) allow wildcard CORS.
    - Cookie/CSRF-authenticated React admin portal (/api/admin/portal/ and /media/) allow
      credentialed CORS only for origins explicitly listed in settings.CSRF_TRUSTED_ORIGINS.
    """

    ALLOW_METHODS = 'GET, POST, PUT, PATCH, DELETE, OPTIONS'
    ALLOW_HEADERS = 'Authorization, Content-Type, Accept, Origin, X-Requested-With'
    PORTAL_ALLOW_HEADERS = 'Authorization, Content-Type, Accept, Origin, X-Requested-With, X-CSRFToken'

    def __init__(self, get_response):
        self.get_response = get_response

    def _trusted_portal_origin(self, request):
        origin = (request.META.get('HTTP_ORIGIN') or '').rstrip('/')
        if not origin:
            return None
        trusted = {o.rstrip('/') for o in getattr(settings, 'CSRF_TRUSTED_ORIGINS', [])}
        return origin if origin in trusted else None

    def _is_cross_origin_portal_request(self, request, origin):
        if not origin:
            return False
        parsed = urlparse(origin)
        req_scheme = 'https' if request.is_secure() else request.scheme
        req_host = request.get_host()
        return parsed.scheme != req_scheme or parsed.netloc != req_host

    def __call__(self, request):
        is_portal_api = request.path.startswith('/api/admin/portal/')
        is_portal_media = request.path.startswith('/media/')
        is_app_api = request.path.startswith('/api/') and not is_portal_api
        portal_origin = self._trusted_portal_origin(request) if (is_portal_api or is_portal_media) else None

        if (is_app_api or is_portal_api) and request.method == 'OPTIONS':
            if is_app_api:
                response = HttpResponse(status=200)
                self._apply_cors_headers(response)
                return response
            if portal_origin:
                response = HttpResponse(status=200)
                self._apply_portal_cors_headers(response, portal_origin)
                return response

        response = self.get_response(request)
        if is_app_api:
            self._apply_cors_headers(response)
        elif portal_origin:
            self._apply_portal_cors_headers(response, portal_origin)
            if (request.is_secure() or urlparse(portal_origin).scheme == 'https') and self._is_cross_origin_portal_request(request, portal_origin):
                for cookie_name in ('sessionid', 'csrftoken'):
                    if cookie_name in response.cookies:
                        response.cookies[cookie_name]['samesite'] = 'None'
                        response.cookies[cookie_name]['secure'] = True
        return response

    def _apply_cors_headers(self, response):
        response['Access-Control-Allow-Origin'] = '*'
        response['Access-Control-Allow-Methods'] = self.ALLOW_METHODS
        response['Access-Control-Allow-Headers'] = self.ALLOW_HEADERS
        response['Access-Control-Max-Age'] = '86400'

    def _apply_portal_cors_headers(self, response, origin):
        response['Access-Control-Allow-Origin'] = origin
        response['Access-Control-Allow-Credentials'] = 'true'
        response['Access-Control-Allow-Methods'] = self.ALLOW_METHODS
        response['Access-Control-Allow-Headers'] = self.PORTAL_ALLOW_HEADERS
        response['Access-Control-Max-Age'] = '86400'
        patch_vary_headers(response, ('Origin',))
