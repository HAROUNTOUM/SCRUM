import datetime as dt
import secrets

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class Promo(models.Model):
    """A cohort (e.g. « 1CP », « 2CS SIL »). Every group belongs to one promo."""

    name = models.CharField("nom", max_length=60, unique=True)
    order = models.PositiveSmallIntegerField("ordre d'affichage", default=0)

    class Meta:
        verbose_name = "promo"
        verbose_name_plural = "promos"
        ordering = ["order", "name"]

    def __str__(self) -> str:
        return self.name


class Section(models.Model):
    """Optional level between promo and group (e.g. « Section A »)."""

    promo = models.ForeignKey(Promo, on_delete=models.PROTECT, related_name="sections")
    name = models.CharField("nom", max_length=60)

    class Meta:
        verbose_name = "section"
        verbose_name_plural = "sections"
        ordering = ["promo__order", "promo__name", "name"]
        constraints = [models.UniqueConstraint(fields=["promo", "name"], name="unique_section_per_promo")]

    def __str__(self) -> str:
        return f"{self.promo} · {self.name}"


class Group(models.Model):
    promo = models.ForeignKey(Promo, on_delete=models.PROTECT, related_name="groups")
    section = models.ForeignKey(
        Section, on_delete=models.PROTECT, related_name="groups", null=True, blank=True,
        help_text="Facultatif : laissez vide si la promo n'a pas de sections.",
    )
    name = models.CharField("nom", max_length=80)

    class Meta:
        verbose_name = "groupe"
        verbose_name_plural = "groupes"
        ordering = ["promo__order", "promo__name", "section__name", "name"]
        constraints = [models.UniqueConstraint(fields=["promo", "name"], name="unique_group_per_promo")]

    def __str__(self) -> str:
        parts = [self.promo.name] if self.promo_id else []
        if self.section_id:
            parts.append(self.section.name)
        parts.append(self.name)
        return " · ".join(parts)

    def clean(self) -> None:
        if self.section_id and self.promo_id and self.section.promo_id != self.promo_id:
            raise ValidationError({"section": "Cette section appartient à une autre promo."})


class StudentProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="student")
    group = models.ForeignKey(Group, on_delete=models.PROTECT, related_name="students")
    matricule = models.CharField(max_length=32, unique=True)

    class Meta:
        verbose_name = "profil étudiant"
        verbose_name_plural = "profils étudiants"
        ordering = ["user__last_name", "user__first_name"]

    def __str__(self) -> str:
        return f"{self.user.display_name} ({self.matricule})"


class Subject(models.Model):
    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=120)

    class Meta:
        verbose_name = "matière"
        verbose_name_plural = "matières"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Room(models.Model):
    name = models.CharField(max_length=60, unique=True)

    class Meta:
        verbose_name = "salle"
        verbose_name_plural = "salles"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


def _new_token() -> str:
    return secrets.token_urlsafe(24)


class Reader(models.Model):
    """A physical RFID reader. One token per reader, bound to one room."""

    name = models.CharField(max_length=80)
    room = models.ForeignKey(Room, on_delete=models.PROTECT, related_name="readers")
    token = models.CharField(max_length=64, unique=True, default=_new_token)
    active = models.BooleanField(default=True)


    class Meta:
        verbose_name = "lecteur RFID"
        verbose_name_plural = "lecteurs RFID"
    def __str__(self) -> str:
        return f"{self.name} ({self.room})"


class Slot(models.Model):
    """A weekly timetable slot."""

    WEEKDAYS = [
        (0, "Lundi"), (1, "Mardi"), (2, "Mercredi"), (3, "Jeudi"),
        (4, "Vendredi"), (5, "Samedi"), (6, "Dimanche"),
    ]

    group = models.ForeignKey(Group, on_delete=models.PROTECT, related_name="slots")
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name="slots")
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="slots",
        limit_choices_to={"role": "teacher"},
    )
    room = models.ForeignKey(Room, on_delete=models.PROTECT, related_name="slots")
    weekday = models.PositiveSmallIntegerField(choices=WEEKDAYS)
    start_time = models.TimeField()
    end_time = models.TimeField()

    LOCKED_FIELDS = ("group_id", "subject_id", "teacher_id", "room_id", "weekday", "start_time", "end_time")

    class Meta:
        verbose_name = "créneau d'emploi du temps"
        verbose_name_plural = "créneaux d'emploi du temps"
        ordering = ["weekday", "start_time"]
        constraints = [
            models.CheckConstraint(condition=models.Q(end_time__gt=models.F("start_time")), name="slot_end_after_start"),
        ]

    def __str__(self) -> str:
        return f"{self.group} {self.subject} {self.get_weekday_display()} {self.start_time:%H:%M}"

    def _changed(self) -> bool:
        if not self.pk:
            return False
        old = Slot.objects.filter(pk=self.pk).first()
        return old is not None and any(getattr(old, f) != getattr(self, f) for f in self.LOCKED_FIELDS)

    def clean(self) -> None:
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            raise ValidationError("L'heure de fin doit suivre l'heure de début (un créneau ne traverse pas minuit).")
        if self._changed() and self.sessions.exclude(status="scheduled").exists():
            raise ValidationError(
                "Ce créneau a déjà des séances ouvertes, réalisées, annulées ou non tenues : "
                "créez un nouveau créneau au lieu de le modifier, pour ne pas réécrire l'historique."
            )

    def save(self, *args, **kwargs):
        changed = self._changed()
        if changed or not self.pk:
            self.clean()
        super().save(*args, **kwargs)
        if changed:  # only never-opened regular sessions remain: drop them, "Générer" recreates them
            self.sessions.filter(status="scheduled", is_makeup=False).delete()


class Session(models.Model):
    class Status(models.TextChoices):
        SCHEDULED = "scheduled", "Programmée"
        OPEN = "open", "Ouverte"
        CLOSED = "closed", "Réalisée"
        CANCELLED = "cancelled", "Annulée"
        MISSED = "missed", "Non tenue"

    slot = models.ForeignKey(Slot, on_delete=models.PROTECT, related_name="sessions")
    date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.SCHEDULED)
    is_makeup = models.BooleanField(default=False)
    opened_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "séance"
        verbose_name_plural = "séances"
        ordering = ["date", "start_time"]
        constraints = [
            models.UniqueConstraint(fields=["slot", "date", "start_time"], name="unique_session_per_slot_date_time"),
        ]
        indexes = [models.Index(fields=["status", "date"])]

    def __str__(self) -> str:
        return f"{self.slot.subject} {self.date} {self.start_time:%H:%M}"

    def _at(self, t: dt.time) -> dt.datetime:
        return timezone.make_aware(dt.datetime.combine(self.date, t))

    @property
    def start_dt(self) -> dt.datetime:
        return self._at(self.start_time)

    @property
    def end_dt(self) -> dt.datetime:
        return self._at(self.end_time)

    @property
    def duration_hours(self) -> float:
        delta = dt.datetime.combine(self.date, self.end_time) - dt.datetime.combine(self.date, self.start_time)
        return delta.total_seconds() / 3600
