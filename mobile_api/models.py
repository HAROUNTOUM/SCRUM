from django.conf import settings
from django.db import models


class ApiToken(models.Model):
    """A signed-in mobile device. Only the token's digest is stored: a database leak opens no session."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="api_tokens")
    digest = models.CharField(max_length=64, unique=True)
    nonce_digest = models.CharField(max_length=64, unique=True, null=True, blank=True)  # a Google sign-in works once
    device = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(db_index=True)

    class Meta:
        verbose_name = "session mobile"
        verbose_name_plural = "sessions mobiles"
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return f"{self.user} ({self.device or 'appareil inconnu'})"
