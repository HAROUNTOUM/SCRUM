from django import forms

from academics.models import Group, Promo, Session, Slot
from accounts.models import User

from .models import Attendance


class SessionFilterForm(forms.Form):
    date_from = forms.DateField(required=False, label="Du", widget=forms.DateInput(attrs={"type": "date"}))
    date_to = forms.DateField(required=False, label="Au", widget=forms.DateInput(attrs={"type": "date"}))
    promo = forms.ModelChoiceField(Promo.objects.all(), required=False, label="Promo", empty_label="Toutes")
    group = forms.ModelChoiceField(Group.objects.select_related("promo", "section"), required=False, label="Groupe", empty_label="Tous")
    teacher = forms.ModelChoiceField(User.objects.filter(role="teacher"), required=False, label="Enseignant", empty_label="Tous")
    status = forms.ChoiceField(choices=[("", "Tous")] + list(Session.Status.choices), required=False, label="Statut")


class GenerateForm(forms.Form):
    date_from = forms.DateField(label="Du", widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    date_to = forms.DateField(label="Au", widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))

    def clean(self):
        data = super().clean()
        start, end = data.get("date_from"), data.get("date_to")
        if start and end and end < start:
            raise forms.ValidationError("La date de fin précède la date de début.")
        if start and end and (end - start).days > 400:
            raise forms.ValidationError("La période ne peut pas dépasser 400 jours.")
        return data


class MakeupForm(forms.Form):
    date = forms.DateField(label="Date", widget=forms.DateInput(attrs={"type": "date"}))
    start = forms.TimeField(label="Début", widget=forms.TimeInput(attrs={"type": "time"}))
    end = forms.TimeField(label="Fin", widget=forms.TimeInput(attrs={"type": "time"}))


class CorrectionForm(forms.Form):
    student = forms.ModelChoiceField(User.objects.filter(role="student"))
    status = forms.ChoiceField(choices=Attendance.Status.choices)
    reason = forms.CharField(max_length=500, label="Motif")
