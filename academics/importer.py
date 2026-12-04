"""CSV import of students (and their cards) into groups.

Expected columns: matricule, nom, prenom, email, promo, section, groupe, carte
(email, section and carte are optional). Missing promos, sections and groups are created.
"""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field

from django.conf import settings
from django.db import IntegrityError, transaction

from accounts.models import Card, User, normalize_uid

from .models import Group, Promo, Section, StudentProfile

REQUIRED_COLUMNS = {"matricule", "nom", "prenom", "promo", "groupe"}


@dataclass
class ImportReport:
    created: int = 0
    updated: int = 0
    errors: list[str] = field(default_factory=list)


def import_students(text: str) -> ImportReport:
    """Import students from CSV text. Bad rows are reported, never abort the batch."""
    report = ImportReport()
    sample = text[:2048]
    delimiter = ";" if sample.count(";") > sample.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    columns = {(c or "").strip().lower() for c in (reader.fieldnames or [])}
    missing = REQUIRED_COLUMNS - columns
    if missing:
        report.errors.append(f"Colonnes manquantes : {', '.join(sorted(missing))}")
        return report

    for line_no, raw in enumerate(reader, start=2):
        row = {k.strip().lower(): (v or "").strip() for k, v in raw.items() if k}
        if not row["matricule"] or not row["groupe"] or not row["promo"]:
            report.errors.append(f"Ligne {line_no} : matricule, promo ou groupe vide")
            continue
        email = row.get("email", "").lower()
        domain = settings.GOOGLE_ALLOWED_DOMAIN.lower()
        if email and not email.endswith("@" + domain):
            report.errors.append(f"Ligne {line_no} : l'adresse {email} n'est pas une adresse @{domain}")
            continue
        row["email"] = email
        try:
            with transaction.atomic():
                was_created = _upsert_student(row)
        except IntegrityError as exc:
            report.errors.append(f"Ligne {line_no} : {exc}")
            continue
        if was_created:
            report.created += 1
        else:
            report.updated += 1
    return report


def _upsert_student(row: dict[str, str]) -> bool:
    group = _group_for(row["promo"], row.get("section", ""), row["groupe"])
    profile = StudentProfile.objects.filter(matricule=row["matricule"]).select_related("user").first()
    created = profile is None
    if created:
        user = User.objects.create_user(
            username=row["matricule"], first_name=row["prenom"], last_name=row["nom"],
            email=row.get("email", ""), role=User.Role.STUDENT, password=None,
        )
        profile = StudentProfile.objects.create(user=user, group=group, matricule=row["matricule"])
    else:
        user = profile.user
        user.first_name, user.last_name = row["prenom"], row["nom"]
        user.email = row.get("email") or user.email
        user.save()
        profile.group = group
        profile.save()
    uid = normalize_uid(row.get("carte", ""))
    if uid:
        existing = Card.objects.filter(uid=uid).first()
        if existing is not None and existing.user_id != user.pk:
            raise IntegrityError(f"la carte {uid} appartient déjà à {existing.user.display_name}")
        Card.objects.filter(user=user).exclude(uid=uid).update(active=False)  # one active card per person
        Card.objects.update_or_create(uid=uid, defaults={"user": user, "active": True})
    return created


def _group_for(promo_name: str, section_name: str, group_name: str) -> Group:
    """Find or create promo → (section) → group; the CSV is authoritative for the group's section."""
    promo, _ = Promo.objects.get_or_create(name=promo_name)
    section = Section.objects.get_or_create(promo=promo, name=section_name)[0] if section_name else None
    group, created = Group.objects.get_or_create(promo=promo, name=group_name, defaults={"section": section})
    if not created and section is not None and group.section_id != section.pk:
        group.section = section
        group.save(update_fields=["section"])
    return group
