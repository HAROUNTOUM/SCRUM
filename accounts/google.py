"""Google sign-in rules: a verified address on the institution's domain, matching an existing account.

Nobody can create an account by signing in: the administration creates accounts (form or CSV
import) and the Google e-mail must match the account's e-mail.
"""
from __future__ import annotations

import logging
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
    "compte": "Connexion impossible. Contactez l'administration.",
    "google": "La connexion Google a échoué. Réessayez.",
    "annule": "Connexion Google annulée.",
}

logger = logging.getLogger(__name__)


def login_error_message(code: str) -> str | None:
    template = LOGIN_ERRORS.get(code)
    return template.format(domain=settings.GOOGLE_ALLOWED_DOMAIN) if template else None


def _refuse(code: str) -> ImmediateHttpResponse:
    return ImmediateHttpResponse(HttpResponseRedirect(f"{reverse('login')}?{urlencode({'erreur': code})}"))


class NoSignupAccountAdapter(DefaultAccountAdapter):
    def is_open_for_signup(self, request: HttpRequest) -> bool:
        return False


class EstinSocialAccountAdapter(DefaultSocialAccountAdapter):
    def pre_social_login(self, request: HttpRequest, sociallogin) -> None:
        data = sociallogin.account.extra_data or {}
        email = (data.get("email") or getattr(sociallogin.user, "email", "") or "").strip().lower()
        domain = settings.GOOGLE_ALLOWED_DOMAIN.lower()
        if not email.endswith("@" + domain):
            raise _refuse("domaine")
        if data.get("email_verified", data.get("verified_email")) is not True:
            raise _refuse("non_verifie")

        if sociallogin.is_existing:  # Google account already linked to a user
            user = sociallogin.user
        else:
            user = User.objects.filter(email__iexact=email).first()
            if user is None:
                logger.warning("Google sign-in refused: unknown pre-created account")
                raise _refuse("compte")
        if not user.is_active:
            logger.warning("Google sign-in refused: inactive account")
            raise _refuse("compte")
        if not sociallogin.is_existing:
            sociallogin.connect(request, user)
            audit(user, "google_linked", f"user:{user.pk}", "", email)

    def is_open_for_signup(self, request: HttpRequest, sociallogin) -> bool:
        return False

    def on_authentication_error(self, request, provider, error=None, exception=None, extra_context=None) -> None:
        raise _refuse("annule" if error == "cancelled" else "google")
