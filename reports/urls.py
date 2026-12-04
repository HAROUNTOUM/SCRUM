from django.urls import path

from . import views as v

urlpatterns = [
    path("", v.dashboard, name="admin_dashboard"),
    path("volume-horaire/", v.hours, name="admin_hours"),
    path("volume-horaire.xlsx", v.hours_xlsx, name="admin_hours_xlsx"),
    path("volume-horaire.pdf", v.hours_pdf, name="admin_hours_pdf"),
    path("absences/", v.absences, name="admin_absences"),
    path("absences.xlsx", v.absences_xlsx, name="admin_absences_xlsx"),
    path("alertes/", v.alerts, name="admin_alerts"),
    path("pointages/", v.scans, name="admin_scans"),
    path("outils/", v.tools, name="admin_tools"),
    path("outils/import/", v.import_csv, name="admin_import"),
    path("outils/simulateur/", v.simulator, name="admin_simulator"),
]
