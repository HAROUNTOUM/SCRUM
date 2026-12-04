"""Per-student, per-subject attendance counters."""
from __future__ import annotations

from dataclasses import dataclass

from django.db.models import Count

from academics.models import Session, Subject
from core.services import get_setting

from .models import Attendance


@dataclass(frozen=True)
class SubjectStats:
    subject: Subject
    held: int
    present: int
    unjustified: int
    justified: int
    threshold: int

    @property
    def absences(self) -> int:
        return self.unjustified + self.justified

    @property
    def at_threshold(self) -> bool:
        return self.absences >= self.threshold


def student_stats(student) -> list[SubjectStats]:
    """Counters over closed sessions only (cancelled/missed are not 'held')."""
    counts: dict[tuple[int, str], int] = {
        (sid, st): n
        for sid, st, n in Attendance.objects.filter(student=student, session__status=Session.Status.CLOSED)
        .values_list("session__slot__subject", "status").annotate(n=Count("id"))
    }
    subject_ids = {sid for sid, _ in counts}
    threshold = get_setting("alert_threshold")
    subjects = Subject.objects.filter(pk__in=subject_ids)
    return [
        SubjectStats(
            subject=s,
            held=sum(n for (sid, _), n in counts.items() if sid == s.pk),
            present=counts.get((s.pk, Attendance.Status.PRESENT), 0),
            unjustified=counts.get((s.pk, Attendance.Status.ABSENT), 0),
            justified=counts.get((s.pk, Attendance.Status.JUSTIFIED), 0),
            threshold=threshold,
        )
        for s in subjects
    ]
