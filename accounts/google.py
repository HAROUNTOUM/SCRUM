"""Google sign-in rules: a verified address on the institution's domain, matching an existing account.

Nobody can create an account by signing in: the administration creates accounts (form or CSV
import) and the Google e-mail must match the account's e-mail.
"""
from __future__ import annotations

from urllib.parse import urlencode

from allauth.account.adapter import DefaultAccountAdapter
from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from django.conf import settings
from django.http import HttpRequest, HttpResponseRedirect
from django.urls import reverse

from core.services import audit

from .models import User

LOGIN_ERRORS = {
    "domaine": "Utilisez votre adresse Google @{domain}.",
    "non_verifie": "Votre adresse Google n'est pas vérifiée.",
    "inconnu": "Aucun compte n'est associé à cette adresse. Contactez l'administration.",
    "desactive": "Ce compte est désactivé. Contactez l'administration.",
    "google": "La connexion Google a échoué. Réessayez.",
    "annule": "Connexion Google annulée.",
}


def login_error_message(code: str) -> str | None:
    template = LOGIN_ERRORS.get(code)
    return template.format(domain=settings.GOOGLE_ALLOWED_DOMAIN) if template else None


class AccessRefused(Exception):
    """Sign-in refused; `code` is a key of LOGIN_ERRORS, the text is its message."""

    def __init__(self, code: str):
        super().__init__(login_error_message(code))
        self.code = code


def authorized_user(email: str, verified, linked_user: User | None = None) -> User:
    """The account a Google identity may open. Shared by the web and mobile sign-ins."""
    email = (email or "").strip().lower()
    if not email.endswith("@" + settings.GOOGLE_ALLOWED_DOMAIN.lower()):
        raise AccessRefused("domaine")
    if verified is not True:
        raise AccessRefused("non_verifie")
    user = linked_user or User.objects.filter(email__iexact=email).first()
    if user is None:
        raise AccessRefused("inconnu")
    if not user.is_active:
        raise AccessRefused("desactive")
    return user


def _refuse(code: str) -> ImmediateHttpResponse:
    return ImmediateHttpResponse(HttpResponseRedirect(f"{reverse('login')}?{urlencode({'erreur': code})}"))


class NoSignupAccountAdapter(DefaultAccountAdapter):
    def is_open_for_signup(self, request: HttpRequest) -> bool:
        return False


class EstinSocialAccountAdapter(DefaultSocialAccountAdapter):
    def pre_social_login(self, request: HttpRequest, sociallogin) -> None:
        data = sociallogin.account.extra_data or {}
        email = (data.get("email") or getattr(sociallogin.user, "email", "") or "").strip().lower()
        verified = data.get("email_verified", data.get("verified_email"))
        try:  # is_existing: the Google account is already linked to a user
            user = authorized_user(email, verified, sociallogin.user if sociallogin.is_existing else None)
        except AccessRefused as exc:
            raise _refuse(exc.code) from exc
        if not sociallogin.is_existing:
            sociallogin.connect(request, user)
            audit(user, "google_linked", f"user:{user.pk}", "", email)

    def is_open_for_signup(self, request: HttpRequest, sociallogin) -> bool:
        return False

    def on_authentication_error(self, request, provider, error=None, exception=None, extra_context=None) -> None:
        raise _refuse("annule" if error == "cancelled" else "google")
