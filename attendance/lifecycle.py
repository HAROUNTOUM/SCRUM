"""Session lifecycle: close, cancel, makeup, manual correction, periodic sweep."""
from __future__ import annotations

import datetime as dt

from django.db import transaction
from django.utils import timezone

from academics.models import Session, Slot
from accounts.models import User
from core.services import audit, notify

from .alerts import check_alert
from .models import Attendance


class LifecycleError(ValueError):
    """A requested transition is not allowed."""


def close_session(session: Session, by=None, now: dt.datetime | None = None) -> int:
    """Close an open session; absent students get an ABSENT row. Returns the number of absentees."""
    now = now or timezone.now()
    with transaction.atomic():
        session = Session.objects.select_for_update().select_related("slot__group", "slot__subject").get(pk=session.pk)
        if session.status != Session.Status.OPEN:
            raise LifecycleError("Seule une séance ouverte peut être clôturée.")
        present_ids = set(session.attendances.values_list("student_id", flat=True))
        absentees = list(
            User.objects.filter(student__group=session.slot.group, is_active=True).exclude(pk__in=present_ids)
        )
        Attendance.objects.bulk_create(
            [Attendance(session=session, student=u, status=Attendance.Status.ABSENT) for u in absentees],
            ignore_conflicts=True,
        )
        session.status = Session.Status.CLOSED
        session.closed_at = now
        session.save(update_fields=["status", "closed_at"])
        audit(by, "session_closed", f"session:{session.pk}", "open", "closed")
    for student in absentees:  # outside the lock: alerts send e-mail
        check_alert(student, session.slot.subject)
    return len(absentees)


def cancel_session(session: Session, by) -> None:
    """Admin cancels a scheduled/open session. Attendance already taken is discarded."""
    with transaction.atomic():
        session = Session.objects.select_for_update().select_related("slot__group", "slot__teacher", "slot__subject").get(pk=session.pk)
        if session.status not in (Session.Status.SCHEDULED, Session.Status.OPEN):
            raise LifecycleError("Cette séance ne peut plus être annulée.")
        old = session.status
        session.attendances.all().delete()
        session.status = Session.Status.CANCELLED
        session.save(update_fields=["status"])
        audit(by, "session_cancelled", f"session:{session.pk}", old, "cancelled")
    _notify_concerned(session, "Séance annulée")


def create_makeup(slot: Slot, date: dt.date, start: dt.time, end: dt.time, by) -> Session:
    if end <= start:
        raise LifecycleError("L'heure de fin doit suivre l'heure de début.")
    if Session.objects.filter(slot=slot, date=date, start_time=start).exists():
        raise LifecycleError("Une séance existe déjà à cette date et heure pour ce créneau.")
    session = Session.objects.create(
        slot=slot, date=date, start_time=start, end_time=end, is_makeup=True,
    )
    audit(by, "makeup_created", f"session:{session.pk}", "", "scheduled")
    _notify_concerned(session, "Séance de rattrapage programmée")
    return session


def _notify_concerned(session: Session, title: str) -> None:
    slot = session.slot
    body = f"{slot.subject.name} — {slot.group.name}, le {session.date:%d/%m/%Y} à {session.start_time:%H:%M}."
    notify(slot.teacher, title, body)
    for student in User.objects.filter(student__group=slot.group, is_active=True):
        notify(student, title, body)


def correct_attendance(session: Session, student, status: str, by, reason: str) -> Attendance:
    """Admin fixes a presence (forgotten card, reader failure). Reason is mandatory and audited."""
    if not reason.strip():
        raise LifecycleError("Un motif est obligatoire pour corriger une présence.")
    if status not in Attendance.Status.values:
        raise LifecycleError("Statut inconnu.")
    session.refresh_from_db(fields=["status"])  # the caller's instance may be stale
    if session.status not in (Session.Status.OPEN, Session.Status.CLOSED):
        raise LifecycleError("Seule une séance ouverte ou réalisée peut être corrigée.")
    if not student.is_student or student.student.group_id != session.slot.group_id:
        raise LifecycleError("Cet étudiant n'appartient pas au groupe de la séance.")
    with transaction.atomic():
        att, created = Attendance.objects.select_for_update().get_or_create(
            session=session, student=student, defaults={"status": status, "manual": True},
        )
        old = "none" if created else att.status
        att.status = status
        att.manual = True
        att.late = att.late and status == Attendance.Status.PRESENT
        att.save()
        audit(by, "attendance_corrected", f"attendance:{att.pk}", old, status, reason)
    if session.status == Session.Status.CLOSED:
        check_alert(student, session.slot.subject)
    return att


def close_due_sessions(now: dt.datetime | None = None) -> tuple[int, int]:
    """Sweep: close open sessions past their end, mark never-opened ones as missed."""
    now = now or timezone.now()
    today = timezone.localtime(now).date()
    closed = missed = 0
    for session in Session.objects.filter(status=Session.Status.OPEN, date__lte=today):
        if session.end_dt <= now:
            try:
                close_session(session, by=None, now=now)
            except LifecycleError:  # a teacher closed it a moment ago: nothing left to do
                continue
            closed += 1
    for session in Session.objects.filter(status=Session.Status.SCHEDULED, date__lte=today):
        if session.end_dt < now:
            session.status = Session.Status.MISSED
            session.save(update_fields=["status"])
            missed += 1
    return closed, missed
