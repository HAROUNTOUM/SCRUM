from django import forms

from attendance.models import Attendance

from .services import JustificationError, eligible_absences, submit


class AbsenceChoiceField(forms.ModelMultipleChoiceField):
    def label_from_instance(self, obj: Attendance) -> str:
        s = obj.session
        return f"{s.date:%d/%m/%Y} {s.start_time:%H:%M} — {s.slot.subject.name}"


class JustificationForm(forms.Form):
    absences = AbsenceChoiceField(queryset=Attendance.objects.none(), widget=forms.CheckboxSelectMultiple, label="Absences concernées")
    reason = forms.CharField(label="Motif", widget=forms.Textarea, max_length=2000)
    document = forms.FileField(
        label="Document justificatif (PDF, JPG ou PNG, 5 Mo max)", required=False,
        widget=forms.ClearableFileInput(attrs={"accept": ".pdf,.jpg,.jpeg,.png"}),
    )

    def __init__(self, student, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.student = student
        self.fields["absences"].queryset = (
            eligible_absences(student).select_related("session", "session__slot__subject")
            .order_by("-session__date", "-session__start_time")
        )

    def save(self):
        """Delegates every rule to the service; rule violations become form errors."""
        try:
            return submit(
                self.student,
                [a.pk for a in self.cleaned_data["absences"]],
                self.cleaned_data["reason"],
                self.cleaned_data.get("document"),
            )
        except JustificationError as exc:
            self.add_error(None, str(exc))
            return None


class DecisionForm(forms.Form):
    decision = forms.ChoiceField(choices=[("accept", "Accepter"), ("refuse", "Refuser")], widget=forms.RadioSelect)
    observation = forms.CharField(label="Observation", widget=forms.Textarea(attrs={"rows": 3}), required=False, max_length=2000)
