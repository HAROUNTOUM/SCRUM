import datetime as dt

from django.contrib import messages
from django.core.paginator import Paginator
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from academics.models import Session
from academics.services import generate_sessions
from accounts.permissions import admin_required

from .admin_forms import CorrectionForm, GenerateForm, MakeupForm, SessionFilterForm
from .lifecycle import LifecycleError, cancel_session, correct_attendance, create_makeup
from .roster import build_roster


def _semester_bounds() -> dict:
    """Suggest the current semester (from Paramètres) as the generation range."""
    from django.utils import timezone

    from core.models import SiteConfig

    c = SiteConfig.load()
    today = timezone.localdate()
    if c.s1_start and c.s2_start and today < c.s2_start:
        return {"date_from": max(c.s1_start, today), "date_to": c.s2_start - dt.timedelta(days=1)}
    if c.s2_start and c.year_end:
        return {"date_from": max(c.s2_start, today), "date_to": c.year_end}
    return {}


@admin_required
def sessions_list(request: HttpRequest) -> HttpResponse:
    form = SessionFilterForm(request.GET or None)
    qs = Session.objects.select_related("slot__subject", "slot__group__promo", "slot__group__section", "slot__teacher", "slot__room").order_by("-date", "-start_time")
    if form.is_valid():
        d = form.cleaned_data
        if d["date_from"]:
            qs = qs.filter(date__gte=d["date_from"])
        if d["date_to"]:
            qs = qs.filter(date__lte=d["date_to"])
        if d["promo"]:
            qs = qs.filter(slot__group__promo=d["promo"])
        if d["group"]:
            qs = qs.filter(slot__group=d["group"])
        if d["teacher"]:
            qs = qs.filter(slot__teacher=d["teacher"])
        if d["status"]:
            qs = qs.filter(status=d["status"])
    page = Paginator(qs, 40).get_page(request.GET.get("page"))
    query = request.GET.copy()
    query.pop("page", None)
    return render(request, "manage/sessions_list.html", {
        "nav": "sessions", "form": form, "page": page, "generate_form": GenerateForm(initial=_semester_bounds()),
        "query": query.urlencode(),
    })


@admin_required
@require_POST
def session_generate(request: HttpRequest) -> HttpResponse:
    form = GenerateForm(request.POST)
    if form.is_valid():
        n = generate_sessions(form.cleaned_data["date_from"], form.cleaned_data["date_to"])
        messages.success(request, f"{n} séance(s) créée(s) à partir de l'emploi du temps.")
    else:
        messages.error(request, " ".join(e for errs in form.errors.values() for e in errs))
    return redirect("sessions_list")


@admin_required
def session_detail(request: HttpRequest, pk: int) -> HttpResponse:
    session = get_object_or_404(Session.objects.select_related("slot__subject", "slot__group__promo", "slot__group__section", "slot__teacher", "slot__room"), pk=pk)
    return render(request, "manage/session_detail.html", {
        "nav": "sessions", "session": session, "roster": build_roster(session),
        "makeup_form": MakeupForm(), "scans": session.scans.select_related("user")[:50],
        "can_correct": session.status in (Session.Status.OPEN, Session.Status.CLOSED),
        "can_cancel": session.status in (Session.Status.SCHEDULED, Session.Status.OPEN),
    })


@admin_required
@require_POST
def session_cancel(request: HttpRequest, pk: int) -> HttpResponse:
    session = get_object_or_404(Session, pk=pk)
    try:
        cancel_session(session, request.user)
    except LifecycleError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, "Séance annulée ; l'enseignant et le groupe sont prévenus.")
    return redirect("session_detail", pk=pk)


@admin_required
@require_POST
def session_makeup(request: HttpRequest, pk: int) -> HttpResponse:
    session = get_object_or_404(Session.objects.select_related("slot"), pk=pk)
    form = MakeupForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Date ou horaires invalides.")
        return redirect("session_detail", pk=pk)
    d = form.cleaned_data
    try:
        new = create_makeup(session.slot, d["date"], d["start"], d["end"], request.user)
    except LifecycleError as exc:
        messages.error(request, str(exc))
        return redirect("session_detail", pk=pk)
    messages.success(request, "Séance de rattrapage programmée.")
    return redirect("session_detail", pk=new.pk)


@admin_required
@require_POST
def attendance_correct(request: HttpRequest, pk: int) -> HttpResponse:
    session = get_object_or_404(Session, pk=pk)
    form = CorrectionForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Correction invalide : le motif est obligatoire.")
        return redirect("session_detail", pk=pk)
    d = form.cleaned_data
    try:
        correct_attendance(session, d["student"], d["status"], request.user, d["reason"])
    except LifecycleError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, "Présence corrigée et historisée.")
    return redirect("session_detail", pk=pk)
