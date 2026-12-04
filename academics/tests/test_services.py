import datetime as dt

from django.test import TestCase

from academics.importer import import_students
from academics.models import Session
from academics.services import generate_sessions
from accounts.models import Card, User
from core.testing import MONDAY, make_world


class GenerationTests(TestCase):
    def setUp(self):
        self.w = make_world(n_students=1)

    def test_generates_one_session_per_matching_weekday_and_is_idempotent(self):
        end = MONDAY + dt.timedelta(days=27)  # 4 Mondays; the first already exists
        self.assertEqual(generate_sessions(MONDAY, end), 3)
        self.assertEqual(generate_sessions(MONDAY, end), 0)
        self.assertEqual(Session.objects.count(), 4)

    def test_existing_cancelled_session_is_not_resurrected(self):
        Session.objects.filter(pk=self.w.session.pk).update(status="cancelled")
        generate_sessions(MONDAY, MONDAY)
        self.assertEqual(Session.objects.get().status, "cancelled")

    def test_reversed_range_is_rejected(self):
        with self.assertRaises(ValueError):
            generate_sessions(MONDAY, MONDAY - dt.timedelta(days=1))


class ImportTests(TestCase):
    CSV = (
        "matricule;nom;prenom;email;promo;section;groupe;carte\n"
        "20240001;Benali;Sara;sara@estin.dz;1CS;Section A;G1;ab:12:cd\n"
        "20240002;Khelifi;Omar;;1CS;Section A;G1;\n"
        ";Vide;Ligne;;1CS;;G1;\n"
    )

    def test_import_creates_students_cards_and_reports_bad_rows(self):
        report = import_students(self.CSV)
        self.assertEqual((report.created, report.updated), (2, 0))
        self.assertEqual(len(report.errors), 1)
        self.assertTrue(Card.objects.filter(uid="AB12CD", user__username="20240001").exists())
        group = User.objects.get(username="20240001").student.group
        self.assertEqual((group.promo.name, group.section.name, group.name), ("1CS", "Section A", "G1"))

    def test_reimport_updates_instead_of_duplicating(self):
        import_students(self.CSV)
        report = import_students(self.CSV.replace("Benali", "Benali-Nouveau"))
        self.assertEqual((report.created, report.updated), (0, 2))
        self.assertEqual(User.objects.filter(role="student").count(), 2)
        self.assertEqual(User.objects.get(username="20240001").last_name, "Benali-Nouveau")

    def test_missing_columns_are_reported(self):
        report = import_students("a,b\n1,2\n")
        self.assertIn("Colonnes manquantes", report.errors[0])

    def test_comma_delimiter_is_detected(self):
        report = import_students("matricule,nom,prenom,promo,groupe\n1,A,B,2CP,G9\n")
        self.assertEqual(report.created, 1)


class ImporterEdgeCaseTests(TestCase):
    HEADER = "matricule;nom;prenom;email;promo;groupe;carte\n"

    def test_card_owned_by_someone_else_is_refused_not_stolen(self):
        import_students(self.HEADER + "1;A;A;a@estin.dz;1CS;G1;AA11\n")
        report = import_students(self.HEADER + "2;B;B;b@estin.dz;1CS;G1;AA11\n")
        self.assertEqual(len(report.errors), 1)
        self.assertEqual(Card.objects.get(uid="AA11").user.username, "1")
        self.assertFalse(User.objects.filter(username="2").exists())  # row rolled back

    def test_new_card_deactivates_the_previous_one(self):
        import_students(self.HEADER + "1;A;A;a@estin.dz;1CS;G1;AA11\n")
        import_students(self.HEADER + "1;A;A;a@estin.dz;1CS;G1;BB22\n")
        self.assertFalse(Card.objects.get(uid="AA11").active)
        self.assertTrue(Card.objects.get(uid="BB22").active)

    def test_extra_fields_do_not_crash_the_import(self):
        report = import_students(self.HEADER + "1;A;A;a@estin.dz;1CS;G1;AA11;surplus;encore\n2;B;B;;1CS;G1;\n")
        self.assertEqual(report.created, 2)

    def test_blank_email_does_not_wipe_existing_one(self):
        import_students(self.HEADER + "1;A;A;a@estin.dz;1CS;G1;\n")
        import_students(self.HEADER + "1;A;A;;1CS;G1;\n")
        self.assertEqual(User.objects.get(username="1").email, "a@estin.dz")


class ImporterPromoTests(TestCase):
    HEADER = "matricule;nom;prenom;email;promo;section;groupe;carte\n"

    def test_same_group_name_in_two_promos_are_different_groups(self):
        import_students(self.HEADER + "1;A;A;;1CP;;G1;\n2;B;B;;2CP;;G1;\n")
        g1 = User.objects.get(username="1").student.group
        g2 = User.objects.get(username="2").student.group
        self.assertNotEqual(g1.pk, g2.pk)
        self.assertIsNone(g1.section)

    def test_foreign_email_domain_is_refused(self):
        report = import_students(self.HEADER + "1;A;A;someone@gmail.com;1CP;;G1;\n")
        self.assertEqual(report.created, 0)
        self.assertIn("@estin.dz", report.errors[0])

    def test_missing_promo_column_is_reported(self):
        report = import_students("matricule;nom;prenom;groupe\n1;A;B;G1\n")
        self.assertIn("promo", report.errors[0])
