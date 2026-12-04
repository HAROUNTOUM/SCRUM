"""Timetable import from CSV or JSON, for the whole school, one promo or one section.

One row = one weekly slot. Fields (CSV columns or JSON keys):
    promo, section (optional), groupe, jour, debut, fin, matiere, matiere_nom (optional), enseignant, salle
- jour: lundi..dimanche (or the first three letters, or 1..7 with 1 = lundi)
- debut / fin: HH:MM
- matiere: subject code; created with matiere_nom if it does not exist yet
- enseignant: e-mail of an existing teacher account (teachers are never created by an import)
- salle: room name, created if missing; promo, section and groupe are created if missing

The import is all-or-nothing: every row is validated first and nothing is saved if one row fails.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
from dataclasses import dataclass, field

from django.db import transaction

from accounts.models import User

from .models import Group, Promo, Room, Section, Slot, Subject

FIELDS = ["promo", "section", "groupe", "jour", "debut", "fin", "matiere", "matiere_nom", "enseignant", "salle"]
REQUIRED = {"promo", "groupe", "jour", "debut", "fin", "matiere", "enseignant", "salle"}
MAX_ROWS = 5000

DAYS = {"lundi": 0, "mardi": 1, "mercredi": 2, "jeudi": 3, "vendredi": 4, "samedi": 5, "dimanche": 6}
DAY_NAMES = {v: k for k, v in DAYS.items()}


class TimetableFormatError(ValueError):
    """The file itself cannot be read (encoding, JSON syntax, missing columns)."""


@dataclass
class TimetableReport:
    created: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    out_of_scope: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    kept: list[str] = field(default_factory=list)  # replace mode: slots with history are never removed
    errors: list[str] = field(default_factory=list)
    dry_run: bool = False

    @property
    def ok(self) -> bool:
        return not self.errors


@dataclass(frozen=True)
class _Row:
    line: int
    promo: str
    section: str
    group: str
    weekday: int
    start: dt.time
    end: dt.time
    subject_code: str
    subject_name: str
    teacher: User
    room: str

    def label(self) -> str:
        where = " · ".join(p for p in (self.promo, self.section, self.group) if p)
        return f"{where} — {DAY_NAMES[self.weekday]} {self.start:%H:%M}-{self.end:%H:%M} {self.subject_code} ({self.room})"


# ---------------------------------------------------------------- parsing

def parse_file(name: str, data: bytes) -> list[dict[str, str]]:
    """Decode a .csv or .json upload into a list of raw rows (strings)."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise TimetableFormatError("Encodage non reconnu : enregistrez le fichier en UTF-8.") from None
    lower = name.lower()
    if lower.endswith(".json"):
        return parse_json(text)
    if lower.endswith(".csv"):
        return parse_csv(text)
    raise TimetableFormatError("Le fichier doit être au format .csv ou .json.")


def parse_csv(text: str) -> list[dict[str, str]]:
    sample = text[:2048]
    delimiter = ";" if sample.count(";") > sample.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    columns = {(c or "").strip().lower() for c in (reader.fieldnames or [])}
    missing = REQUIRED - columns
    if missing:
        raise TimetableFormatError(f"Colonnes manquantes : {', '.join(sorted(missing))}.")
    return [{k.strip().lower(): (v or "").strip() for k, v in raw.items() if k} for raw in reader]


def parse_json(text: str) -> list[dict[str, str]]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise TimetableFormatError(f"JSON invalide (ligne {exc.lineno}) : {exc.msg}.") from None
    if isinstance(data, dict):
        data = data.get("creneaux")
    if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
        raise TimetableFormatError("Le JSON doit être une liste de créneaux, ou un objet {\"creneaux\": [...]}.")
    return [{str(k).strip().lower(): "" if v is None else str(v).strip() for k, v in item.items()} for item in data]


def _weekday(value: str) -> int | None:
    v = value.strip().lower()
    if v.isdigit() and 1 <= int(v) <= 7:
        return int(v) - 1
    if v in DAYS:
        return DAYS[v]
    matches = [n for name, n in DAYS.items() if name.startswith(v)] if len(v) >= 3 else []
    return matches[0] if len(matches) == 1 else None


