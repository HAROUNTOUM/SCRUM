"""Threshold alert: all absences (justified or not) count, fires once, re-arms below the threshold."""
from __future__ import annotations

from django.db import IntegrityError, transaction
from django.db.models import Q

from accounts.models import User
from core.services import get_setting, notify

from .models import AlertSent, Attendance

ABSENCE_STATUSES = (Attendance.Status.ABSENT, Attendance.Status.JUSTIFIED)


def absence_count(student, subject) -> int:
    return Attendance.objects.filter(
        student=student, session__slot__subject=subject,
        session__status="closed", status__in=ABSENCE_STATUSES,
    ).count()


def admin_users():
    return User.objects.filter(Q(role=User.Role.ADMIN) | Q(is_superuser=True), is_active=True).distinct()


def check_alert(student, subject) -> bool:
    """Fire the alert if needed. Returns True when a new alert was created."""
    count = absence_count(student, subject)
    threshold = get_setting("alert_threshold")
    if count < threshold:
        AlertSent.objects.filter(student=student, subject=subject).delete()
        return False
    try:
        with transaction.atomic():
            AlertSent.objects.create(student=student, subject=subject, absences=count)
    except IntegrityError:
        return False  # already alerted for this crossing
    title = f"Avertissement d'absences : {subject.name}"
    body = (
        f"{student.display_name} a atteint {count} absence(s) en {subject.name} "
        f"(seuil : {threshold})."
    )
    notify(student, title, body)
    for admin in admin_users():
        notify(admin, title, body)
    return True
