from django.urls import path

from . import admin_views as v

urlpatterns = [
    path("", v.sessions_list, name="sessions_list"),
    path("generer/", v.session_generate, name="session_generate"),
    path("<int:pk>/", v.session_detail, name="session_detail"),
    path("<int:pk>/annuler/", v.session_cancel, name="session_cancel"),
    path("<int:pk>/rattrapage/", v.session_makeup, name="session_makeup"),
    path("<int:pk>/corriger/", v.attendance_correct, name="attendance_correct"),
]
