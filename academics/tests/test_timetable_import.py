import datetime as dt
import json

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from academics.models import Group, Promo, Section, Session, Slot, Subject
from academics.timetable_import import TimetableFormatError, import_timetable, parse_csv, parse_file, parse_json
from core.testing import make_user

HEADER = "promo;section;groupe;jour;debut;fin;matiere;matiere_nom;enseignant;salle\n"


def csv_rows(*lines: str):
    return parse_csv(HEADER + "\n".join(lines) + "\n")


class TimetableImportTests(TestCase):
    def setUp(self):
        self.t1 = make_user("t1", "teacher", email="t1@estin.dz")
        self.t2 = make_user("t2", "teacher", email="t2@estin.dz")
        Subject.objects.create(code="ALG", name="Algorithmique")

    def test_creates_slots_and_missing_promo_section_group_room_subject(self):
        report = import_timetable(csv_rows(
            "1CS;Section A;G1;lundi;08:00;09:30;ALG;;T1@estin.dz;A1",
            "1CS;;G2;2;10:00;11:30;RES;Réseaux;t2@estin.dz;B2",
        ))
        self.assertTrue(report.ok, report.errors)
        self.assertEqual(len(report.created), 2)
        g1 = Group.objects.get(name="G1")
        self.assertEqual(str(g1), "1CS · Section A · G1")
        slot = Slot.objects.get(group__name="G2")
        self.assertEqual((slot.weekday, slot.start_time, slot.subject.name, slot.teacher), (1, dt.time(10), "Réseaux", self.t2))

    def test_day_and_time_formats(self):
        report = import_timetable(csv_rows(
            "1CS;;G1;Mer;8h;9h30;ALG;;t1@estin.dz;A1",
            "1CS;;G1;7;14:00:00;15:00;ALG;;t1@estin.dz;A1",
        ))
        self.assertTrue(report.ok, report.errors)
        self.assertEqual(sorted(Slot.objects.values_list("weekday", flat=True)), [2, 6])

    def test_any_invalid_row_means_nothing_is_saved(self):
        report = import_timetable(csv_rows(
            "1CS;;G1;lundi;08:00;09:30;ALG;;t1@estin.dz;A1",
            "1CS;;G1;funday;08:00;07:00;XXX;;ghost@estin.dz;A1",
            "1CS;;;lundi;08:00;09:00;ALG;;t1@estin.dz;A1",
        ))
        self.assertFalse(report.ok)
        joined = " ".join(report.errors)
        for expected in ("Ligne 3", "funday", "la fin doit suivre", "ghost@estin.dz", "XXX", "Ligne 4", "groupe"):
            self.assertIn(expected, joined)
        self.assertEqual(Slot.objects.count(), 0)
        self.assertEqual(Promo.objects.count(), 0)

    def test_conflicts_inside_file_and_with_existing(self):
        report = import_timetable(csv_rows(
            "1CS;;G1;lundi;08:00;10:00;ALG;;t1@estin.dz;A1",
            "1CS;;G2;lundi;09:00;11:00;ALG;;t1@estin.dz;B2",  # same teacher, overlapping
            "1CS;;G3;lundi;09:30;10:30;ALG;;t2@estin.dz;A1",  # same room, overlapping
        ))
        self.assertEqual(len(report.errors), 2)
        self.assertIn("l'enseignant", report.errors[0])
        self.assertIn("la salle", report.errors[1])
        self.assertEqual(Slot.objects.count(), 0)
        import_timetable(csv_rows("1CS;;G1;lundi;08:00;10:00;ALG;;t1@estin.dz;A1"))
        clash = import_timetable(csv_rows("1CS;;G1;lundi;09:00;10:00;ALG;;t2@estin.dz;C3"))  # same group
        self.assertIn("créneau existant", clash.errors[0])
        self.assertIn("le groupe", clash.errors[0])

    def test_back_to_back_is_not_a_conflict(self):
        report = import_timetable(csv_rows(
            "1CS;;G1;lundi;08:00;10:00;ALG;;t1@estin.dz;A1",
            "1CS;;G1;lundi;10:00;12:00;ALG;;t1@estin.dz;A1",
        ))
        self.assertTrue(report.ok, report.errors)

    def test_reimport_is_idempotent_and_duplicates_in_file_are_refused(self):
        rows = csv_rows("1CS;;G1;lundi;08:00;10:00;ALG;;t1@estin.dz;A1")
        import_timetable(rows)
        again = import_timetable(rows)
        self.assertEqual((len(again.created), len(again.unchanged)), (0, 1))
        dup = import_timetable(csv_rows("2CP;;G1;mardi;08:00;10:00;ALG;;t1@estin.dz;A1", "2CP;;G1;mardi;08:00;10:00;ALG;;t1@estin.dz;A1"))
        self.assertIn("double", " ".join(dup.errors))

    def test_dry_run_saves_nothing_but_reports(self):
        report = import_timetable(csv_rows("1CS;;G1;lundi;08:00;10:00;ALG;;t1@estin.dz;A1"), dry_run=True)
        self.assertEqual(len(report.created), 1)
        self.assertEqual((Slot.objects.count(), Promo.objects.count()), (0, 0))


