from django.contrib import admin

from .models import Group, Reader, Room, Session, Slot, StudentProfile, Subject, _new_token


@admin.register(Group)
class GroupAdmin(admin.ModelAdmin):
    search_fields = ("name",)


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = ("matricule", "user", "group")
    list_filter = ("group",)
    search_fields = ("matricule", "user__last_name", "user__first_name")
    autocomplete_fields = ("user",)


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ("code", "name")
    search_fields = ("code", "name")


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    search_fields = ("name",)


@admin.register(Reader)
class ReaderAdmin(admin.ModelAdmin):
    list_display = ("name", "room", "active")
    readonly_fields = ("token",)
    actions = ["rotate_token"]

    @admin.action(description="Régénérer le jeton des lecteurs sélectionnés")
    def rotate_token(self, request, queryset):
        for reader in queryset:
            reader.token = _new_token()
            reader.save(update_fields=["token"])
        self.message_user(request, f"{queryset.count()} jeton(s) régénéré(s) : mettez à jour les lecteurs.")


@admin.register(Slot)
class SlotAdmin(admin.ModelAdmin):
    list_display = ("group", "subject", "teacher", "room", "weekday", "start_time", "end_time")
    list_filter = ("group", "subject", "weekday")


@admin.register(Session)
class SessionAdmin(admin.ModelAdmin):
    list_display = ("slot", "date", "start_time", "end_time", "status", "is_makeup")
    list_filter = ("status", "date")
