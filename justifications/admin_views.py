import mimetypes

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from accounts.permissions import admin_required

from .forms import DecisionForm
from .models import Justification
from .services import JustificationError, decide


@admin_required
def queue(request: HttpRequest) -> HttpResponse:
    status = request.GET.get("statut", Justification.Status.PENDING)
    if status not in Justification.Status.values:
        status = Justification.Status.PENDING
    items = (
        Justification.objects.filter(status=status)
        .select_related("student", "student__student__group").prefetch_related("absences__session__slot__subject")
    )
    return render(request, "manage/justif_queue.html", {
        "nav": "justifs", "items": items, "status": status, "statuses": Justification.Status.choices,
    })


@admin_required
def detail(request: HttpRequest, pk: int) -> HttpResponse:
    justification = get_object_or_404(
        Justification.objects.select_related("student", "decided_by").prefetch_related("absences__session__slot__subject"), pk=pk,
    )
    form = DecisionForm(request.POST or None)
    if request.method == "POST" and justification.status == Justification.Status.PENDING and form.is_valid():
        try:
            decide(justification, request.user, form.cleaned_data["decision"] == "accept", form.cleaned_data["observation"])
        except JustificationError as exc:
            form.add_error(None, str(exc))
        else:
            messages.success(request, "Décision enregistrée.")
            return redirect("justif_queue")
    return render(request, "manage/justif_detail.html", {"nav": "justifs", "j": justification, "form": form})


@login_required
def document(request: HttpRequest, pk: int) -> HttpResponse:
    """Uploaded documents are private: only the owner and administrators may read them."""
    justification = get_object_or_404(Justification, pk=pk)
    if not (request.user.is_admin_role or justification.student_id == request.user.pk):
        raise PermissionDenied
    if not justification.document:
        raise Http404
    content_type = mimetypes.guess_type(justification.document.name)[0] or "application/octet-stream"
    response = FileResponse(justification.document.open("rb"), content_type=content_type)
    response["Content-Disposition"] = "inline"
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = "sandbox"
    return response