class ScopeAndReplaceTests(TestCase):
    def setUp(self):
        self.t1 = make_user("t1", "teacher", email="t1@estin.dz")
        Subject.objects.create(code="ALG", name="Algorithmique")
        import_timetable(csv_rows(
            "1CS;Section A;G1;lundi;08:00;10:00;ALG;;t1@estin.dz;A1",
            "1CS;Section B;G2;mardi;08:00;10:00;ALG;;t1@estin.dz;A1",
            "2CP;;G1;mercredi;08:00;10:00;ALG;;t1@estin.dz;A1",
        ))
        self.cs = Promo.objects.get(name="1CS")
        self.sec_a = Section.objects.get(promo=self.cs, name="Section A")

    def test_promo_scope_ignores_other_promos(self):
        report = import_timetable(csv_rows(
            "1CS;Section A;G1;jeudi;08:00;10:00;ALG;;t1@estin.dz;A1",
            "2CP;;G1;jeudi;10:00;12:00;ALG;;t1@estin.dz;A1",
        ), promo=self.cs)
        self.assertEqual((len(report.created), len(report.out_of_scope)), (1, 1))
        self.assertFalse(Slot.objects.filter(group__promo__name="2CP", weekday=3).exists())

    def test_section_scope(self):
        report = import_timetable(csv_rows(
            "1CS;Section A;G1;jeudi;08:00;10:00;ALG;;t1@estin.dz;A1",
            "1CS;Section B;G2;jeudi;10:00;12:00;ALG;;t1@estin.dz;A1",
        ), section=self.sec_a)
        self.assertEqual((len(report.created), len(report.out_of_scope)), (1, 1))

    def test_replace_only_touches_the_scope(self):
        report = import_timetable(csv_rows("1CS;Section A;G1;vendredi;08:00;10:00;ALG;;t1@estin.dz;A1"),
                                  section=self.sec_a, replace=True)
        self.assertEqual((len(report.created), len(report.removed)), (1, 1))
        self.assertFalse(Slot.objects.filter(group__section=self.sec_a, weekday=0).exists())
        self.assertTrue(Slot.objects.filter(group__section__name="Section B").exists())  # other section untouched
        self.assertTrue(Slot.objects.filter(group__promo__name="2CP").exists())          # other promo untouched

    def test_replace_keeps_slots_with_history_and_drops_planned_sessions(self):
        slot = Slot.objects.get(group__section=self.sec_a)
        Session.objects.create(slot=slot, date=dt.date(2026, 3, 2), start_time=slot.start_time, end_time=slot.end_time, status="closed")
        other = Slot.objects.get(group__section__name="Section B")
        Session.objects.create(slot=other, date=dt.date(2026, 3, 3), start_time=other.start_time, end_time=other.end_time)
        report = import_timetable([], promo=self.cs, replace=True)
        self.assertEqual((len(report.removed), len(report.kept)), (1, 1))
        self.assertTrue(Slot.objects.filter(pk=slot.pk).exists())
        self.assertFalse(Slot.objects.filter(pk=other.pk).exists())


class ParsingTests(TestCase):
    def test_json_list_and_object_forms(self):
        item = {"promo": "1CS", "groupe": "G1", "jour": "lundi", "debut": "08:00", "fin": "10:00",
                "matiere": "ALG", "enseignant": "t@estin.dz", "salle": "A1", "section": None}
        self.assertEqual(parse_json(json.dumps([item]))[0]["section"], "")
        self.assertEqual(len(parse_json(json.dumps({"creneaux": [item, item]}))), 2)

    def test_bad_files_are_explained(self):
        for bad in ("{oops", '{"autre": []}', "[1, 2]"):
            with self.assertRaises(TimetableFormatError):
                parse_json(bad)
        with self.assertRaisesMessage(TimetableFormatError, "Colonnes manquantes"):
            parse_csv("promo;groupe\n1CS;G1\n")
        with self.assertRaisesMessage(TimetableFormatError, ".csv ou .json"):
            parse_file("edt.xlsx", b"x")
        with self.assertRaisesMessage(TimetableFormatError, "UTF-8"):
            parse_file("edt.csv", "é".encode("latin-1"))


class ImportPageTests(TestCase):
    def setUp(self):
        self.admin = make_user("boss", "admin")
        make_user("t1", "teacher", email="t1@estin.dz")
        self.client.force_login(self.admin)
        self.url = reverse("timetable_import")

    def post(self, content: bytes, name="edt.csv", **extra):
        data = {"file": SimpleUploadedFile(name, content), "scope": "all"}
        data.update(extra)
        return self.client.post(self.url, data)

    def test_page_and_example_files(self):
        self.assertEqual(self.client.get(self.url).status_code, 200)
        csv_example = self.client.get(reverse("timetable_example", args=["csv"]))
        self.assertIn(b"promo;section;groupe", csv_example.content)
        json_example = self.client.get(reverse("timetable_example", args=["json"]))
        self.assertIn("creneaux", json_example.json())

    def test_dry_run_then_real_import(self):
        content = (HEADER + "1CS;;G1;lundi;08:00;10:00;ALG;Algo;t1@estin.dz;A1\n").encode()
        preview = self.post(content, dry_run="on")
        self.assertContains(preview, "Simulation")
        self.assertEqual(Slot.objects.count(), 0)
        done = self.post(content)
        self.assertContains(done, "Import effectué")
        self.assertEqual(Slot.objects.count(), 1)

    def test_json_upload_and_scope_validation(self):
        payload = json.dumps([{"promo": "1CS", "groupe": "G1", "jour": "lundi", "debut": "08:00", "fin": "10:00",
                               "matiere": "ALG", "matiere_nom": "Algo", "enseignant": "t1@estin.dz", "salle": "A1"}]).encode()
        self.assertContains(self.post(payload, name="edt.json", scope="promo"), "Choisissez la promo")
        self.assertContains(self.post(payload, name="edt.json"), "Import effectué")

    def test_refused_for_non_admins(self):
        self.client.force_login(make_user("etu", "student"))
        self.assertEqual(self.client.get(self.url).status_code, 403)
