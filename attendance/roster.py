"""Roster of a session: every student of the group with their attendance (if any)."""
from __future__ import annotations

from dataclasses import dataclass

from accounts.models import User
from academics.models import Session

from .models import Attendance


@dataclass(frozen=True)
class RosterRow:
    student: User
    attendance: Attendance | None

    @property
    def label(self) -> str:
        if self.attendance is None:
            return "—"
        return self.attendance.get_status_display()

    @property
    def tone(self) -> str:
        if self.attendance is None:
            return "off"
        if self.attendance.status == Attendance.Status.PRESENT:
            return "warn" if self.attendance.late else "ok"
        return "bad" if self.attendance.status == Attendance.Status.ABSENT else "info"


def build_roster(session: Session) -> list[RosterRow]:
    by_student = {a.student_id: a for a in session.attendances.all()}
    students = User.objects.filter(student__group=session.slot.group_id, is_active=True).order_by("last_name", "first_name")
    return [RosterRow(s, by_student.get(s.pk)) for s in students]
