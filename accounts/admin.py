from django.contrib import admin
from django.contrib.auth.models import Group as PermissionGroup
from django.contrib.auth.admin import UserAdmin

from .models import Card, User


@admin.register(User)
class AppUserAdmin(UserAdmin):
    list_display = ("username", "first_name", "last_name", "email", "role", "is_active")
    list_filter = ("role", "is_active")
    # Roles decide who sees what: only superusers may create or change accounts (no self-promotion).
    def has_add_permission(self, request) -> bool:
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None) -> bool:
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None) -> bool:
        return request.user.is_superuser

    fieldsets = UserAdmin.fieldsets + (("Rôle", {"fields": ("role",)}),)
    add_fieldsets = UserAdmin.add_fieldsets + (
        ("Profil", {"fields": ("role", "first_name", "last_name", "email")}),
    )


@admin.register(Card)
class CardAdmin(admin.ModelAdmin):
    list_display = ("uid", "user", "active", "created_at")
    list_filter = ("active",)
    search_fields = ("uid", "user__username", "user__last_name")


# Django's permission groups are unused (roles live on User.role) and clash with class groups in the menu.
admin.site.unregister(PermissionGroup)
