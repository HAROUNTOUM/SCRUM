from django.shortcuts import get_object_or_404

from academics.models import Session
from attendance.admin_forms import CorrectionForm, MakeupForm, SessionFilterForm
from attendance.lifecycle import LifecycleError, cancel_session, correct_attendance, create_makeup
from attendance.models import AlertSent, Scan
from attendance.roster import build_roster
from core.services import get_setting
from justifications.forms import DecisionForm
from justifications.models import Justification
from justifications.services import JustificationError, decide
from reports import services as reports

from .. import serializers
from ..http import ApiError, endpoint, json_body, paginate, paginate_list, validated

DASHBOARD_COUNTERS = (
    "students", "teachers", "groups", "subjects", "sessions_scheduled", "sessions_done", "overall_rate",
    "unjustified", "justified", "pending_justifications", "alert_count", "by_group", "by_subject",
)
HOUR_GRANULARITIES = ("total", "week", "month", "semester")


def _sessions():
    return Session.objects.select_related(
        "slot__subject", "slot__group__promo", "slot__group__section", "slot__room", "slot__teacher",
    )


def _session_detail(session) -> dict:
    return {
        **serializers.session(session),
        "can_cancel": session.status in (Session.Status.SCHEDULED, Session.Status.OPEN),
        "can_correct": session.status in (Session.Status.OPEN, Session.Status.CLOSED),
        "roster": [serializers.roster_row(r) for r in build_roster(session)],
    }


@endpoint("GET", role="admin")
def dashboard(request):
    data = reports.dashboard()
    return {**{k: data[k] for k in DASHBOARD_COUNTERS}, "threshold": get_setting("alert_threshold")}


@endpoint("GET", role="admin")
def sessions(request):
    filters = validated(SessionFilterForm(request.GET))
    lookups = {
        "date__gte": filters["date_from"], "date__lte": filters["date_to"], "slot__group__promo": filters["promo"],
        "slot__group": filters["group"], "slot__teacher": filters["teacher"], "status": filters["status"],
    }
    qs = _sessions().filter(**{k: v for k, v in lookups.items() if v})
    return paginate(request, qs, ("date", "start_time", "id"), serializers.session)


@endpoint("GET", role="admin")
def session_detail(request, pk: int):
    return _session_detail(get_object_or_404(_sessions(), pk=pk))


@endpoint("POST", role="admin")
def session_cancel(request, pk: int):
    try:
        cancel_session(get_object_or_404(Session, pk=pk), request.user)
    except LifecycleError as exc:
        raise ApiError(409, "conflict", str(exc)) from exc
    return _session_detail(_sessions().get(pk=pk))


@endpoint("POST", role="admin")
def session_makeup(request, pk: int):
    session = get_object_or_404(_sessions(), pk=pk)
    data = validated(MakeupForm(json_body(request)))
    try:
        created = create_makeup(session.slot, data["date"], data["start"], data["end"], request.user)
    except LifecycleError as exc:
        raise ApiError(409, "conflict", str(exc)) from exc
    return _session_detail(_sessions().get(pk=created.pk))


@endpoint("POST", role="admin")
def session_correction(request, pk: int):
    session = get_object_or_404(_sessions(), pk=pk)
    data = validated(CorrectionForm(json_body(request)))
    try:
        correct_attendance(session, data["student"], data["status"], request.user, data["reason"])
    except LifecycleError as exc:
        raise ApiError(409, "conflict", str(exc)) from exc
    return _session_detail(_sessions().get(pk=pk))


def _justifications():
    return Justification.objects.select_related("student").prefetch_related("absences__session__slot__subject")


@endpoint("GET", role="admin")
def justifications(request):
    status = request.GET.get("status", Justification.Status.PENDING)
    if status not in Justification.Status.values:
        raise ApiError(400, "bad_request", "Statut inconnu.")
    return paginate(request, _justifications().filter(status=status), ("created_at", "id"), serializers.justification)


@endpoint("GET", role="admin")
def justification_detail(request, pk: int):
    return serializers.justification(get_object_or_404(_justifications(), pk=pk))


@endpoint("POST", role="admin")
def justification_decision(request, pk: int):
    item = get_object_or_404(_justifications(), pk=pk)
    data = validated(DecisionForm(json_body(request)))
    try:
        decide(item, request.user, data["decision"] == "accept", data["observation"])
    except JustificationError as exc:
        raise ApiError(409, "conflict", str(exc)) from exc
    return serializers.justification(_justifications().get(pk=pk))


@endpoint("GET", role="admin")
def absences(request):
    rows = reports.absence_ledger(
        threshold=get_setting("alert_threshold"), only_at_threshold=request.GET.get("at_threshold") == "1",
    )
    return paginate_list(request, rows, serializers.ledger_row)


@endpoint("GET", role="admin")
def alerts(request):
    return paginate(request, AlertSent.objects.select_related("student", "subject"), ("created_at", "id"), serializers.alert)


@endpoint("GET", role="admin")
def hours(request):
    granularity = request.GET.get("granularity", "total")
    if granularity not in HOUR_GRANULARITIES:
        raise ApiError(400, "bad_request", "Période inconnue.")
    return paginate_list(request, reports.teacher_hours(granularity=granularity), serializers.hour_row)


@endpoint("GET", role="admin")
def scans(request):
    qs = Scan.objects.select_related("reader", "user")
    if request.GET.get("refused") == "1":
        qs = qs.filter(ok=False)
    return paginate(request, qs, ("at", "id"), serializers.scan)
