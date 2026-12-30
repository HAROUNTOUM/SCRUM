from django.http import JsonResponse

from attendance.models import Attendance
from attendance.stats import student_stats
from core.services import get_setting
from justifications.forms import JustificationForm
from justifications.models import Justification
from justifications.services import eligible_absences

from .. import serializers
from ..http import endpoint, form_error, paginate, validated


def _absences(user):
    return Attendance.objects.filter(
        student=user, status__in=[Attendance.Status.ABSENT, Attendance.Status.JUSTIFIED],
    ).select_related("session__slot__subject")


def _eligible_ids(user) -> set[int]:
    return set(eligible_absences(user).values_list("pk", flat=True))


@endpoint("GET", role="student")
def summary(request):
    eligible = _eligible_ids(request.user)
    recent = _absences(request.user).order_by("-session__date", "-session__start_time")[:5]
    return {
        "threshold": get_setting("alert_threshold"),
        "subjects": [serializers.subject_stats(s) for s in sorted(student_stats(request.user), key=lambda s: -s.absences)],
        "recent_absences": [serializers.absence(a, eligible) for a in recent],
    }


@endpoint("GET", role="student")
def absences(request):
    eligible = _eligible_ids(request.user)
    qs = _absences(request.user)
    if request.GET.get("eligible") == "1":
        qs = qs.filter(pk__in=eligible)
    page = paginate(
        request, qs, ("session__date", "session__start_time", "id"), lambda a: serializers.absence(a, eligible),
    )
    return {**page, "deadline_days": get_setting("justification_days")}


def _justifications(user):
    return Justification.objects.filter(student=user).select_related("student").prefetch_related("absences__session__slot__subject")


@endpoint("GET", "POST", role="student")
def justifications(request):
    if request.method == "GET":
        return paginate(request, _justifications(request.user), ("created_at", "id"), serializers.justification)
    form = JustificationForm(request.user, request.POST, request.FILES)
    validated(form)
    created = form.save()
    if created is None:  # a business rule refused it; the form carries the message
        raise form_error(form)
    return JsonResponse(serializers.justification(_justifications(request.user).get(pk=created.pk)), status=201)
