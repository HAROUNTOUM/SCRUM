from django.conf import settings
from django.db import models


class Setting(models.Model):
    """Integer parameter editable by the administrator (threshold, delays...)."""

    key = models.CharField(max_length=64, primary_key=True)
    value = models.IntegerField()

    class Meta:
        verbose_name = "paramètre"
        verbose_name_plural = "paramètres"

    def __str__(self) -> str:
        return f"{self.key}={self.value}"


class Notification(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    read = models.BooleanField(default=False)

    class Meta:
        verbose_name = "notification"
        verbose_name_plural = "notifications"
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return self.title


class AuditLog(models.Model):
    """Append-only trace of status changes (who, when, old, new, reason)."""

    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=64)
    target = models.CharField(max_length=120)
    old_value = models.CharField(max_length=120, blank=True)
    new_value = models.CharField(max_length=120, blank=True)
    reason = models.TextField(blank=True)
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "historique"
        verbose_name_plural = "historique"
        ordering = ["-at", "-id"]

    def __str__(self) -> str:
        return f"{self.action} {self.target}"


class SiteConfig(models.Model):
    """Institution-wide settings (a single row). Integer rules live in Setting."""

    institution_name = models.CharField("nom de l'établissement", max_length=160, default="Établissement")
    academic_year = models.CharField(
        "année universitaire", max_length=9, blank=True, help_text="Format AAAA/AAAA, par ex. 2026/2027.",
    )
    s1_start = models.DateField("début du semestre 1", null=True, blank=True)
    s2_start = models.DateField("début du semestre 2", null=True, blank=True)
    year_end = models.DateField("fin de l'année universitaire", null=True, blank=True)
    alert_emails = models.BooleanField(
        "envoyer les alertes par e-mail", default=True,
        help_text="Les notifications restent visibles dans l'application même si l'envoi d'e-mails est désactivé.",
    )

    class Meta:
        verbose_name = "configuration"
        verbose_name_plural = "configuration"

    def __str__(self) -> str:
        return self.institution_name

    @classmethod
    def load(cls) -> "SiteConfig":
        config, _ = cls.objects.get_or_create(pk=1)
        return config
