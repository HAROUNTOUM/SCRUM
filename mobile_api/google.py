"""Native Google sign-in: the app sends an ID token, the rules are those of the web sign-in."""
from __future__ import annotations

from allauth.socialaccount.models import SocialAccount
from django.conf import settings
from django.utils.crypto import constant_time_compare
from google.auth import exceptions as google_exceptions
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token

from accounts.google import AccessRefused, authorized_user
from accounts.models import User
from core.services import audit

from . import tokens
from .http import ApiError


def _claims(raw_token: str) -> dict:
    """Google's library checks the signature, audience, issuer and expiry."""
    try:
        return id_token.verify_oauth2_token(raw_token, google_requests.Request(), settings.GOOGLE_CLIENT_ID)
    except google_exceptions.TransportError as exc:
        raise ApiError(503, "google_unavailable", "Google est injoignable. Réessayez.") from exc
    except (ValueError, google_exceptions.GoogleAuthError) as exc:
        raise ApiError(401, "google", "La connexion Google a échoué. Réessayez.") from exc


def sign_in(raw_token: str, nonce: str) -> User:
    if not settings.GOOGLE_CLIENT_ID:
        raise ApiError(503, "google_unavailable", "La connexion Google n'est pas configurée sur ce serveur.")
    try:
        tokens.check_nonce(nonce)
    except tokens.NonceError as exc:
        raise ApiError(401, "google", "La connexion Google a expiré. Réessayez.") from exc
    claims = _claims(raw_token)
    if not constant_time_compare(str(claims.get("nonce", "")), nonce):
        raise ApiError(401, "google", "La connexion Google a échoué. Réessayez.")

    linked = SocialAccount.objects.select_related("user").filter(provider="google", uid=str(claims["sub"])).first()
    try:
        user = authorized_user(claims.get("email", ""), claims.get("email_verified"), linked.user if linked else None)
    except AccessRefused as exc:
        raise ApiError(403, exc.code, str(exc)) from exc
    if linked is None:
        SocialAccount.objects.create(
            user=user, provider="google", uid=str(claims["sub"]),
            extra_data={"email": claims["email"], "email_verified": True},
        )
        audit(user, "google_linked", f"user:{user.pk}", "", claims["email"])
    return user
