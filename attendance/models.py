from django.conf import settings
from django.db import models

from academics.models import Reader, Session, Subject


class Attendance(models.Model):
    """One student x one session. Absent rows are created when the session closes."""

    class Status(models.TextChoices):
        PRESENT = "present", "Présent"
        ABSENT = "absent", "Absent"
        JUSTIFIED = "justified", "Absent justifié"

    session = models.ForeignKey(Session, on_delete=models.CASCADE, related_name="attendances")
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="attendances")
    status = models.CharField(max_length=10, choices=Status.choices)
    late = models.BooleanField(default=False)
    scan_at = models.DateTimeField(null=True, blank=True)
    manual = models.BooleanField(default=False)

    class Meta:
        verbose_name = "présence"
        verbose_name_plural = "présences"
        constraints = [
            models.UniqueConstraint(fields=["session", "student"], name="unique_attendance_per_session_student"),
        ]
        indexes = [models.Index(fields=["student", "status"])]

    @property
    def is_absence(self) -> bool:
        return self.status in (self.Status.ABSENT, self.Status.JUSTIFIED)

    def __str__(self) -> str:
        return f"{self.student} {self.session} {self.status}"


class Scan(models.Model):
    """Every badge event is logged, accepted or not (traceability of refusals)."""

    card_uid = models.CharField(max_length=64)
    reader = models.ForeignKey(Reader, null=True, blank=True, on_delete=models.SET_NULL)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    session = models.ForeignKey(Session, null=True, blank=True, on_delete=models.SET_NULL, related_name="scans")
    at = models.DateTimeField()
    code = models.CharField(max_length=32)
    ok = models.BooleanField()
    message = models.CharField(max_length=200, blank=True)

    class Meta:
        verbose_name = "pointage"
        verbose_name_plural = "pointages"
        ordering = ["-at", "-id"]

    def __str__(self) -> str:
        return f"{self.card_uid} {self.code}"


class AlertSent(models.Model):
    """Remembers that the threshold alert already fired for (student, subject)."""

    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="alerts")
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE)
    absences = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "alerte d'absentéisme"
        verbose_name_plural = "alertes d'absentéisme"
        constraints = [
            models.UniqueConstraint(fields=["student", "subject"], name="unique_alert_per_student_subject"),
        ]

    def __str__(self) -> str:
        return f"{self.student} {self.subject} ({self.absences})"
