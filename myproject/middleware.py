"""Lightweight middleware for mobile/web app API configuration."""

from django.http import HttpResponse


class AppApiCorsMiddleware:
    """Add CORS headers and preflight support for token-authenticated /api/ endpoints.

    Excludes /api/admin/portal/ so the session-authenticated React super-admin portal
    remains strictly same-origin.
    """

    ALLOW_METHODS = 'GET, POST, PUT, PATCH, DELETE, OPTIONS'
    ALLOW_HEADERS = 'Authorization, Content-Type, Accept, Origin, X-Requested-With'

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        is_app_api = request.path.startswith('/api/') and not request.path.startswith('/api/admin/portal/')
        if is_app_api and request.method == 'OPTIONS':
            response = HttpResponse(status=200)
            self._apply_cors_headers(response)
            return response

        response = self.get_response(request)
        if is_app_api:
            self._apply_cors_headers(response)
        return response

    def _apply_cors_headers(self, response):
        response['Access-Control-Allow-Origin'] = '*'
        response['Access-Control-Allow-Methods'] = self.ALLOW_METHODS
        response['Access-Control-Allow-Headers'] = self.ALLOW_HEADERS
        response['Access-Control-Max-Age'] = '86400'
