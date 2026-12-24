from django.urls import path

from .views import admin, common, student, teacher

app_name = "mobile_api"

urlpatterns = [
    path("config/", common.config, name="config"),
    path("auth/nonce/", common.auth_nonce, name="auth_nonce"),
    path("auth/google/", common.auth_google, name="auth_google"),
    path("auth/demo/", common.auth_demo, name="auth_demo"),
    path("auth/logout/", common.auth_logout, name="auth_logout"),
    path("me/", common.me, name="me"),
    path("notifications/", common.notifications, name="notifications"),
    path("notifications/read-all/", common.notifications_read_all, name="notifications_read_all"),
    path("notifications/<int:pk>/read/", common.notification_read, name="notification_read"),
    path("justifications/<int:pk>/document/", common.document, name="document"),
    path("student/summary/", student.summary, name="student_summary"),
    path("student/absences/", student.absences, name="student_absences"),
    path("student/justifications/", student.justifications, name="student_justifications"),
    path("teacher/sessions/", teacher.sessions, name="teacher_sessions"),
    path("teacher/sessions/<int:pk>/", teacher.session_detail, name="teacher_session"),
    path("teacher/sessions/<int:pk>/close/", teacher.session_close, name="teacher_close"),
    path("admin/dashboard/", admin.dashboard, name="admin_dashboard"),
    path("admin/sessions/", admin.sessions, name="admin_sessions"),
    path("admin/sessions/<int:pk>/", admin.session_detail, name="admin_session"),
    path("admin/sessions/<int:pk>/cancel/", admin.session_cancel, name="admin_cancel"),
    path("admin/sessions/<int:pk>/makeup/", admin.session_makeup, name="admin_makeup"),
    path("admin/sessions/<int:pk>/corrections/", admin.session_correction, name="admin_correction"),
    path("admin/justifications/", admin.justifications, name="admin_justifications"),
    path("admin/justifications/<int:pk>/", admin.justification_detail, name="admin_justification"),
    path("admin/justifications/<int:pk>/decision/", admin.justification_decision, name="admin_decision"),
    path("admin/absences/", admin.absences, name="admin_absences"),
    path("admin/alerts/", admin.alerts, name="admin_alerts"),
    path("admin/hours/", admin.hours, name="admin_hours"),
    path("admin/scans/", admin.scans, name="admin_scans"),
]
