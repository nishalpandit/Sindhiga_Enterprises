"""Development media guard for documented provider/rider identity uploads.

Public catalogue assets continue to use the existing media URL. Private files
require an active superuser or their recorded owner. Production web servers
must not serve these private prefixes directly.
"""
from pathlib import PurePosixPath
from django.conf import settings
from django.db.models import Q
from django.http import Http404
from django.views.decorators.http import require_safe
from django.views.static import serve
from .models import AuthToken, VendorKYC, SellerProfile, DeliveryPartnerProfile, SupportFeedbackTicket, SupportTicketMessage


def media_user(request):
    user = request.user
    if user.is_authenticated and user.is_active:
        return user
    # Existing mobile header authentication, without accepting URL tokens.
    header = request.headers.get('Authorization', '').strip().split()
    key = header[0] if len(header) == 1 else header[1] if len(header) == 2 and header[0].lower() in ('bearer', 'token') else None
    if key:
        token = AuthToken.objects.select_related('user').filter(key=key, user__is_active=True).first()
        if token:
            return token.user
    return None


@require_safe
def protected_media(request, path, document_root=None):
    document_root = document_root or settings.MEDIA_ROOT
    # Match normalized URL segments before handing off to Django's safe_join.
    if '\\' in path or '..' in path.split('/'):
        raise Http404
    path = str(PurePosixPath(path))
    if path.startswith('/'):
        raise Http404
    kyc = path.startswith('kyc/')
    delivery = path.startswith(('delivery/licenses/', 'delivery/ids/'))
    support = path.startswith('support/attachments/')
    if kyc or delivery or support:
        user = media_user(request)
        if not user:
            raise Http404
        if not user.is_superuser:
            if kyc:
                own = VendorKYC.objects.filter(vendor=user).filter(Q(id_document_front=path) | Q(id_document_back=path) | Q(business_license=path) | Q(gst_certificate=path)).exists() or SellerProfile.objects.filter(user=user).filter(Q(kyc_document_front=path) | Q(kyc_document_back=path) | Q(business_license=path) | Q(gst_certificate=path)).exists()
            elif delivery:
                own = DeliveryPartnerProfile.objects.filter(user=user).filter(Q(driving_license_doc=path) | Q(id_proof_doc=path)).exists()
            else:
                own = SupportFeedbackTicket.objects.filter(customer=user, attachment=path).exists() or SupportTicketMessage.objects.filter(ticket__customer=user, attachment=path).exists()
            if not own:
                raise Http404
        response = serve(request, path, document_root=document_root)
        response['Cache-Control'] = 'private, no-store'
        response['X-Content-Type-Options'] = 'nosniff'
        # Do not render potentially executable user uploads in the app origin.
        response['Content-Disposition'] = 'attachment'
        return response
    return serve(request, path, document_root=document_root)
