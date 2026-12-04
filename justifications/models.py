from django.conf import settings
from django.db import models

from attendance.models import Attendance


class Justification(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "En attente"
        ACCEPTED = "accepted", "Acceptée"
        REFUSED = "refused", "Refusée"

    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="justifications")
    absences = models.ManyToManyField(Attendance, related_name="justifications")
    reason = models.TextField()
    document = models.FileField(upload_to="justifications/%Y/%m/", blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    observation = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "justification"
        verbose_name_plural = "justifications"
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return f"Justification #{self.pk} ({self.get_status_display()})"