def _time(value: str) -> dt.time | None:
    for fmt in ("%H:%M", "%H:%M:%S", "%Hh%M", "%Hh"):
        try:
            return dt.datetime.strptime(value.strip().lower(), fmt).time()
        except ValueError:
            continue
    return None


def _validate(raw_rows: list[dict[str, str]], first_line: int, errors: list[str]) -> list[_Row]:
    teachers = {u.email.lower(): u for u in User.objects.filter(role=User.Role.TEACHER, is_active=True)}
    rows: list[_Row] = []
    for i, raw in enumerate(raw_rows):
        line = first_line + i
        missing = [f for f in sorted(REQUIRED) if not raw.get(f)]
        if missing:
            errors.append(f"Ligne {line} : champ(s) vide(s) : {', '.join(missing)}.")
            continue
        weekday, start, end = _weekday(raw["jour"]), _time(raw["debut"]), _time(raw["fin"])
        teacher = teachers.get(raw["enseignant"].lower())
        problems = []
        if weekday is None:
            problems.append(f"jour « {raw['jour']} » inconnu")
        if start is None or end is None:
            problems.append("heure invalide (format HH:MM)")
        elif end <= start:
            problems.append("la fin doit suivre le début")
        if teacher is None:
            problems.append(f"aucun enseignant actif avec l'adresse {raw['enseignant']}")
        if not Subject.objects.filter(code=raw["matiere"]).exists() and not raw.get("matiere_nom"):
            problems.append(f"matière {raw['matiere']} inconnue (ajoutez matiere_nom pour la créer)")
        if problems:
            errors.append(f"Ligne {line} : {' ; '.join(problems)}.")
            continue
        rows.append(_Row(line, raw["promo"], raw.get("section", ""), raw["groupe"], weekday, start, end,
                         raw["matiere"], raw.get("matiere_nom", ""), teacher, raw["salle"]))
    return rows


# ---------------------------------------------------------------- scope & conflicts

def _in_scope(row: _Row, promo: Promo | None, section: Section | None) -> bool:
    if section is not None:
        return row.promo == section.promo.name and row.section == section.name
    if promo is not None:
        return row.promo == promo.name
    return True


def _scope_slots(promo: Promo | None, section: Section | None):
    qs = Slot.objects.select_related("group__promo", "group__section", "subject", "teacher", "room")
    if section is not None:
        return qs.filter(group__section=section)
    if promo is not None:
        return qs.filter(group__promo=promo)
    return qs


def _key_of_slot(s: Slot) -> tuple:
    return (s.group.promo.name, s.group.section.name if s.group.section_id else "", s.group.name, s.weekday,
            s.start_time, s.end_time, s.subject.code, s.teacher_id, s.room.name)


def _key_of_row(r: _Row) -> tuple:
    return (r.promo, r.section, r.group, r.weekday, r.start, r.end, r.subject_code, r.teacher.pk, r.room)


def _overlap(a_start, a_end, b_start, b_end) -> bool:
    return a_start < b_end and b_start < a_end


def _check_conflicts(rows: list[_Row], existing: list[Slot], errors: list[str]) -> None:
    """Same day, overlapping hours: a group, a teacher or a room cannot be in two places at once."""
    others = [
        (f"créneau existant {s.group} {s.start_time:%H:%M}-{s.end_time:%H:%M}",
         (s.group.promo.name, s.group.name), s.teacher_id, s.room.name, s.weekday, s.start_time, s.end_time)
        for s in existing
    ]
    for r in rows:
        mine = ((r.promo, r.group), r.teacher.pk, r.room, r.weekday, r.start, r.end)
        for label, group, teacher, room, day, start, end in others:
            if day != r.weekday or not _overlap(r.start, r.end, start, end):
                continue
            clash = [what for what, same in (("le groupe", group == mine[0]), ("l'enseignant", teacher == mine[1]), ("la salle", room == mine[2])) if same]
            if clash:
                errors.append(f"Ligne {r.line} : conflit avec {label} ({', '.join(clash)} déjà occupé{'s' if len(clash) > 1 else ''}).")
                break
        others.append((f"la ligne {r.line}", mine[0], mine[1], mine[2], mine[3], mine[4], mine[5]))


