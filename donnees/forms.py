"""Model forms for the pedagogical data (promos, sections, groups, subjects, rooms, readers, timetable)."""
from django import forms

from academics.models import Group, Promo, Reader, Room, Section, Slot, Subject
from accounts.models import User
from core.models import SiteConfig

TIME = forms.TimeInput(attrs={"type": "time"}, format="%H:%M")
DATE = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


class PromoForm(forms.ModelForm):
    class Meta:
        model = Promo
        fields = ["name", "order"]
        help_texts = {"order": "Les promos sont listées par ordre croissant (1CP = 1, 2CP = 2…)."}


class SectionForm(forms.ModelForm):
    class Meta:
        model = Section
        fields = ["promo", "name"]


class GroupForm(forms.ModelForm):
    class Meta:
        model = Group
        fields = ["promo", "section", "name"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["section"].queryset = Section.objects.select_related("promo")
        self.fields["section"].empty_label = "— Aucune section —"


class SubjectForm(forms.ModelForm):
    class Meta:
        model = Subject
        fields = ["code", "name"]
        labels = {"code": "Code", "name": "Intitulé"}


class RoomForm(forms.ModelForm):
    class Meta:
        model = Room
        fields = ["name"]
        labels = {"name": "Nom"}


class ReaderForm(forms.ModelForm):
    class Meta:
        model = Reader
        fields = ["name", "room", "active"]
        labels = {"name": "Nom", "room": "Salle", "active": "Actif"}


class SlotForm(forms.ModelForm):
    class Meta:
        model = Slot
        fields = ["group", "subject", "teacher", "room", "weekday", "start_time", "end_time"]
        labels = {
            "group": "Groupe", "subject": "Matière", "teacher": "Enseignant", "room": "Salle",
            "weekday": "Jour", "start_time": "Début", "end_time": "Fin",
        }
        widgets = {"start_time": TIME, "end_time": TIME}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["teacher"].queryset = User.objects.filter(role=User.Role.TEACHER, is_active=True).order_by("last_name")
        self.fields["teacher"].label_from_instance = lambda u: u.display_name
        self.fields["group"].queryset = Group.objects.select_related("promo", "section")


class SiteConfigForm(forms.ModelForm):
    class Meta:
        model = SiteConfig
        fields = ["institution_name", "academic_year", "s1_start", "s2_start", "year_end", "alert_emails"]
        widgets = {"s1_start": DATE, "s2_start": DATE, "year_end": DATE}

    def clean_academic_year(self) -> str:
        value = self.cleaned_data["academic_year"].strip()
        if not value:
            return value
        parts = value.split("/")
        if len(parts) != 2 or not all(p.isdigit() and len(p) == 4 for p in parts) or int(parts[1]) != int(parts[0]) + 1:
            raise forms.ValidationError("Format attendu : AAAA/AAAA avec deux années consécutives (ex. 2026/2027).")
        return value

    def clean(self):
        data = super().clean()
        s1, s2, end = data.get("s1_start"), data.get("s2_start"), data.get("year_end")
        if s1 and s2 and s2 <= s1:
            self.add_error("s2_start", "Le semestre 2 doit commencer après le semestre 1.")
        if s2 and end and end <= s2:
            self.add_error("year_end", "La fin d'année doit suivre le début du semestre 2.")
        return data
