"""Justification rules: deadline, file checks, one resubmission after a refusal, audited decisions."""
from __future__ import annotations

import datetime as dt
import os
from collections.abc import Iterable

from django.conf import settings
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from attendance.models import Attendance
from core.services import audit, get_setting, notify

from .models import Justification

SIGNATURES = {
    ".pdf": (b"%PDF-",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".png": (b"\x89PNG\r\n\x1a\n",),
}
MAX_REFUSALS_PER_ABSENCE = 1  # a refused absence may be resubmitted once


class JustificationError(ValueError):
    """The submission or decision breaks a rule; the message is shown to the user."""


def validate_document(file) -> None:
    if not file:
        return
    ext = os.path.splitext(file.name)[1].lower()
    if ext not in settings.JUSTIFICATION_ALLOWED_EXTENSIONS:
        raise JustificationError("Format de fichier non accepté (PDF, JPG ou PNG).")
    if file.size > settings.JUSTIFICATION_MAX_BYTES:
        raise JustificationError("Le fichier dépasse 5 Mo.")
    head = file.read(8)
    file.seek(0)
    if not any(head.startswith(sig) for sig in SIGNATURES.get(ext, ())):
        raise JustificationError("Le contenu du fichier ne correspond pas à son extension.")


def eligible_absences(student, now: dt.datetime | None = None):
    """Absences the student can still justify: unjustified, within the deadline, none pending,
    and not already refused twice. The same rules `submit` enforces, as a queryset for the UI."""
    today = timezone.localtime(now or timezone.now()).date()
    oldest = today - dt.timedelta(days=get_setting("justification_days"))
    return (
        Attendance.objects.filter(
            student=student, status=Attendance.Status.ABSENT, session__status="closed", session__date__gte=oldest,
        )
        .exclude(justifications__status=Justification.Status.PENDING)
        .annotate(refusals=Count("justifications", filter=Q(justifications__status=Justification.Status.REFUSED)))
        .filter(refusals__lte=MAX_REFUSALS_PER_ABSENCE)
    )


def submit(student, attendance_ids: Iterable[int], reason: str, file=None, now: dt.datetime | None = None) -> Justification:
    now = now or timezone.now()
    ids = list(attendance_ids)
    if not ids:
        raise JustificationError("Sélectionnez au moins une absence.")
    if not reason.strip():
        raise JustificationError("Le motif est obligatoire.")
    validate_document(file)

    today = timezone.localtime(now).date()
    deadline_days = get_setting("justification_days")
    with transaction.atomic():
        # Lock the absences so two simultaneous submissions can't both pass the "no pending" check.
        absences = list(Attendance.objects.select_for_update().filter(pk__in=ids, student=student).select_related("session"))
        if len(absences) != len(set(ids)):
            raise JustificationError("Absence introuvable.")
        for att in absences:
            if att.status != Attendance.Status.ABSENT:
                raise JustificationError("Seule une absence non justifiée peut être justifiée.")
            if today > att.session.date + dt.timedelta(days=deadline_days):
                raise JustificationError(f"Le délai de {deadline_days} jours est dépassé pour l'absence du {att.session.date:%d/%m/%Y}.")
            statuses = list(att.justifications.values_list("status", flat=True))
            if Justification.Status.PENDING in statuses:
                raise JustificationError("Une justification est déjà en attente pour cette absence.")
            if statuses.count(Justification.Status.REFUSED) > MAX_REFUSALS_PER_ABSENCE:
                raise JustificationError("Cette absence ne peut plus être redéposée après deux refus.")
        justification = Justification.objects.create(student=student, reason=reason.strip(), document=file or "")
        justification.absences.set(absences)
    from attendance.alerts import admin_users  # local import: avoids a module cycle at load time

    for admin in admin_users():
        notify(admin, "Nouvelle justification", f"{student.display_name} a déposé une justification.", email=False)
    return justification


def decide(justification: Justification, admin, accept: bool, observation: str = "", now: dt.datetime | None = None) -> None:
    now = now or timezone.now()
    if not accept and not observation.strip():
        raise JustificationError("Une observation est requise pour refuser.")
    with transaction.atomic():
        justification = Justification.objects.select_for_update().get(pk=justification.pk)
        if justification.status != Justification.Status.PENDING:
            raise JustificationError("Cette demande a déjà été traitée.")
        justification.status = Justification.Status.ACCEPTED if accept else Justification.Status.REFUSED
        justification.observation = observation.strip()
        justification.decided_by = admin
        justification.decided_at = now
        justification.save()
        audit(admin, "justification_decided", f"justification:{justification.pk}", "pending", justification.status, observation)
        if accept:
            for att in justification.absences.select_for_update():
                if att.status == Attendance.Status.ABSENT:
                    att.status = Attendance.Status.JUSTIFIED
                    att.save(update_fields=["status"])
                    audit(admin, "attendance_justified", f"attendance:{att.pk}", "absent", "justified", observation)
    verdict = "acceptée" if accept else "refusée"
    notify(justification.student, f"Justification {verdict}", observation or f"Votre demande a été {verdict}.")
