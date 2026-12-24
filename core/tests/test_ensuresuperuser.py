"""Tests for the bootstrap superuser management command."""
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase


class EnsureSuperuserTests(TestCase):
    def test_creates_superuser_with_admin_role(self):
        out = StringIO()
        call_command(
            "ensuresuperuser",
            username="bootstrap",
            email="bootstrap@estin.dz",
            password="a-strong-bootstrap-password",
            stdout=out,
        )
        user = get_user_model().objects.get(username="bootstrap")
        self.assertTrue(user.is_superuser)
        self.assertTrue(user.is_staff)
        self.assertEqual(user.role, "admin")
        self.assertTrue(user.check_password("a-strong-bootstrap-password"))
        self.assertIn("bootstrap", out.getvalue())

    def test_updates_existing_user_instead_of_failing(self):
        user = get_user_model().objects.create_user(username="existing", email="old@estin.dz", role="student")
        call_command(
            "ensuresuperuser",
            username="existing",
            email="new@estin.dz",
            password="another-strong-password",
            stdout=StringIO(),
        )
        user.refresh_from_db()
        self.assertEqual(user.email, "new@estin.dz")
        self.assertTrue(user.is_superuser)
        self.assertEqual(user.role, "admin")

    def test_missing_arguments_raise_command_error(self):
        with self.assertRaises(CommandError):
            call_command("ensuresuperuser", username="only-username", stdout=StringIO())
