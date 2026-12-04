import datetime as dt

from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from academics.models import Session
from accounts.permissions import teacher_required
from reports.services import teacher_hours

from .lifecycle import LifecycleError, close_session
from .roster import build_roster


def _own_session(request: HttpRequest, pk: int) -> Session:
    return get_object_or_404(
        Session.objects.select_related("slot__subject", "slot__group__promo", "slot__group__section", "slot__room"), pk=pk, slot__teacher=request.user,
    )


@teacher_required
def today(request: HttpRequest) -> HttpResponse:
    now = timezone.localtime()
    today_date = now.date()
    sessions = (
        Session.objects.filter(slot__teacher=request.user, date__gte=today_date, date__lte=today_date + dt.timedelta(days=7))
        .select_related("slot__subject", "slot__group__promo", "slot__group__section", "slot__room").order_by("date", "start_time")
    )
    recent = (
        Session.objects.filter(slot__teacher=request.user, date__lt=today_date, date__gte=today_date - dt.timedelta(days=30))
        .exclude(status=Session.Status.SCHEDULED)
        .select_related("slot__subject", "slot__group__promo", "slot__group__section", "slot__room").order_by("-date", "-start_time")
    )
    month = teacher_hours(teacher=request.user, date_from=today_date.replace(day=1), date_to=today_date)
    return render(request, "teacher/today.html", {
        "sessions": sessions, "recent": recent, "today": today_date, "month": month[0] if month else None,
    })


@teacher_required
def session_detail(request: HttpRequest, pk: int) -> HttpResponse:
    session = _own_session(request, pk)
    roster = build_roster(session)
    present = sum(1 for r in roster if r.attendance and r.attendance.status == "present")
    return render(request, "teacher/session.html", {"session": session, "roster": roster, "present": present})


@teacher_required
@require_POST
def session_close(request: HttpRequest, pk: int) -> HttpResponse:
    session = _own_session(request, pk)
    try:
        absent = close_session(session, by=request.user)
    except LifecycleError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, f"Séance clôturée : {absent} absent(s) enregistré(s).")
    return redirect("teacher_session", pk=pk)
