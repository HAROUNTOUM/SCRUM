from django.contrib import messages
from django.core.paginator import Paginator
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from academics.importer import import_students
from accounts.permissions import admin_required
from django.utils import timezone
from core.templatetags.registre import hours as hours_label
from attendance.models import AlertSent, Scan
from attendance.scanning import process_scan
from core.models import AuditLog
from core.services import DEFAULT_SETTINGS, get_setting, set_setting

from . import exports, services
from .forms import HoursFilterForm, ImportForm, LedgerFilterForm, SettingsForm, SimulatorForm


@admin_required
def dashboard(request: HttpRequest) -> HttpResponse:
    return render(request, "manage/dashboard.html", {"nav": "dashboard", "d": services.dashboard(), "threshold": get_setting("alert_threshold")})


def _hours(request: HttpRequest):
    form = HoursFilterForm(request.GET or None)
    return form, services.teacher_hours(**form.filters())


@admin_required
def hours(request: HttpRequest) -> HttpResponse:
    form, rows = _hours(request)
    return render(request, "manage/hours.html", {
        "nav": "hours", "form": form, "rows": rows, "query": request.GET.urlencode(),
        "total_done": round(sum(r.done_hours for r in rows), 2), "total_planned": round(sum(r.planned_hours for r in rows), 2),
        "total_upcoming": round(sum(r.upcoming_hours for r in rows), 2),
    })


_HOURS_HEADERS = ["Enseignant", "Période", "Séances réalisées", "Heures prévues (à ce jour)", "Heures effectuées", "Écart", "Heures à venir"]


def _hours_table(rows):
    return [[r.teacher.display_name, r.period, r.sessions_done, r.planned_hours, r.done_hours, r.gap, r.upcoming_hours] for r in rows]


@admin_required
def hours_xlsx(request: HttpRequest) -> HttpResponse:
    _, rows = _hours(request)
    return exports.xlsx_response("volume-horaire", "Volume horaire", _HOURS_HEADERS, _hours_table(rows))


@admin_required
def hours_pdf(request: HttpRequest) -> HttpResponse:
    form, rows = _hours(request)
    table = [[r.teacher.display_name, r.period, r.sessions_done, hours_label(r.planned_hours), hours_label(r.done_hours),
              hours_label(r.gap), hours_label(r.upcoming_hours)] for r in rows]
    return exports.pdf_response("volume-horaire", "Volume horaire des enseignants", _HOURS_HEADERS, table, subtitle=_filters_caption(form))


def _filters_caption(form) -> str:
    """Human summary of the active filters, printed under the PDF title."""
    parts = []
    if form.is_bound and form.is_valid():
        d = form.cleaned_data
        for key, label in (("teacher", "Enseignant"), ("subject", "Matière"), ("promo", "Promo"), ("group", "Groupe")):
            if d.get(key):
                parts.append(f"{label} : {d[key]}")
        if d.get("date_from") or d.get("date_to"):
            start = d["date_from"].strftime("%d/%m/%Y") if d.get("date_from") else "…"
            end = d["date_to"].strftime("%d/%m/%Y") if d.get("date_to") else "…"
            parts.append(f"Période : {start} → {end}")
    parts.append(f"Édité le {timezone.localtime():%d/%m/%Y à %H:%M}")
    return " · ".join(parts)


def _ledger(request: HttpRequest):
    form = LedgerFilterForm(request.GET or None)
    kwargs = {}
    if form.is_valid():
        kwargs = {
            "group": form.cleaned_data["group"], "promo": form.cleaned_data["promo"], "subject": form.cleaned_data["subject"],
            "only_at_threshold": form.cleaned_data["only_at_threshold"],
        }
    return form, services.absence_ledger(threshold=get_setting("alert_threshold"), **kwargs)


@admin_required
def absences(request: HttpRequest) -> HttpResponse:
    form, rows = _ledger(request)
    page = Paginator(rows, 50).get_page(request.GET.get("page"))
    query = request.GET.copy()
    query.pop("page", None)
    return render(request, "manage/absences.html", {"nav": "absences", "form": form, "page": page, "query": query.urlencode()})


@admin_required
def absences_xlsx(request: HttpRequest) -> HttpResponse:
    _, rows = _ledger(request)
    headers = ["Matricule", "Étudiant", "Groupe", "Matière", "Séances tenues", "Présences", "Non justifiées", "Justifiées", "Total absences"]
    table = [
        [r.student.student.matricule, r.student.display_name, r.group, r.subject.name, r.held, r.present, r.unjustified, r.justified, r.absences]
        for r in rows
    ]
    return exports.xlsx_response("absences", "Absences", headers, table)


@admin_required
def alerts(request: HttpRequest) -> HttpResponse:
    items = AlertSent.objects.select_related("student__student__group", "subject").order_by("-created_at")
    return render(request, "manage/alerts.html", {"nav": "alerts", "items": items, "threshold": get_setting("alert_threshold")})


@admin_required
def scans(request: HttpRequest) -> HttpResponse:
    qs = Scan.objects.select_related("reader", "user", "session__slot__subject")
    if request.GET.get("refus") == "1":
        qs = qs.filter(ok=False)
    page = Paginator(qs, 50).get_page(request.GET.get("page"))
    return render(request, "manage/scans.html", {"nav": "scans", "page": page, "only_refused": request.GET.get("refus") == "1"})


@admin_required
def tools(request: HttpRequest) -> HttpResponse:
    return render(request, "manage/tools.html", {
        "nav": "tools", "import_form": ImportForm(),
        "history": AuditLog.objects.select_related("actor")[:15],
    })


@admin_required
@require_POST
def import_csv(request: HttpRequest) -> HttpResponse:
    form = ImportForm(request.POST, request.FILES)
    if not form.is_valid():
        messages.error(request, " ".join(e for errs in form.errors.values() for e in errs))
        return redirect("admin_tools")
    report = import_students(form.cleaned_data["file"])
    messages.success(request, f"Import terminé : {report.created} créé(s), {report.updated} mis à jour.")
    for err in report.errors[:10]:
        messages.warning(request, err)
    return redirect("admin_tools")


@admin_required
def simulator(request: HttpRequest) -> HttpResponse:
    """Virtual reader for demos: runs exactly the same engine as the real endpoint."""
    form = SimulatorForm(request.POST or None)
    result = None
    if request.method == "POST" and form.is_valid():
        reader = form.cleaned_data["reader"]
        result = process_scan(reader.token, form.cleaned_data["uid"])
        form = SimulatorForm(initial={"reader": reader})  # ready for the next card, like a real reader
    return render(request, "manage/simulator.html", {"nav": "tools", "form": form, "result": result})
