"""Settings, notifications and audit helpers shared by every app."""
from __future__ import annotations

import logging

from django.conf import settings
from django.core.mail import send_mail

from .models import AuditLog, Notification, Setting, SiteConfig

logger = logging.getLogger(__name__)

DEFAULT_SETTINGS: dict[str, tuple[int, str]] = {
    "alert_threshold": (3, "Seuil d'alerte (nombre d'absences par matière)"),
    "late_minutes": (15, "Retard : minutes après le début de la séance"),
    "open_tolerance_minutes": (15, "Tolérance d'ouverture de séance (minutes avant/après)"),
    "justification_days": (7, "Délai de dépôt d'une justification (jours)"),
}


def get_setting(key: str) -> int:
    """Return the stored value, or the documented default."""
    try:
        return Setting.objects.get(pk=key).value
    except Setting.DoesNotExist:
        return DEFAULT_SETTINGS[key][0]


def set_setting(key: str, value: int) -> None:
    if key not in DEFAULT_SETTINGS:
        raise KeyError(key)
    Setting.objects.update_or_create(key=key, defaults={"value": value})


def notify(user, title: str, body: str = "", email: bool = True) -> Notification:
    """Create an in-app notification and try to e-mail it (never raises)."""
    notification = Notification.objects.create(user=user, title=title, body=body)
    if email and user.email and SiteConfig.load().alert_emails:
        try:
            send_mail(title, body or title, settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=False)
        except Exception:  # noqa: BLE001 - mail failure must not break attendance
            logger.exception("E-mail notification failed for user %s", user.pk)
    return notification


def audit(actor, action: str, target: str, old: str = "", new: str = "", reason: str = "") -> AuditLog:
    return AuditLog.objects.create(
        actor=actor, action=action, target=target, old_value=old, new_value=new, reason=reason
    )
