import datetime as dt

from django.shortcuts import get_object_or_404
from django.utils import timezone

from academics.models import Session
from attendance.lifecycle import LifecycleError, close_session
from attendance.roster import build_roster
from reports.services import teacher_hours

from .. import serializers
from ..http import ApiError, endpoint

UPCOMING_DAYS = 7
RECENT_DAYS = 30


def _own_sessions(user):
    return Session.objects.filter(slot__teacher=user).select_related(
        "slot__subject", "slot__group__promo", "slot__group__section", "slot__room", "slot__teacher",
    )


def _detail(session) -> dict:
    return {
        **serializers.session(session),
        "can_close": session.status == Session.Status.OPEN,
        "roster": [serializers.roster_row(r) for r in build_roster(session)],
    }


@endpoint("GET", role="teacher")
def sessions(request):
    today = timezone.localdate()
    mine = _own_sessions(request.user)
    upcoming = mine.filter(date__gte=today, date__lte=today + dt.timedelta(days=UPCOMING_DAYS)).order_by("date", "start_time")
    recent = (
        mine.filter(date__lt=today, date__gte=today - dt.timedelta(days=RECENT_DAYS))
        .exclude(status=Session.Status.SCHEDULED).order_by("-date", "-start_time")
    )
    month = teacher_hours(teacher=request.user, date_from=today.replace(day=1), date_to=today)
    return {
        "today": today,
        "upcoming": [serializers.session(s) for s in upcoming],
        "recent": [serializers.session(s) for s in recent],
        "month_hours": serializers.hour_row(month[0]) if month else None,
    }


@endpoint("GET", role="teacher")
def session_detail(request, pk: int):
    return _detail(get_object_or_404(_own_sessions(request.user), pk=pk))


@endpoint("POST", role="teacher")
def session_close(request, pk: int):
    session = get_object_or_404(_own_sessions(request.user), pk=pk)
    try:
        close_session(session, by=request.user)
    except LifecycleError as exc:
        raise ApiError(409, "conflict", str(exc)) from exc
    return _detail(_own_sessions(request.user).get(pk=pk))
