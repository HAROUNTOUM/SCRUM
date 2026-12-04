from django import forms

from academics.models import Group, Promo, Reader, Subject
from accounts.models import User
from core.services import DEFAULT_SETTINGS

DATE = forms.DateInput(attrs={"type": "date"})


class HoursFilterForm(forms.Form):
    promo = forms.ModelChoiceField(Promo.objects.all(), required=False, label="Promo", empty_label="Toutes")
    teacher = forms.ModelChoiceField(User.objects.filter(role="teacher"), required=False, label="Enseignant", empty_label="Tous")
    subject = forms.ModelChoiceField(Subject.objects.all(), required=False, label="Matière", empty_label="Toutes")
    group = forms.ModelChoiceField(Group.objects.all(), required=False, label="Groupe", empty_label="Tous")
    date_from = forms.DateField(required=False, label="Du", widget=DATE)
    date_to = forms.DateField(required=False, label="Au", widget=DATE)
    granularity = forms.ChoiceField(
        required=False, label="Regrouper par",
        choices=[("total", "Total"), ("week", "Semaine"), ("month", "Mois"), ("semester", "Semestre")],
    )

    def filters(self) -> dict:
        if not self.is_valid():
            return {}
        d = {k: v for k, v in self.cleaned_data.items() if v}
        d["granularity"] = self.cleaned_data.get("granularity") or "total"
        return d


class LedgerFilterForm(forms.Form):
    promo = forms.ModelChoiceField(Promo.objects.all(), required=False, label="Promo", empty_label="Toutes")
    group = forms.ModelChoiceField(Group.objects.all(), required=False, label="Groupe", empty_label="Tous")
    subject = forms.ModelChoiceField(Subject.objects.all(), required=False, label="Matière", empty_label="Toutes")
    only_at_threshold = forms.BooleanField(required=False, label="Seulement les étudiants au seuil")


class SettingsForm(forms.Form):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for key, (default, label) in DEFAULT_SETTINGS.items():
            self.fields[key] = forms.IntegerField(label=label, min_value=1, max_value=365, initial=default)


class ImportForm(forms.Form):
    file = forms.FileField(label="Fichier CSV (matricule, nom, prenom, email, groupe, carte)")

    def clean_file(self):
        f = self.cleaned_data["file"]
        if f.size > 2 * 1024 * 1024:
            raise forms.ValidationError("Fichier trop volumineux (2 Mo max).")
        if not f.name.lower().endswith(".csv"):
            raise forms.ValidationError("Le fichier doit être au format .csv.")
        try:
            return f.read().decode("utf-8-sig")
        except UnicodeDecodeError:
            raise forms.ValidationError("Encodage non reconnu : enregistrez le CSV en UTF-8.") from None


class SimulatorForm(forms.Form):
    reader = forms.ModelChoiceField(Reader.objects.filter(active=True), label="Lecteur (salle)")
    uid = forms.CharField(label="UID de la carte", max_length=64, widget=forms.TextInput(attrs={"autofocus": True, "autocomplete": "off"}))
