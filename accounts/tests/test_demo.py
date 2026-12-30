"""One-click demo access: off by default, never a superuser, only the seeded demo accounts."""
from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.urls import reverse

from academics.models import Promo, Session, StudentProfile
from accounts.models import User
from core.testing import make_user
from justifications.models import Justification


class DemoAccessDisabledTests(TestCase):
    def test_demo_login_is_not_found_by_default(self):
        make_user("demo_admin", "admin")
        self.assertEqual(self.client.post(reverse("demo_login", args=["admin"])).status_code, 404)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_login_page_hides_demo_buttons_by_default(self):
        self.assertNotContains(self.client.get(reverse("login")), "/demo/")

    def test_seed_refuses_without_debug_or_demo_access(self):
        with self.assertRaises(CommandError):
            call_command("seed_demo", stdout=StringIO())


@override_settings(DEMO_ACCESS=True)
class DemoAccessEnabledTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        make_user("admin", "admin")  # the bootstrap administrator already exists in production
        call_command("seed_demo", stdout=StringIO())

    def test_each_role_reaches_its_own_space(self):
        for role, target in (("admin", "admin_dashboard"), ("teacher", "teacher_today"), ("student", "student_dashboard")):
            with self.subTest(role=role):
                self.client.logout()
                response = self.client.post(reverse("demo_login", args=[role]), follow=True)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.redirect_chain[-1][0], reverse(target))
                self.assertEqual(response.context["user"].role, role)

    def test_login_page_offers_every_role(self):
        page = self.client.get(reverse("login"))
        for role in ("admin", "teacher", "student"):
            self.assertContains(page, reverse("demo_login", args=[role]))

    def test_demo_admin_has_no_superuser_or_django_admin_rights(self):
        user = User.objects.get(username="demo_admin")
        self.assertFalse(user.is_superuser)
        self.assertFalse(user.is_staff)

    def test_demo_accounts_have_no_password_outside_debug(self):
        for username in ("demo_admin", "prof1", "etu1"):
            self.assertFalse(User.objects.get(username=username).has_usable_password())

    def test_superuser_is_refused_even_under_a_demo_username(self):
        User.objects.filter(username="demo_admin").update(is_superuser=True)
        self.assertEqual(self.client.post(reverse("demo_login", args=["admin"])).status_code, 404)

    def test_get_and_unknown_role_are_refused(self):
        self.assertEqual(self.client.get(reverse("demo_login", args=["admin"])).status_code, 405)
        self.assertEqual(self.client.post(reverse("demo_login", args=["root"])).status_code, 404)

    def test_seed_fills_every_space(self):
        self.assertEqual(StudentProfile.objects.count(), 12)
        self.assertTrue(Session.objects.filter(status="closed").exists())
        self.assertEqual(set(Justification.objects.values_list("status", flat=True)), {"pending", "accepted", "refused"})
        self.assertTrue(Justification.objects.filter(student__username="etu1", status="pending").exists())

    def test_seeding_again_is_harmless(self):
        users = User.objects.count()
        call_command("seed_demo", if_empty=True, stdout=StringIO())
        self.assertEqual(User.objects.count(), users)
        with self.assertRaises(CommandError):
            call_command("seed_demo", stdout=StringIO())


@override_settings(DEMO_ACCESS=True)
class SeedLeavesRealDataAloneTests(TestCase):
    def test_if_empty_skips_a_database_with_real_data(self):
        Promo.objects.create(name="Vraie promo", order=1)
        call_command("seed_demo", if_empty=True, stdout=StringIO())
        self.assertFalse(User.objects.filter(username="demo_admin").exists())


class EntryGateTests(TestCase):
    def test_sign_in_page_asks_before_playing_sound(self):
        page = self.client.get(reverse("login"))
        self.assertContains(page, 'class="entry-gate"')
        self.assertContains(page, 'value="sound"')
        self.assertContains(page, 'value="silent"')
        self.assertNotContains(page, "autoplay")
