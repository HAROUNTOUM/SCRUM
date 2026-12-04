from django.contrib import admin

from .models import Justification


@admin.register(Justification)
class JustificationAdmin(admin.ModelAdmin):
    list_display = ("id", "student", "status", "created_at", "decided_by")
    list_filter = ("status",)
