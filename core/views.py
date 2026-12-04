from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .models import Notification


@login_required
def home(request: HttpRequest) -> HttpResponse:
    """Send each role to its own space."""
    user = request.user
    if user.is_admin_role:
        return redirect("admin_dashboard")
    if user.is_teacher:
        return redirect("teacher_today")
    if user.is_student:
        return redirect("student_dashboard")
    return render(request, "core/no_role.html", status=403)


@login_required
def notifications(request: HttpRequest) -> HttpResponse:
    items = request.user.notifications.all()[:100]
    return render(request, "core/notifications.html", {"items": items})


@login_required
@require_POST
def notification_read(request: HttpRequest, pk: int) -> HttpResponse:
    item = get_object_or_404(Notification, pk=pk, user=request.user)
    item.read = True
    item.save(update_fields=["read"])
    return redirect("notifications")


@login_required
@require_POST
def notifications_read_all(request: HttpRequest) -> HttpResponse:
    request.user.notifications.filter(read=False).update(read=True)
    return redirect("notifications")
