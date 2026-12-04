from django.urls import path

from . import student_views as v

urlpatterns = [
    path("", v.dashboard, name="student_dashboard"),
    path("absences/", v.absences, name="student_absences"),
    path("justifier/", v.justification_new, name="justification_new"),
    path("justificatifs/", v.justification_list, name="justification_list"),
]
