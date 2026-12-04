"""Forms for people (students, teachers, administrators) and their RFID card.

Everyone signs in with Google, so the e-mail is the identity: it is required and must belong to
the allowed domain. Accounts get no usable password; a person is deactivated, never deleted,
so their attendance history stays intact.
"""
from __future__ import annotations

from django import forms
from django.conf import settings
from django.db import transaction

from academics.models import Group, StudentProfile
from accounts.models import Card, User, normalize_uid
from core.services import audit


def allowed_domain() -> str:
    return settings.GOOGLE_ALLOWED_DOMAIN.lower()


class PersonForm(forms.ModelForm):
    role: str = ""
    card_uid = forms.CharField(
        label="Carte RFID (UID)", required=False, max_length=32,
        help_text="Saisir un nouvel UID désactive l'ancienne carte.",
    )

    class Meta:
        model = User
        fields = ["last_name", "first_name", "email", "is_active"]
        labels = {"last_name": "Nom", "first_name": "Prénom", "email": "Adresse e-mail Google", "is_active": "Compte actif"}

    def __init__(self, *args, actor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.actor = actor
        self.fields["email"].required = True
        self.fields["last_name"].required = True
        self.fields["first_name"].required = True
        self.fields["email"].help_text = f"Adresse @{allowed_domain()} utilisée pour la connexion Google."
        if self.instance.pk:
            card = self.instance.cards.filter(active=True).first()
            self.fields["card_uid"].initial = card.uid if card else ""

    def clean_email(self) -> str:
        email = self.cleaned_data["email"].strip().lower()
        if not email.endswith("@" + allowed_domain()):
            raise forms.ValidationError(f"L'adresse doit se terminer par @{allowed_domain()}.")
        clash = User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk)
        if clash.exists():
            raise forms.ValidationError("Cette adresse est déjà utilisée par un autre compte.")
        return email

    def clean_card_uid(self) -> str:
        uid = normalize_uid(self.cleaned_data.get("card_uid", ""))
        if uid:
            owner = Card.objects.filter(uid=uid).exclude(user_id=self.instance.pk).select_related("user").first()
            if owner is not None:
                raise forms.ValidationError(f"Cette carte appartient déjà à {owner.user.display_name}.")
        return uid

    def username(self) -> str:
        return self.cleaned_data["email"]

    @transaction.atomic
    def save(self, commit: bool = True) -> User:
        user = super().save(commit=False)
        created = user.pk is None
        user.role = self.role
        if created:
            user.username = self.username()
            user.set_unusable_password()  # Google sign-in only
        user.save()
        self.save_extra(user)
        self._sync_card(user, self.cleaned_data.get("card_uid", ""))
        audit(self.actor, "data_created" if created else "data_updated", f"user:{user.pk}", "", user.display_name)
        return user

    def save_extra(self, user: User) -> None:
        """Hook for role-specific data (student profile)."""

    @staticmethod
    def _sync_card(user: User, uid: str) -> None:
        if not uid:
            return
        user.cards.exclude(uid=uid).update(active=False)  # one active card per person
        Card.objects.update_or_create(uid=uid, defaults={"user": user, "active": True})


class StudentForm(PersonForm):
    role = User.Role.STUDENT
    matricule = forms.CharField(max_length=32)
    group = forms.ModelChoiceField(Group.objects.select_related("promo", "section"), label="Groupe")

    field_order = ["last_name", "first_name", "matricule", "email", "group", "card_uid", "is_active"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        profile = getattr(self.instance, "student", None) if self.instance.pk else None
        if profile is not None:
            self.fields["matricule"].initial = profile.matricule
            self.fields["group"].initial = profile.group_id

    def clean_matricule(self) -> str:
        matricule = self.cleaned_data["matricule"].strip()
        clash = StudentProfile.objects.filter(matricule=matricule).exclude(user_id=self.instance.pk)
        if clash.exists():
            raise forms.ValidationError("Ce matricule existe déjà.")
        return matricule

    def username(self) -> str:
        return self.cleaned_data["matricule"]

    def save_extra(self, user: User) -> None:
        StudentProfile.objects.update_or_create(
            user=user, defaults={"matricule": self.cleaned_data["matricule"], "group": self.cleaned_data["group"]},
        )


class TeacherForm(PersonForm):
    role = User.Role.TEACHER


class AdminAccountForm(PersonForm):
    role = User.Role.ADMIN
