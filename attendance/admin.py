from django.contrib import admin

from .models import AlertSent, Attendance, Scan


@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ("session", "student", "status", "late", "manual")
    list_filter = ("status", "late", "manual")
    search_fields = ("student__last_name", "student__username")


@admin.register(Scan)
class ScanAdmin(admin.ModelAdmin):
    list_display = ("at", "card_uid", "reader", "user", "code", "ok")
    list_filter = ("ok", "code")
    search_fields = ("card_uid",)


@admin.register(AlertSent)
class AlertSentAdmin(admin.ModelAdmin):
    list_display = ("student", "subject", "absences", "created_at")
