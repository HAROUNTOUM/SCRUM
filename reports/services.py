"""Read-only aggregations for the administrator: dashboard, teacher hours, absence ledger."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from django.db.models import Count, Q
from django.utils import timezone

from academics.models import Group, Session, StudentProfile, Subject
from accounts.models import User
from attendance.models import AlertSent, Attendance
from justifications.models import Justification

S = Session.Status
A = Attendance.Status


@dataclass(frozen=True)
class HourRow:
    teacher: User
    period: str
    sessions_done: int
    planned_hours: float  # sessions already finished (end <= now), excluding cancelled
    done_hours: float
    upcoming_hours: float = 0.0  # scheduled sessions still to come: not part of the gap

    @property
    def gap(self) -> float:
        return round(self.done_hours - self.planned_hours, 2)


def semester_label(day: dt.date) -> str:
    """Use the configured semester dates; otherwise September-January = S1, February-August = S2."""
    from core.models import SiteConfig

    config = SiteConfig.load()
    if config.s1_start and config.s2_start and config.s1_start <= day:
        if config.year_end is None or day <= config.year_end:
            year = config.academic_year or f"{config.s1_start.year}/{config.s1_start.year + 1}"
            return f"{year} {'S2' if day >= config.s2_start else 'S1'}"
    start_year = day.year if day.month >= 9 else day.year - 1
    half = "S1" if (day.month >= 9 or day.month == 1) else "S2"
    return f"{start_year}/{start_year + 1} {half}"


MONTHS_FR = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
             "septembre", "octobre", "novembre", "décembre"]


def period(day: dt.date, granularity: str) -> tuple[str, str]:
    """(sort key, human label) of the period containing `day`."""
    if granularity == "week":
        monday = day - dt.timedelta(days=day.weekday())
        sunday = monday + dt.timedelta(days=6)
        return f"{monday:%Y-%m-%d}", f"Semaine du {monday:%d/%m} au {sunday:%d/%m/%Y}"
    if granularity == "month":
        return f"{day:%Y-%m}", f"{MONTHS_FR[day.month - 1].capitalize()} {day.year}"
    if granularity == "semester":
        label = semester_label(day)
        return label, label
    return "", "Total"


def period_key(day: dt.date, granularity: str) -> str:
    return period(day, granularity)[1]


def teacher_hours(
    *, teacher=None, subject=None, group=None, promo=None, date_from=None, date_to=None, granularity: str = "total", now=None,
) -> list[HourRow]:
    """Done = closed sessions. Planned = non-cancelled sessions already finished, so the gap never
    counts future work as missing; sessions still to come are reported separately."""
    now = now or timezone.now()
    qs = Session.objects.exclude(status=S.CANCELLED).select_related("slot__teacher")
    if teacher:
        qs = qs.filter(slot__teacher=teacher)
    if subject:
        qs = qs.filter(slot__subject=subject)
    if group:
        qs = qs.filter(slot__group=group)
    if promo:
        qs = qs.filter(slot__group__promo=promo)
    if date_from:
        qs = qs.filter(date__gte=date_from)
    if date_to:
        qs = qs.filter(date__lte=date_to)
    acc: dict[tuple[int, str], dict] = {}
    teachers: dict[int, User] = {}
    for s in qs:
        t = s.slot.teacher
        teachers[t.pk] = t
        sort_key, label = period(s.date, granularity)
        cell = acc.setdefault((t.pk, sort_key), {"label": label, "n": 0, "planned": 0.0, "done": 0.0, "upcoming": 0.0})
        if s.status == S.CLOSED:
            cell["n"] += 1
            cell["done"] += s.duration_hours
            cell["planned"] += s.duration_hours
        elif s.end_dt <= now:
            cell["planned"] += s.duration_hours  # should have happened (missed, or still not closed)
        else:
            cell["upcoming"] += s.duration_hours
    rows = sorted(acc.items(), key=lambda kv: (teachers[kv[0][0]].last_name, teachers[kv[0][0]].first_name, kv[0][1]))
    return [
        HourRow(teachers[tid], c["label"], c["n"], round(c["planned"], 2), round(c["done"], 2), round(c["upcoming"], 2))
        for (tid, _), c in rows
    ]


@dataclass(frozen=True)
class LedgerRow:
    student: User
    group: str
    subject: Subject
    held: int
    present: int
    unjustified: int
    justified: int
    at_threshold: bool

    @property
    def absences(self) -> int:
        return self.unjustified + self.justified


def absence_ledger(*, group=None, promo=None, subject=None, only_at_threshold: bool = False, threshold: int = 3) -> list[LedgerRow]:
    """One row per (student, subject) over closed sessions."""
    qs = Attendance.objects.filter(session__status=S.CLOSED)
    if group:
        qs = qs.filter(session__slot__group=group)
    if promo:
        qs = qs.filter(session__slot__group__promo=promo)
    if subject:
        qs = qs.filter(session__slot__subject=subject)
    data = qs.values("student", "session__slot__subject").annotate(
        held=Count("id"),
        present=Count("id", filter=Q(status=A.PRESENT)),
        unjustified=Count("id", filter=Q(status=A.ABSENT)),
        justified=Count("id", filter=Q(status=A.JUSTIFIED)),
    )
    students = {u.pk: u for u in User.objects.filter(pk__in={d["student"] for d in data}).select_related("student__group__promo", "student__group__section")}
    subjects = {s.pk: s for s in Subject.objects.all()}
    rows = []
    for d in data:
        absences = d["unjustified"] + d["justified"]
        if only_at_threshold and absences < threshold:
            continue
        stu = students[d["student"]]
        rows.append(LedgerRow(
            stu, str(stu.student.group), subjects[d["session__slot__subject"]],
            d["held"], d["present"], d["unjustified"], d["justified"], absences >= threshold,
        ))
    return sorted(rows, key=lambda r: (-r.absences, r.student.last_name, r.subject.name))


def attendance_rate(present: int, total: int) -> int:
    return round(100 * present / total) if total else 0


def dashboard() -> dict:
    closed = Attendance.objects.filter(session__status=S.CLOSED)
    totals = closed.aggregate(
        total=Count("id"), present=Count("id", filter=Q(status=A.PRESENT)),
        unjustified=Count("id", filter=Q(status=A.ABSENT)), justified=Count("id", filter=Q(status=A.JUSTIFIED)),
    )
    by_group = []
    for g in Group.objects.select_related("promo", "section"):
        c = closed.filter(session__slot__group=g).aggregate(total=Count("id"), present=Count("id", filter=Q(status=A.PRESENT)))
        by_group.append({"name": str(g), "total": c["total"], "rate": attendance_rate(c["present"], c["total"])})
    by_subject = []
    for s in Subject.objects.all():
        c = closed.filter(session__slot__subject=s).aggregate(total=Count("id"), present=Count("id", filter=Q(status=A.PRESENT)))
        if c["total"]:
            by_subject.append({"name": s.name, "total": c["total"], "rate": attendance_rate(c["present"], c["total"])})
    pending = Justification.objects.filter(status=Justification.Status.PENDING)
    return {
        "students": StudentProfile.objects.count(),
        "teachers": User.objects.filter(role=User.Role.TEACHER).count(),
        "groups": Group.objects.count(),
        "subjects": Subject.objects.count(),
        "sessions_scheduled": Session.objects.exclude(status=S.CANCELLED).count(),
        "sessions_done": Session.objects.filter(status=S.CLOSED).count(),
        "overall_rate": attendance_rate(totals["present"], totals["total"]),
        "unjustified": totals["unjustified"],
        "justified": totals["justified"],
        "pending_justifications": pending.count(),
        "pending_list": pending.select_related("student")[:6],
        "alerts": AlertSent.objects.select_related("student", "subject").order_by("-created_at")[:8],
        "alert_count": AlertSent.objects.count(),
        "by_group": by_group,
        "by_subject": sorted(by_subject, key=lambda x: x["rate"]),
        "hours": teacher_hours()[:8],
    }
