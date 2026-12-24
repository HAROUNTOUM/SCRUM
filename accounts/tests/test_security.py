from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts import throttle
from core.testing import make_user


@override_settings(PASSWORD_LOGIN_ENABLED=True)
class LoginThrottleTests(TestCase):
    def setUp(self):
        cache.clear()
        make_user("victim", "student")

    def attempt(self, password):
        return self.client.post(reverse("login"), {"username": "victim", "password": password})

    def test_five_failures_block_even_the_right_password(self):
        for _ in range(throttle.MAX_ATTEMPTS):
            self.assertEqual(self.attempt("wrong").status_code, 200)
        blocked = self.attempt("pass-12345-xyz")
        self.assertContains(blocked, "Trop de tentatives")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_success_resets_the_counter(self):
        for _ in range(throttle.MAX_ATTEMPTS - 1):
            self.attempt("wrong")
        self.assertEqual(self.attempt("pass-12345-xyz").status_code, 302)
        self.client.post(reverse("logout"))
        for _ in range(throttle.MAX_ATTEMPTS - 1):
            self.attempt("wrong")
        self.assertEqual(self.attempt("pass-12345-xyz").status_code, 302)

    def test_other_usernames_are_not_blocked(self):
        make_user("bystander", "student")
        for _ in range(throttle.MAX_ATTEMPTS):
            self.attempt("wrong")
        ok = self.client.post(reverse("login"), {"username": "bystander", "password": "pass-12345-xyz"})
        self.assertEqual(ok.status_code, 302)


class AdminHardeningTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_staff_who_is_not_superuser_cannot_edit_users_or_roles(self):
        staff = make_user("staffer", "admin", is_staff=True)
        self.client.force_login(staff)
        user = make_user("target", "student")
        self.assertEqual(self.client.get(reverse("admin:accounts_user_change", args=[user.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse("admin:accounts_user_add"), {"username": "x"}).status_code, 403)

    def test_admin_rescue_login_blocks_after_five_failed_attempts(self):
        from accounts.models import User

        User.objects.create_superuser("root", "root@estin.dz", "root-pass-123")
        for _ in range(throttle.MAX_ATTEMPTS):
            self.client.post(reverse("admin_password_login"), {"username": "root", "password": "wrong"})
        response = self.client.post(
            reverse("admin_password_login"), {"username": "root", "password": "root-pass-123"}
        )
        self.assertContains(response, "Trop de tentatives")
        self.assertNotIn("_auth_user_id", self.client.session)


class PasswordLoginSwitchTests(TestCase):
    @override_settings(PASSWORD_LOGIN_ENABLED=False)
    def test_password_login_is_refused_when_disabled(self):
        make_user("u1", "student")
        response = self.client.post(reverse("login"), {"username": "u1", "password": "pass-12345-xyz"})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertNotContains(response, "Connexion par mot de passe")

    def test_admin_password_login_is_superuser_only(self):
        cache.clear()
        make_user("staffadmin", "admin", is_staff=True)
        response = self.client.post(reverse("admin_password_login"), {"username": "staffadmin", "password": "pass-12345-xyz"})
        self.assertContains(response, "super-administrateur")
        self.assertNotIn("_auth_user_id", self.client.session)
        from accounts.models import User
        User.objects.create_superuser("root", "root@estin.dz", "root-pass-123")
        ok = self.client.post(reverse("admin_password_login"), {"username": "root", "password": "root-pass-123"})
        self.assertEqual(ok.status_code, 302)
