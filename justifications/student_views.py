from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render

from accounts.permissions import student_required
from attendance.models import Attendance
from attendance.stats import student_stats

from core.services import get_setting

from .forms import JustificationForm
from .services import eligible_absences
from .models import Justification


@student_required
def dashboard(request: HttpRequest) -> HttpResponse:
    stats = sorted(student_stats(request.user), key=lambda s: -s.absences)
    absences = (
        Attendance.objects.filter(student=request.user, status__in=[Attendance.Status.ABSENT, Attendance.Status.JUSTIFIED])
        .select_related("session", "session__slot__subject").order_by("-session__date")[:5]
    )
    return render(request, "student/dashboard.html", {
        "nav": "student", "stats": stats, "recent": absences,
        "alerts": [s for s in stats if s.at_threshold],
    })


@student_required
def absences(request: HttpRequest) -> HttpResponse:
    rows = (
        Attendance.objects.filter(student=request.user, status__in=[Attendance.Status.ABSENT, Attendance.Status.JUSTIFIED])
        .select_related("session", "session__slot__subject")
        .prefetch_related("justifications").order_by("-session__date", "-session__start_time")
    )
    subject = request.GET.get("matiere", "")
    if subject.isdigit():
        rows = rows.filter(session__slot__subject_id=int(subject))
    subjects = {a.session.slot.subject for a in Attendance.objects.filter(student=request.user, status__in=["absent", "justified"]).select_related("session__slot__subject")}
    return render(request, "student/absences.html", {
        "nav": "absences", "rows": rows, "eligible_ids": set(eligible_absences(request.user).values_list("pk", flat=True)),
        "deadline_days": get_setting("justification_days"), "subjects": sorted(subjects, key=lambda s: s.name), "selected": subject,
    })


@student_required
def justification_new(request: HttpRequest) -> HttpResponse:
    form = JustificationForm(request.user, request.POST or None, request.FILES or None, initial={
        "absences": request.GET.getlist("absence"),
    })
    if request.method == "POST" and form.is_valid():
        if form.save() is not None:
            messages.success(request, "Votre justification a été envoyée à l'administration.")
            return redirect("justification_list")
    return render(request, "student/justification_form.html", {"nav": "justifs", "form": form, "deadline_days": get_setting("justification_days")})


@student_required
def justification_list(request: HttpRequest) -> HttpResponse:
    items = Justification.objects.filter(student=request.user).prefetch_related("absences__session__slot__subject")
    return render(request, "student/justification_list.html", {"nav": "justifs", "items": items})
