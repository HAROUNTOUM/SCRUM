from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class Role(models.TextChoices):
        STUDENT = "student", "Étudiant"
        TEACHER = "teacher", "Enseignant"
        ADMIN = "admin", "Administrateur"

    role = models.CharField(max_length=10, choices=Role.choices, default=Role.STUDENT)

    class Meta:
        verbose_name = "utilisateur"
        verbose_name_plural = "utilisateurs"

    @property
    def is_student(self) -> bool:
        return self.role == self.Role.STUDENT

    @property
    def is_teacher(self) -> bool:
        return self.role == self.Role.TEACHER

    @property
    def is_admin_role(self) -> bool:
        return self.role == self.Role.ADMIN or self.is_superuser

    @property
    def display_name(self) -> str:
        return self.get_full_name() or self.username


class Card(models.Model):
    """An RFID card. Replacing a lost card = deactivate it and add another."""

    uid = models.CharField("UID", max_length=32, unique=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="cards")
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "carte RFID"
        verbose_name_plural = "cartes RFID"

    def save(self, *args, **kwargs):
        self.uid = normalize_uid(self.uid)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.uid} ({self.user})"


def normalize_uid(raw: str) -> str:
    """Readers format UIDs differently (case, separators); store one canonical form."""
    return "".join(ch for ch in raw.strip().upper() if ch.isalnum())
