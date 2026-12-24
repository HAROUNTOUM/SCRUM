from django.conf import settings
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth import views as auth_views
from django.core.exceptions import ValidationError
from django.http import HttpRequest, HttpResponse

from . import throttle
from .demo import demo_roles
from .google import login_error_message


def _client_ip(request: HttpRequest) -> str:
    return request.META.get("REMOTE_ADDR", "")


class _ThrottleMixin:
    """Blocks brute force: 5 failures per (username, IP) per 15 minutes."""

    scope = "login"

    def post(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        self._parts = (request.POST.get("username", ""), _client_ip(request))
        if throttle.is_blocked(self.scope, *self._parts):
            form = self.get_form()
            form.is_valid()  # populate errors without authenticating
            form.add_error(None, "Trop de tentatives échouées. Réessayez dans 15 minutes.")
            return self.render_to_response(self.get_context_data(form=form))
        return super().post(request, *args, **kwargs)

    def form_invalid(self, form):
        throttle.record(self.scope, *self._parts)
        return super().form_invalid(form)

    def form_valid(self, form):
        throttle.reset(self.scope, *self._parts)
        return super().form_valid(form)


class ThrottledLoginView(_ThrottleMixin, auth_views.LoginView):
    """Sign-in page: the Google button, plus a password form only when explicitly enabled (development)."""

    template_name = "registration/login.html"
    redirect_authenticated_user = True

    def post(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        if not settings.PASSWORD_LOGIN_ENABLED:
            return self.get(request, *args, **kwargs)  # password sign-in is switched off
        return super().post(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update({
            "google_ready": bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET),
            "google_domain": settings.GOOGLE_ALLOWED_DOMAIN,
            "demo_roles": demo_roles(),
            "password_login": settings.PASSWORD_LOGIN_ENABLED,
            "login_error": login_error_message(self.request.GET.get("erreur", "")),
        })
        return context


class SuperuserAuthenticationForm(AdminAuthenticationForm):
    def confirm_login_allowed(self, user) -> None:
        super().confirm_login_allowed(user)
        if not user.is_superuser:
            raise ValidationError("Accès réservé au super-administrateur. Utilisez la connexion Google.", code="invalid_login")


class SuperuserLoginView(_ThrottleMixin, auth_views.LoginView):
    """Rescue access to /admin/: password sign-in for the superuser only, throttled."""

    scope = "admin-login"
    template_name = "admin/login.html"
    authentication_form = SuperuserAuthenticationForm

    def get_context_data(self, **kwargs):
        from django.contrib import admin

        context = super().get_context_data(**kwargs)
        context.update(admin.site.each_context(self.request))
        context.setdefault("next", self.request.GET.get("next", "/admin/"))
        return context
