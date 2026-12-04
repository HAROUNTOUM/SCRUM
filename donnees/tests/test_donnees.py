import datetime as dt

from django.test import TestCase
from django.urls import reverse

from academics.models import Group, Promo, Reader, Section, Slot
from accounts.models import Card, User
from core.models import AuditLog, SiteConfig
from core.services import get_setting
from core.testing import make_user, make_world
from donnees.registry import ENTITIES


class DataAccessTests(TestCase):
    def setUp(self):
        self.w = make_world(n_students=1)

    def test_every_list_and_create_page_renders_for_admin(self):
        self.client.force_login(self.w.admin)
        self.assertEqual(self.client.get(reverse("data_index")).status_code, 200)
        for e in ENTITIES:
            if e.superuser_only:
                continue
            self.assertEqual(self.client.get(reverse("data_list", args=[e.slug])).status_code, 200, e.slug)
            self.assertEqual(self.client.get(reverse("data_create", args=[e.slug])).status_code, 200, e.slug)

    def test_teachers_and_students_are_refused(self):
        for user in (self.w.teacher, self.w.students[0]):
            self.client.force_login(user)
            self.assertEqual(self.client.get(reverse("data_index")).status_code, 403)
            self.assertEqual(self.client.get(reverse("parametres")).status_code, 403)

    def test_admin_accounts_are_superuser_only(self):
        self.client.force_login(self.w.admin)
        self.assertEqual(self.client.get(reverse("data_list", args=["administrateurs"])).status_code, 403)
        self.assertNotContains(self.client.get(reverse("data_index")), "Administrateurs")
        root = User.objects.create_superuser("root", "root@estin.dz", "x-pass-123", role="admin")
        self.client.force_login(root)
        self.assertEqual(self.client.get(reverse("data_list", args=["administrateurs"])).status_code, 200)

    def test_unknown_entity_is_404(self):
        self.client.force_login(self.w.admin)
        self.assertEqual(self.client.get(reverse("data_list", args=["nope"])).status_code, 404)


class HierarchyTests(TestCase):
    def setUp(self):
        self.w = make_world(n_students=1)
        self.client.force_login(self.w.admin)

    def test_create_promo_section_group_chain(self):
        self.client.post(reverse("data_create", args=["promos"]), {"name": "2CP", "order": 2})
        promo = Promo.objects.get(name="2CP")
        self.client.post(reverse("data_create", args=["sections"]), {"promo": promo.pk, "name": "Section B"})
        section = Section.objects.get(name="Section B")
        self.client.post(reverse("data_create", args=["groupes"]), {"promo": promo.pk, "section": section.pk, "name": "G3"})
        group = Group.objects.get(name="G3")
        self.assertEqual(str(group), "2CP · Section B · G3")
        self.assertTrue(AuditLog.objects.filter(action="data_created", target=f"groupes:{group.pk}").exists())

    def test_group_without_section_is_allowed(self):
        promo = Promo.objects.create(name="1CP")
        self.client.post(reverse("data_create", args=["groupes"]), {"promo": promo.pk, "section": "", "name": "G1"})
        self.assertEqual(str(Group.objects.get(promo=promo)), "1CP · G1")

    def test_section_from_another_promo_is_rejected(self):
        p1, p2 = Promo.objects.create(name="1CP"), Promo.objects.create(name="2CP")
        foreign = Section.objects.create(promo=p2, name="S")
        response = self.client.post(reverse("data_create", args=["groupes"]), {"promo": p1.pk, "section": foreign.pk, "name": "G9"})
        self.assertContains(response, "autre promo")
        self.assertFalse(Group.objects.filter(name="G9").exists())

    def test_deleting_a_used_promo_is_refused_with_message(self):
        promo = self.w.group.promo
        response = self.client.post(reverse("data_delete", args=["promos", promo.pk]), follow=True)
        self.assertContains(response, "ne peut pas être supprimé")
        self.assertTrue(Promo.objects.filter(pk=promo.pk).exists())

    def test_unused_item_can_be_deleted(self):
        promo = Promo.objects.create(name="Vide")
        self.client.post(reverse("data_delete", args=["promos", promo.pk]))
        self.assertFalse(Promo.objects.filter(pk=promo.pk).exists())

    def test_people_cannot_be_deleted(self):
        self.assertEqual(self.client.post(reverse("data_delete", args=["etudiants", self.w.students[0].pk])).status_code, 403)

    def test_search_and_filter(self):
        url = reverse("data_list", args=["etudiants"])
        self.assertContains(self.client.get(url + "?q=S1"), "S1 Test")
        self.assertNotContains(self.client.get(url + "?q=zzz"), "S1 Test")
        self.assertContains(self.client.get(url + f"?promo={self.w.group.promo_id}"), "S1 Test")

    def test_slot_form_validates_times(self):
        data = {"group": self.w.group.pk, "subject": self.w.subject.pk, "teacher": self.w.teacher.pk,
                "room": self.w.room.pk, "weekday": 1, "start_time": "14:00", "end_time": "12:00"}
        response = self.client.post(reverse("data_create", args=["emploi-du-temps"]), data)
        self.assertContains(response, "L&#x27;heure de fin")
        data["end_time"] = "16:00"
        self.client.post(reverse("data_create", args=["emploi-du-temps"]), data)
        self.assertTrue(Slot.objects.filter(weekday=1, start_time=dt.time(14)).exists())


