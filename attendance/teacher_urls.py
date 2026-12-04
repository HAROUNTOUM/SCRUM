from django.urls import path

from . import teacher_views as v

urlpatterns = [
    path("", v.today, name="teacher_today"),
    path("seance/<int:pk>/", v.session_detail, name="teacher_session"),
    path("seance/<int:pk>/cloturer/", v.session_close, name="teacher_close"),
]
