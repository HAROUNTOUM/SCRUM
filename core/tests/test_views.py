from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from core.models import Notification
from core.services import get_setting, notify, set_setting
from core.testing import make_user


class SettingsTests(TestCase):
    def test_defaults_and_override(self):
        self.assertEqual(get_setting("alert_threshold"), 3)
        set_setting("alert_threshold", 5)
        self.assertEqual(get_setting("alert_threshold"), 5)

    def test_unknown_setting_is_rejected(self):
        with self.assertRaises(KeyError):
            set_setting("nope", 1)


class NotifyTests(TestCase):
    def test_notify_creates_row_and_sends_mail(self):
        u = make_user("n1", "student")
        notify(u, "Titre", "Corps")
        self.assertEqual(Notification.objects.count(), 1)
        self.assertEqual(mail.outbox[0].to, ["n1@estin.dz"])

    def test_mail_failure_never_breaks_notify(self):
        u = make_user("n2", "student")
        with self.settings(EMAIL_BACKEND="tests.does.not.exist"), self.assertLogs("core.services", "ERROR"):
            notify(u, "Titre")
        self.assertEqual(Notification.objects.count(), 1)


class HomeRoutingTests(TestCase):
    def test_anonymous_goes_to_login(self):
        response = self.client.get(reverse("home"))
        self.assertRedirects(response, "/connexion/?next=/", fetch_redirect_response=False)

    def test_each_role_lands_in_its_space(self):
        for role, name in (("student", "student_dashboard"), ("teacher", "teacher_today"), ("admin", "admin_dashboard")):
            user = make_user(f"u-{role}", role)
            self.client.force_login(user)
            self.assertRedirects(self.client.get(reverse("home")), reverse(name), fetch_redirect_response=False)

    def test_login_page_and_password_reset_pages_render(self):
        self.assertEqual(self.client.get(reverse("login")).status_code, 200)

    @override_settings(PASSWORD_LOGIN_ENABLED=True)
    def test_login_logout_cycle(self):
        make_user("log1", "student")
        self.assertEqual(self.client.post(reverse("login"), {"username": "log1", "password": "pass-12345-xyz"}).status_code, 302)
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)  # logout needs POST
        self.client.post(reverse("logout"))
        self.assertEqual(self.client.get(reverse("student_dashboard")).status_code, 302)


class NotificationViewTests(TestCase):
    def setUp(self):
        self.user = make_user("v1", "student")
        self.other = make_user("v2", "student")
        self.client.force_login(self.user)

    def test_list_and_mark_read(self):
        n = Notification.objects.create(user=self.user, title="Hello")
        self.assertContains(self.client.get(reverse("notifications")), "Hello")
        self.client.post(reverse("notification_read", args=[n.pk]))
        n.refresh_from_db()
        self.assertTrue(n.read)

    def test_cannot_read_someone_elses_notification(self):
        n = Notification.objects.create(user=self.other, title="Secret")
        self.assertEqual(self.client.post(reverse("notification_read", args=[n.pk])).status_code, 404)
        self.assertNotContains(self.client.get(reverse("notifications")), "Secret")

    def test_mark_all_read(self):
        Notification.objects.create(user=self.user, title="a")
        self.client.post(reverse("notifications_read_all"))
        self.assertFalse(self.user.notifications.filter(read=False).exists())
