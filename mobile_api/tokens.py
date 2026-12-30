"""Opaque bearer tokens and one-time sign-in nonces."""
from __future__ import annotations

import datetime as dt
import hashlib
import secrets

from django.core import signing
from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts.models import User

from .models import ApiToken

LIFETIME = dt.timedelta(days=30)
LAST_USED_PRECISION = dt.timedelta(hours=1)  # avoids one write per request
MAX_TOKENS_PER_USER = 200  # demo accounts are shared: bound the table without signing visitors out early
NONCE_SALT = "mobile_api.nonce"
NONCE_MAX_AGE_SECONDS = 5 * 60


class NonceError(ValueError):
    """The nonce was not issued by this server, is too old, or was already used."""


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def new_nonce() -> str:
    """Signed rather than cached: gunicorn workers do not share a cache."""
    return signing.dumps(secrets.token_urlsafe(16), salt=NONCE_SALT)


def check_nonce(nonce: str) -> None:
    try:
        signing.loads(nonce, salt=NONCE_SALT, max_age=NONCE_MAX_AGE_SECONDS)
    except signing.BadSignature as exc:  # includes SignatureExpired
        raise NonceError("nonce") from exc


def issue(user: User, device: str = "", nonce: str | None = None) -> str:
    """Create a token and return it in clear, once."""
    token = secrets.token_urlsafe(32)
    now = timezone.now()
    ApiToken.objects.filter(expires_at__lte=now).delete()
    try:
        with transaction.atomic():
            ApiToken.objects.create(
                user=user, digest=_digest(token), nonce_digest=_digest(nonce) if nonce else None,
                device=device[:80], expires_at=now + LIFETIME,
            )
    except IntegrityError as exc:
        raise NonceError("nonce") from exc
    stale = list(user.api_tokens.values_list("pk", flat=True)[MAX_TOKENS_PER_USER:])
    if stale:
        ApiToken.objects.filter(pk__in=stale).delete()
    return token


def find(token: str) -> ApiToken | None:
    now = timezone.now()
    row = ApiToken.objects.select_related("user").filter(digest=_digest(token), expires_at__gt=now).first()
    if row is None or not row.user.is_active:
        return None
    if row.last_used_at is None or now - row.last_used_at > LAST_USED_PRECISION:
        ApiToken.objects.filter(pk=row.pk).update(last_used_at=now)
    return row
