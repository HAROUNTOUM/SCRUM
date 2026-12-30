"""Sign-in, profile and notifications: available to every role."""
from django.conf import settings
from django.http import HttpResponse
from django.shortcuts import get_object_or_404

from accounts.demo import demo_roles, find_demo_user
from core.models import Notification, SiteConfig
from justifications.admin_views import document as web_document

from .. import google, serializers, tokens
from ..http import ApiError, endpoint, json_body, paginate, text


@endpoint("GET", public=True)
def config(request):
    site = SiteConfig.load()
    return {
        "institution": site.institution_name, "academic_year": site.academic_year,
        "google_client_id": settings.GOOGLE_CLIENT_ID or None, "google_domain": settings.GOOGLE_ALLOWED_DOMAIN,
        "demo_roles": demo_roles(),
    }


def _session(user, data: dict, nonce: str | None = None) -> dict:
    try:
        token = tokens.issue(user, device=text(data, "device"), nonce=nonce)
    except tokens.NonceError as exc:
        raise ApiError(401, "google", "La connexion Google a expiré. Réessayez.") from exc
    return {"token": token, "user": serializers.me(user)}


@endpoint("POST", public=True)
def auth_nonce(request):
    return {"nonce": tokens.new_nonce()}


@endpoint("POST", public=True)
def auth_google(request):
    data = json_body(request)
    nonce = text(data, "nonce")
    return _session(google.sign_in(text(data, "id_token"), nonce), data, nonce)


@endpoint("POST", public=True)
def auth_demo(request):
    data = json_body(request)
    user = find_demo_user(text(data, "role"))
    if user is None:
        raise ApiError(404, "not_found", "La démonstration n'est pas disponible sur ce serveur.")
    return _session(user, data)


@endpoint("POST")
def auth_logout(request):
    request.api_token.delete()
    return HttpResponse(status=204)


@endpoint("GET")
def me(request):
    return serializers.me(request.user)


@endpoint("GET")
def notifications(request):
    return paginate(request, request.user.notifications.all(), ("created_at", "id"), serializers.notification)


@endpoint("POST")
def notification_read(request, pk: int):
    item = get_object_or_404(Notification, pk=pk, user=request.user)
    Notification.objects.filter(pk=item.pk).update(read=True)
    return HttpResponse(status=204)


@endpoint("POST")
def notifications_read_all(request):
    request.user.notifications.filter(read=False).update(read=True)
    return HttpResponse(status=204)


@endpoint("GET")
def document(request, pk: int):
    """Same access rule as the web: the owner and administrators only."""
    return web_document(request, pk)
