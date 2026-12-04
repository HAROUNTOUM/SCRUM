from django.http import HttpRequest


def shell(request: HttpRequest) -> dict:
    """Unread notification count and institution name for the page header."""
    from .models import SiteConfig

    context = {"institution": SiteConfig.load()}
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        context["unread_count"] = user.notifications.filter(read=False).count()
    else:
        context["unread_count"] = 0
    return context
