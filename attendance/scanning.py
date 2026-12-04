"""Reader badge handling: the reader only sends a card UID, the server decides."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from django.db import IntegrityError, transaction
from django.utils import timezone

from academics.models import Reader, Session
from accounts.models import Card, normalize_uid
from core.services import get_setting

from .models import Attendance, Scan


@dataclass(frozen=True)
class ScanResult:
    code: str
    ok: bool
    message: str
    late: bool = False


def _log(uid: str, reader, now, result: ScanResult, user=None, session=None) -> ScanResult:
    Scan.objects.create(
        card_uid=uid[:64], reader=reader, user=user, session=session, at=now,
        code=result.code, ok=result.ok, message=result.message,
    )
    return result


def process_scan(token: str, uid: str, now: dt.datetime | None = None) -> ScanResult:
    """Handle one badge. Every outcome except an unknown reader is logged."""
    now = now or timezone.now()
    reader = Reader.objects.filter(token=token, active=True).select_related("room").first()
    if reader is None:
        return ScanResult("invalid_reader", False, "Lecteur inconnu ou désactivé.")

    uid = normalize_uid(uid)
    if not uid:
        return _log(uid, reader, now, ScanResult("unknown_card", False, "Carte illisible."))
    card = Card.objects.filter(uid=uid).select_related("user").first()
    if card is None:
        return _log(uid, reader, now, ScanResult("unknown_card", False, "Carte non reconnue."))
    if not card.active or not card.user.is_active:
        return _log(uid, reader, now, ScanResult("inactive_card", False, "Carte désactivée."), user=card.user)

    user = card.user
    if user.is_teacher:
        return _teacher_scan(reader, user, uid, now)
    if user.is_student:
        return _student_scan(reader, user, uid, now)
    return _log(uid, reader, now, ScanResult("not_allowed", False, "Ce profil ne pointe pas."), user=user)


def _today_sessions(reader: Reader, now: dt.datetime):
    today = timezone.localtime(now).date()
    return Session.objects.filter(date=today, slot__room=reader.room).select_related("slot", "slot__teacher", "slot__group")


def _in_window(session: Session, now: dt.datetime, tolerance_min: int) -> bool:
    return session.start_dt - dt.timedelta(minutes=tolerance_min) <= now <= session.end_dt


def _teacher_scan(reader: Reader, user, uid: str, now: dt.datetime) -> ScanResult:
    tolerance = get_setting("open_tolerance_minutes")
    candidates = [
        s for s in _today_sessions(reader, now).filter(slot__teacher=user)
        if _in_window(s, now, tolerance)
    ]
    if not candidates:
        msg = "Aucune séance prévue pour vous dans cette salle à cette heure."
        return _log(uid, reader, now, ScanResult("no_session", False, msg), user=user)
    # A session already in progress wins (latest start if back-to-back); otherwise the one starting soonest.
    started = [s for s in candidates if s.start_dt <= now]
    if started:
        session = max(started, key=lambda s: s.start_dt)
    else:
        session = min(candidates, key=lambda s: s.start_dt)
    if session.status == Session.Status.OPEN:
        return _log(uid, reader, now, ScanResult("already_open", True, "Séance déjà ouverte."), user, session)
    if session.status == Session.Status.CANCELLED:
        return _log(uid, reader, now, ScanResult("session_cancelled", False, "Séance annulée."), user, session)
    if session.status != Session.Status.SCHEDULED:
        return _log(uid, reader, now, ScanResult("no_session", False, "Séance déjà clôturée."), user, session)
    session.status = Session.Status.OPEN
    session.opened_at = now
    session.save(update_fields=["status", "opened_at"])
    msg = f"Séance ouverte : {session.slot.subject.name} ({session.slot.group.name})."
    return _log(uid, reader, now, ScanResult("opened", True, msg), user, session)


def _student_scan(reader: Reader, user, uid: str, now: dt.datetime) -> ScanResult:
    tolerance = get_setting("open_tolerance_minutes")
    open_sessions = [
        s for s in _today_sessions(reader, now).filter(status=Session.Status.OPEN)
        if _in_window(s, now, tolerance)
    ]
    if not open_sessions:
        msg = "Aucune séance ouverte : attendez l'enseignant."
        return _log(uid, reader, now, ScanResult("session_not_open", False, msg), user=user)
    # Back-to-back: prefer the latest session that has really started, else the earliest upcoming one.
    started = [s for s in open_sessions if s.start_dt <= now]
    session = max(started, key=lambda s: s.start_dt) if started else min(open_sessions, key=lambda s: s.start_dt)

    profile = getattr(user, "student", None)
    if profile is None or profile.group_id != session.slot.group_id:
        return _log(uid, reader, now, ScanResult("wrong_group", False, "Vous n'êtes pas dans ce groupe."), user, session)

    late = now > session.start_dt + dt.timedelta(minutes=get_setting("late_minutes"))
    try:
        with transaction.atomic():
            # Serialise with close/cancel: they lock the same row, so a scan can't slip in half-way.
            locked = Session.objects.select_for_update().get(pk=session.pk)
            if locked.status != Session.Status.OPEN:
                return _log(uid, reader, now, ScanResult("session_not_open", False, "La séance vient d'être clôturée."), user, session)
            Attendance.objects.create(
                session=session, student=user, status=Attendance.Status.PRESENT,
                late=late, scan_at=now,
            )
    except IntegrityError:
        return _log(uid, reader, now, ScanResult("duplicate", False, "Présence déjà enregistrée."), user, session)
    msg = "Présence enregistrée (en retard)." if late else "Présence enregistrée."
    return _log(uid, reader, now, ScanResult("present", True, msg, late=late), user, session)
