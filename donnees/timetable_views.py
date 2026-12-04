"""Timetable import page (CSV or JSON, for everything, one promo or one section) and example files."""
from __future__ import annotations

import csv
import io
import json

from django import forms
from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

from academics.models import Promo, Section
from academics.timetable_import import FIELDS, TimetableFormatError, example_rows, import_timetable, parse_file
from accounts.permissions import admin_required
from core.services import audit

MAX_UPLOAD_BYTES = 2 * 1024 * 1024


class TimetableImportForm(forms.Form):
    file = forms.FileField(label="Fichier (.csv ou .json)")
    scope = forms.ChoiceField(
        label="Périmètre", initial="all", widget=forms.RadioSelect,
        choices=[("all", "Tout l'établissement"), ("promo", "Une promo"), ("section", "Une section")],
    )
    promo = forms.ModelChoiceField(Promo.objects.all(), required=False, label="Promo", empty_label="— Choisir —")
    section = forms.ModelChoiceField(Section.objects.select_related("promo"), required=False, label="Section", empty_label="— Choisir —")
    replace = forms.BooleanField(
        required=False, label="Remplacer l'emploi du temps du périmètre",
        help_text="Supprime les créneaux du périmètre absents du fichier (sauf ceux qui ont déjà des séances tenues).",
    )
    dry_run = forms.BooleanField(required=False, initial=True, label="Simuler seulement (rien n'est enregistré)")

    def clean_file(self):
        f = self.cleaned_data["file"]
        if f.size > MAX_UPLOAD_BYTES:
            raise forms.ValidationError("Fichier trop volumineux (2 Mo max).")
        return f

    def clean(self):
        data = super().clean()
        scope = data.get("scope")
        if scope == "promo" and not data.get("promo"):
            self.add_error("promo", "Choisissez la promo à importer.")
        if scope == "section" and not data.get("section"):
            self.add_error("section", "Choisissez la section à importer.")
        return data


@admin_required
def timetable_import(request: HttpRequest) -> HttpResponse:
    form = TimetableImportForm(request.POST or None, request.FILES or None)
    report = None
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        promo = d["promo"] if d["scope"] == "promo" else None
        section = d["section"] if d["scope"] == "section" else None
        try:
            rows = parse_file(d["file"].name, d["file"].read())
        except TimetableFormatError as exc:
            form.add_error("file", str(exc))
        else:
            report = import_timetable(
                rows, promo=promo, section=section, replace=d["replace"], dry_run=d["dry_run"],
                first_line=2 if d["file"].name.lower().endswith(".csv") else 1,
            )
            if report.ok and not report.dry_run:
                target = section or promo or "tout l'établissement"
                audit(request.user, "timetable_imported", f"emploi-du-temps:{target}", "",
                      f"{len(report.created)} créé(s), {len(report.removed)} supprimé(s)")
                messages.success(request, f"Emploi du temps importé : {len(report.created)} créneau(x) créé(s), "
                                          f"{len(report.removed)} supprimé(s). Générez ensuite les séances.")
    return render(request, "donnees/timetable_import.html", {"nav": "data", "form": form, "report": report, "fields": FIELDS})


@admin_required
def timetable_example(request: HttpRequest, fmt: str) -> HttpResponse:
    rows = example_rows()
    if fmt == "json":
        response = HttpResponse(json.dumps({"creneaux": rows}, ensure_ascii=False, indent=2), content_type="application/json; charset=utf-8")
    else:
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=FIELDS, delimiter=";")
        writer.writeheader()
        writer.writerows(rows)
        response = HttpResponse("﻿" + buf.getvalue(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="modele-emploi-du-temps.{fmt}"'
    return response
