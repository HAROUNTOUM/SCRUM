from django.conf import settings
from django.http import HttpRequest


def shell(request: HttpRequest) -> dict:
    """Unread notification count and institution name for the page header."""
    from .models import SiteConfig

    context = {
        "institution": SiteConfig.load(),
        "institution_short": getattr(settings, "INSTITUTION_SHORT_NAME", "ESTIN"),
    }
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        context["unread_count"] = user.notifications.filter(read=False).count()
    else:
        context["unread_count"] = 0
    return context
