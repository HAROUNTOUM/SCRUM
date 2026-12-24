"""Plain dicts sent to the app. Never expose e-mails, card UIDs or tokens to other users here."""
from __future__ import annotations


def role_of(user) -> str:
    return "admin" if user.is_admin_role else user.role


def me(user) -> dict:
    profile = getattr(user, "student", None) if user.is_student else None
    return {
        "id": user.pk, "name": user.display_name, "email": user.email, "role": role_of(user),
        "group": str(profile.group) if profile else None, "matricule": profile.matricule if profile else None,
        "unread_notifications": user.notifications.filter(read=False).count(),
    }


def notification(n) -> dict:
    return {"id": n.pk, "title": n.title, "body": n.body, "created_at": n.created_at, "read": n.read}


def session(s) -> dict:
    return {
        "id": s.pk, "date": s.date, "start": f"{s.start_time:%H:%M}", "end": f"{s.end_time:%H:%M}",
        "status": s.status, "status_label": s.get_status_display(), "makeup": s.is_makeup,
        "subject": s.slot.subject.name, "group": str(s.slot.group), "room": s.slot.room.name,
        "teacher": s.slot.teacher.display_name,
    }


def roster_row(row) -> dict:
    a = row.attendance
    return {
        "student_id": row.student.pk, "name": row.student.display_name,
        "status": a.status if a else None, "status_label": a.get_status_display() if a else "Non pointé",
        "late": bool(a and a.late), "manual": bool(a and a.manual), "scan_at": a.scan_at if a else None,
    }


def absence(a, eligible_ids: set[int] = frozenset()) -> dict:
    return {
        "id": a.pk, "date": a.session.date, "start": f"{a.session.start_time:%H:%M}",
        "subject": a.session.slot.subject.name, "status": a.status, "status_label": a.get_status_display(),
        "can_justify": a.pk in eligible_ids,
    }


def subject_stats(s) -> dict:
    return {
        "subject": s.subject.name, "held": s.held, "present": s.present, "unjustified": s.unjustified,
        "justified": s.justified, "absences": s.absences, "threshold": s.threshold, "at_threshold": s.at_threshold,
    }


def justification(j) -> dict:
    return {
        "id": j.pk, "status": j.status, "status_label": j.get_status_display(), "reason": j.reason,
        "observation": j.observation, "created_at": j.created_at, "decided_at": j.decided_at,
        "has_document": bool(j.document), "student": j.student.display_name,
        "absences": [absence(a) for a in j.absences.all()],
    }


def hour_row(r) -> dict:
    return {
        "teacher": r.teacher.display_name, "period": r.period, "sessions_done": r.sessions_done,
        "planned_hours": r.planned_hours, "done_hours": r.done_hours, "gap": r.gap, "upcoming_hours": r.upcoming_hours,
    }


def ledger_row(r) -> dict:
    return {
        "student": r.student.display_name, "group": r.group, "subject": r.subject.name, "held": r.held,
        "present": r.present, "unjustified": r.unjustified, "justified": r.justified,
        "absences": r.absences, "at_threshold": r.at_threshold,
    }


def alert(a) -> dict:
    return {
        "id": a.pk, "student": a.student.display_name, "subject": a.subject.name,
        "absences": a.absences, "created_at": a.created_at,
    }


def scan(s) -> dict:
    return {
        "id": s.pk, "at": s.at, "ok": s.ok, "code": s.code, "message": s.message,
        "user": s.user.display_name if s.user else None, "reader": s.reader.name if s.reader else None,
    }
