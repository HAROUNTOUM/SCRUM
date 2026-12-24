import datetime as dt
from unittest.mock import patch

from allauth.socialaccount.models import SocialAccount
from django.test import override_settings
from django.utils import timezone
from google.auth import exceptions as google_exceptions

from mobile_api import tokens
from mobile_api.models import ApiToken

from .base import ApiTestCase

VERIFY = "mobile_api.google.id_token.verify_oauth2_token"
COMMON_GET = ("me", "notifications")
BY_ROLE = {
    "student": ("student_summary", "student_absences", "student_justifications"),
    "teacher": ("teacher_sessions",),
    "admin": ("admin_dashboard", "admin_sessions", "admin_justifications", "admin_absences", "admin_alerts", "admin_hours", "admin_scans"),
}


class AccessRulesTests(ApiTestCase):
    def test_every_route_needs_a_token(self):
        for name in (*COMMON_GET, *(n for names in BY_ROLE.values() for n in names)):
            with self.subTest(route=name):
                self.assertError(self.api_get(name), 401, "unauthorized")

    def test_each_role_is_confined_to_its_routes(self):
        users = {"student": self.student, "teacher": self.teacher, "admin": self.admin}
        for owner, names in BY_ROLE.items():
            for role, user in users.items():
                for name in names:
                    with self.subTest(route=name, role=role):
                        response = self.api_get(name, user)
                        if role == owner:
                            self.assertEqual(response.status_code, 200, response.content)
                        else:
                            self.assertError(response, 403, "forbidden")

    def test_web_session_cookie_is_not_accepted(self):
        self.client.force_login(self.admin)
        self.assertError(self.api_get("admin_dashboard"), 401, "unauthorized")

    def test_wrong_method_uses_the_error_envelope(self):
        self.assertError(self.api_post("me", self.student), 405, "method_not_allowed")

    def test_malformed_json_is_refused(self):
        self.assertError(self.api_post("auth_demo", data="{oops"), 400, "bad_request")
        self.assertError(self.api_post("auth_demo", data="[1]"), 400, "bad_request")


class TokenTests(ApiTestCase):
    def test_only_the_digest_is_stored(self):
        token = tokens.issue(self.student, device="Pixel")
        self.assertFalse(ApiToken.objects.filter(digest=token).exists())
        self.assertEqual(tokens.find(token).user, self.student)

    def test_expired_token_is_refused_then_purged(self):
        headers = self.auth(self.student)
        ApiToken.objects.update(expires_at=timezone.now() - dt.timedelta(seconds=1))
        self.assertTrue(headers)
        self.assertError(self.api_get("me", self.student), 401, "unauthorized")
        tokens.issue(self.other)
        self.assertEqual(ApiToken.objects.count(), 1)

    def test_disabled_account_loses_access_at_once(self):
        self.auth(self.student)
        type(self.student).objects.filter(pk=self.student.pk).update(is_active=False)
        self.assertError(self.api_get("me", self.student), 401, "unauthorized")

    def test_logout_revokes_only_this_device(self):
        elsewhere = tokens.issue(self.student)
        self.assertEqual(self.api_post("auth_logout", self.student).status_code, 204)
        self.assertError(self.api_get("me", self.student), 401, "unauthorized")
        self.assertIsNotNone(tokens.find(elsewhere))

    @patch("mobile_api.tokens.MAX_TOKENS_PER_USER", 2)
    def test_number_of_tokens_is_bounded(self):
        issued = [tokens.issue(self.student) for _ in range(3)]
        self.assertIsNone(tokens.find(issued[0]))
        self.assertIsNotNone(tokens.find(issued[2]))


class DemoSignInTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        type(self.student).objects.filter(pk=self.student.pk).update(username="etu1")

    def test_refused_by_default(self):
        self.assertError(self.api_post("auth_demo", data={"role": "student"}), 404, "not_found")
        self.assertEqual(self.api_get("config").json()["demo_roles"], [])

    @override_settings(DEMO_ACCESS=True)
    def test_opens_the_demo_account(self):
        response = self.api_post("auth_demo", data={"role": "student", "device": "Pixel"})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["user"]["role"], "student")
        self.assertEqual(tokens.find(response.json()["token"]).device, "Pixel")
        self.assertEqual(len(self.api_get("config").json()["demo_roles"]), 3)

    @override_settings(DEMO_ACCESS=True)
    def test_unknown_role_and_superuser_are_refused(self):
        self.assertError(self.api_post("auth_demo", data={"role": "root"}), 404, "not_found")
        type(self.student).objects.filter(pk=self.student.pk).update(is_superuser=True)
        self.assertError(self.api_post("auth_demo", data={"role": "student"}), 404, "not_found")


@override_settings(GOOGLE_CLIENT_ID="web-client", GOOGLE_ALLOWED_DOMAIN="estin.dz")
class GoogleSignInTests(ApiTestCase):
    def sign_in(self, nonce=None, **claims):
        nonce = nonce or self.api_post("auth_nonce").json()["nonce"]
        identity = {"sub": "g-1", "email": "s1@estin.dz", "email_verified": True, "nonce": nonce, **claims}
        with patch(VERIFY, return_value=identity) as verify:
            response = self.api_post("auth_google", data={"id_token": "raw", "nonce": nonce})
        if verify.called:
            self.assertEqual(verify.call_args.args[2], "web-client")  # audience is always checked
        return response

    def test_existing_account_signs_in_and_is_linked_once(self):
        for _ in range(2):
            response = self.sign_in()
            self.assertEqual(response.status_code, 200, response.content)
            self.assertEqual(response.json()["user"]["id"], self.student.pk)
        self.assertEqual(SocialAccount.objects.get(uid="g-1").user, self.student)

    def test_same_rules_as_the_web(self):
        self.assertError(self.sign_in(email="s1@gmail.com"), 403, "domaine")
        self.assertError(self.sign_in(email="s1@notestin.dz"), 403, "domaine")
        self.assertError(self.sign_in(email_verified=False), 403, "non_verifie")
        self.assertError(self.sign_in(email="nobody@estin.dz"), 403, "inconnu")
        type(self.student).objects.filter(pk=self.student.pk).update(is_active=False)
        self.assertError(self.sign_in(), 403, "desactive")
        self.assertFalse(ApiToken.objects.exists())

    def test_nonce_works_only_once(self):
        nonce = self.api_post("auth_nonce").json()["nonce"]
        self.assertEqual(self.sign_in(nonce=nonce).status_code, 200)
        self.assertError(self.sign_in(nonce=nonce), 401, "google")

    def test_foreign_or_mismatched_nonce_is_refused(self):
        self.assertError(self.sign_in(nonce="forged"), 401, "google")
        nonce = self.api_post("auth_nonce").json()["nonce"]
        with patch(VERIFY, return_value={"sub": "g-1", "email": "s1@estin.dz", "email_verified": True, "nonce": "other"}):
            self.assertError(self.api_post("auth_google", data={"id_token": "raw", "nonce": nonce}), 401, "google")

    @patch("mobile_api.tokens.NONCE_MAX_AGE_SECONDS", -1)
    def test_old_nonce_is_refused(self):
        self.assertError(self.sign_in(), 401, "google")

    def test_invalid_token_and_unreachable_google(self):
        for error, status, code in ((ValueError("bad"), 401, "google"), (google_exceptions.TransportError("down"), 503, "google_unavailable")):
            nonce = self.api_post("auth_nonce").json()["nonce"]
            with patch(VERIFY, side_effect=error):
                self.assertError(self.api_post("auth_google", data={"id_token": "raw", "nonce": nonce}), status, code)

    @override_settings(GOOGLE_CLIENT_ID="")
    def test_not_configured(self):
        self.assertError(self.api_post("auth_google", data={"id_token": "raw", "nonce": "x"}), 503, "google_unavailable")
