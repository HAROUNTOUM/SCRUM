"""One-click demo sign-in, for a showcase server that only holds simulated data (DJANGO_DEMO_ACCESS=1)."""
from __future__ import annotations

from django.conf import settings
from django.contrib.auth import login
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect
from django.views.decorators.http import require_POST

from .models import User

# role -> (username created by seed_demo, what the visitor will see)
DEMO_ACCOUNTS = {
    User.Role.ADMIN.value: ("demo_admin", "Tableau de bord, séances, alertes"),
    User.Role.TEACHER.value: ("prof1", "Séances du jour et présences"),
    User.Role.STUDENT.value: ("etu1", "Assiduité et justificatifs"),
}


def demo_roles() -> list[dict[str, str]]:
    """Buttons for the sign-in page (empty when demo access is off)."""
    if not settings.DEMO_ACCESS:
        return []
    return [
        {"role": role, "label": User.Role(role).label, "hint": hint}
        for role, (_, hint) in DEMO_ACCOUNTS.items()
    ]


@require_POST
def demo_login(request: HttpRequest, role: str) -> HttpResponse:
    """Open a session on the demo account of a role. Superusers can never be reached this way."""
    if not settings.DEMO_ACCESS or role not in DEMO_ACCOUNTS:
        raise Http404
    username, _ = DEMO_ACCOUNTS[role]
    user = User.objects.filter(username=username, role=role, is_active=True, is_superuser=False, is_staff=False).first()
    if user is None:
        raise Http404
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    return redirect("home")