class PeopleFormTests(TestCase):
    def setUp(self):
        self.w = make_world(n_students=1)
        self.client.force_login(self.w.admin)
        self.url = reverse("data_create", args=["etudiants"])

    def student_data(self, **extra):
        data = {"last_name": "Haddad", "first_name": "Yasmine", "matricule": "2026001", "email": "y.haddad@estin.dz",
                "group": self.w.group.pk, "card_uid": "aa:bb:01", "is_active": "on"}
        data.update(extra)
        return data

    def test_create_student_with_card_and_no_password(self):
        self.client.post(self.url, self.student_data())
        user = User.objects.get(email="y.haddad@estin.dz")
        self.assertEqual((user.role, user.username, user.student.matricule), ("student", "2026001", "2026001"))
        self.assertFalse(user.has_usable_password())
        self.assertTrue(Card.objects.get(uid="AABB01", user=user).active)

    def test_email_must_use_the_institution_domain(self):
        response = self.client.post(self.url, self.student_data(email="y@gmail.com"))
        self.assertContains(response, "@estin.dz")
        self.assertFalse(User.objects.filter(email="y@gmail.com").exists())

    def test_duplicate_email_matricule_and_card_are_refused(self):
        existing = self.w.students[0]
        response = self.client.post(self.url, self.student_data(email=existing.email, matricule=existing.student.matricule, card_uid="S0001"))
        self.assertContains(response, "déjà utilisée")
        self.assertContains(response, "Ce matricule existe déjà")
        self.assertContains(response, "appartient déjà")

    def test_new_card_replaces_old_one(self):
        student = self.w.students[0]
        url = reverse("data_edit", args=["etudiants", student.pk])
        page = self.client.get(url)
        self.assertContains(page, 'value="S0001"')
        self.client.post(url, {"last_name": "Test", "first_name": "S1", "matricule": student.student.matricule,
                               "email": student.email, "group": self.w.group.pk, "card_uid": "NEW1", "is_active": "on"})
        self.assertFalse(Card.objects.get(uid="S0001").active)
        self.assertTrue(Card.objects.get(uid="NEW1").active)

    def test_deactivating_a_teacher(self):
        url = reverse("data_edit", args=["enseignants", self.w.teacher.pk])
        self.client.post(url, {"last_name": "Test", "first_name": "Prof", "email": self.w.teacher.email, "card_uid": "T0001"})
        self.w.teacher.refresh_from_db()
        self.assertFalse(self.w.teacher.is_active)
        self.assertEqual(self.w.teacher.role, "teacher")


class ReaderAndSettingsTests(TestCase):
    def setUp(self):
        self.w = make_world(n_students=1)
        self.client.force_login(self.w.admin)

    def test_reader_token_shown_and_rotated(self):
        url = reverse("data_edit", args=["lecteurs", self.w.reader.pk])
        old = self.w.reader.token
        self.assertContains(self.client.get(url), old)
        self.client.post(reverse("reader_rotate", args=[self.w.reader.pk]))
        self.assertNotEqual(Reader.objects.get(pk=self.w.reader.pk).token, old)
        self.assertEqual(self.client.get(reverse("reader_rotate", args=[self.w.reader.pk])).status_code, 405)

    def settings_data(self, **extra):
        data = {"etab-institution_name": "ESTIN", "etab-academic_year": "2026/2027", "etab-s1_start": "2026-09-20",
                "etab-s2_start": "2027-02-01", "etab-year_end": "2027-07-15", "etab-alert_emails": "on",
                "regles-alert_threshold": 4, "regles-late_minutes": 10, "regles-open_tolerance_minutes": 15,
                "regles-justification_days": 5}
        data.update(extra)
        return data

    def test_save_full_settings(self):
        self.client.post(reverse("parametres"), self.settings_data())
        config = SiteConfig.load()
        self.assertEqual((config.institution_name, config.academic_year, config.s2_start), ("ESTIN", "2026/2027", dt.date(2027, 2, 1)))
        self.assertEqual((get_setting("alert_threshold"), get_setting("justification_days")), (4, 5))
        self.assertContains(self.client.get(reverse("admin_dashboard")), "ESTIN · 2026/2027")

    def test_invalid_settings_change_nothing(self):
        for bad in ({"etab-academic_year": "2026-27"}, {"etab-s2_start": "2026-09-01"}, {"regles-alert_threshold": 0}):
            response = self.client.post(reverse("parametres"), self.settings_data(**bad))
            self.assertContains(response, "invalides")
        self.assertEqual(get_setting("alert_threshold"), 3)
        self.assertEqual(SiteConfig.load().institution_name, "Établissement")

    def test_configured_semesters_drive_hours_grouping(self):
        from reports.services import semester_label
        self.client.post(reverse("parametres"), self.settings_data())
        self.assertEqual(semester_label(dt.date(2027, 1, 25)), "2026/2027 S1")
        self.assertEqual(semester_label(dt.date(2027, 2, 2)), "2026/2027 S2")

    def test_email_switch_keeps_in_app_notifications(self):
        from django.core import mail

        from core.services import notify
        self.client.post(reverse("parametres"), self.settings_data(**{"etab-alert_emails": ""}))
        notify(self.w.students[0], "Test")
        self.assertEqual(len(mail.outbox), 0)
        self.assertTrue(self.w.students[0].notifications.filter(title="Test").exists())