# ---------------------------------------------------------------- import

def import_timetable(
    raw_rows: list[dict[str, str]], *, promo: Promo | None = None, section: Section | None = None,
    replace: bool = False, dry_run: bool = False, first_line: int = 2,
) -> TimetableReport:
    """Validate everything, then apply in one transaction (rolled back when dry_run)."""
    report = TimetableReport(dry_run=dry_run)
    if len(raw_rows) > MAX_ROWS:
        report.errors.append(f"Fichier trop long : {MAX_ROWS} créneaux maximum.")
        return report
    if section is not None:
        promo = section.promo
    rows = _validate(raw_rows, first_line, report.errors)

    in_scope = [r for r in rows if _in_scope(r, promo, section)]
    report.out_of_scope = [f"Ligne {r.line} : {r.label()}" for r in rows if not _in_scope(r, promo, section)]
    wanted = {_key_of_row(r) for r in in_scope}
    if len(wanted) != len(in_scope):
        seen: set[tuple] = set()
        for r in in_scope:
            if _key_of_row(r) in seen:
                report.errors.append(f"Ligne {r.line} : créneau en double dans le fichier.")
            seen.add(_key_of_row(r))

    scope_slots = list(_scope_slots(promo, section))
    existing_keys = {_key_of_slot(s): s for s in scope_slots}
    to_remove = [s for k, s in existing_keys.items() if replace and k not in wanted]
    removable = [s for s in to_remove if not s.sessions.exclude(status="scheduled").exists()]
    removable_ids = {s.pk for s in removable}
    new_rows = [r for r in in_scope if _key_of_row(r) not in existing_keys]
    report.unchanged = [f"Ligne {r.line} : {r.label()}" for r in in_scope if _key_of_row(r) in existing_keys]

    # Conflicts are checked against every slot that will still exist after the import.
    remaining = [s for s in Slot.objects.select_related("group__promo", "room") if s.pk not in removable_ids]
    _check_conflicts(new_rows, remaining, report.errors)
    if report.errors:
        return report

    with transaction.atomic():
        for s in to_remove:
            if s.pk in removable_ids:
                report.removed.append(f"{s.group} — {DAY_NAMES[s.weekday]} {s.start_time:%H:%M}-{s.end_time:%H:%M} {s.subject.code}")
                s.sessions.filter(status="scheduled").delete()
                s.delete()
            else:
                report.kept.append(f"{s.group} — {DAY_NAMES[s.weekday]} {s.start_time:%H:%M} {s.subject.code} (séances déjà tenues)")
        for r in new_rows:
            Slot.objects.create(
                group=_group(r), subject=_subject(r), teacher=r.teacher, room=Room.objects.get_or_create(name=r.room)[0],
                weekday=r.weekday, start_time=r.start, end_time=r.end,
            )
            report.created.append(f"Ligne {r.line} : {r.label()}")
        if dry_run:
            transaction.set_rollback(True)
    return report


def _group(r: _Row) -> Group:
    promo, _ = Promo.objects.get_or_create(name=r.promo)
    section = Section.objects.get_or_create(promo=promo, name=r.section)[0] if r.section else None
    group, created = Group.objects.get_or_create(promo=promo, name=r.group, defaults={"section": section})
    if not created and section is not None and group.section_id != section.pk:
        group.section = section
        group.save(update_fields=["section"])
    return group


def _subject(r: _Row) -> Subject:
    subject, _ = Subject.objects.get_or_create(code=r.subject_code, defaults={"name": r.subject_name or r.subject_code})
    return subject


def example_rows() -> list[dict[str, str]]:
    return [
        {"promo": "1CS", "section": "Section A", "groupe": "G1", "jour": "lundi", "debut": "08:00", "fin": "09:30",
         "matiere": "ALG", "matiere_nom": "Algorithmique", "enseignant": "prenom.nom@estin.dz", "salle": "Salle A1"},
        {"promo": "1CS", "section": "", "groupe": "G2", "jour": "mardi", "debut": "10:00", "fin": "11:30",
         "matiere": "BDD", "matiere_nom": "Bases de données", "enseignant": "prenom.nom@estin.dz", "salle": "Salle B2"},
    ]
