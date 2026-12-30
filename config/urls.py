from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path
from django.views.generic import RedirectView

from accounts.demo import demo_login
from accounts.views import SuperuserLoginView, ThrottledLoginView
from core.views import home
from donnees import views as donnees_views

admin.site.site_header = "Registre — données de l'établissement"
admin.site.site_title = "Registre"
admin.site.index_title = "Données"
admin.site.site_url = "/"

urlpatterns = [
    path("admin/login/", SuperuserLoginView.as_view(), name="admin_password_login"),
    path("admin/", admin.site.urls),
    path("", home, name="home"),
    path("connexion/", ThrottledLoginView.as_view(), name="login"),
    path("demo/<str:role>/", demo_login, name="demo_login"),
    path("deconnexion/", auth_views.LogoutView.as_view(), name="logout"),
    # allauth's own account pages are not used: send them to our sign-in page.
    path("accounts/login/", RedirectView.as_view(pattern_name="login", query_string=True)),
    path("accounts/signup/", RedirectView.as_view(pattern_name="login")),
    path("accounts/", include("allauth.urls")),
    path("gestion/donnees/", include("donnees.urls")),
    path("gestion/parametres/", donnees_views.parametres, name="parametres"),
    path("api/", include("attendance.api_urls")),
    path("api/v1/", include("mobile_api.urls")),
    path("etudiant/", include("justifications.student_urls")),
    path("enseignant/", include("attendance.teacher_urls")),
    path("gestion/", include("reports.urls")),
    path("gestion/seances/", include("attendance.admin_urls")),
    path("gestion/justificatifs/", include("justifications.admin_urls")),
    path("notifications/", include("core.urls")),
]

