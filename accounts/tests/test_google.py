from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.models import SocialAccount, SocialLogin
from django.contrib.sessions.middleware import SessionMiddleware
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse

from accounts.google import EstinSocialAccountAdapter
from accounts.models import User
from core.testing import make_user


GOOGLE_CONFIGURED = {
    "google": {
        "APPS": [{"client_id": "id", "secret": "secret", "key": ""}],
        "SCOPE": ["openid", "email", "profile"], "AUTH_PARAMS": {"hd": "estin.dz"},
    }
}


def _request():
    request = RequestFactory().get("/accounts/google/login/callback/")
    SessionMiddleware(lambda r: None).process_request(request)
    request.session.save()
    return request


def _login(email: str, verified=True, uid="g-123") -> SocialLogin:
    account = SocialAccount(provider="google", uid=uid, extra_data={"email": email, "email_verified": verified})
    return SocialLogin(account=account, user=User(email=email))


@override_settings(GOOGLE_ALLOWED_DOMAIN="estin.dz", SOCIALACCOUNT_PROVIDERS=GOOGLE_CONFIGURED)
class GoogleAdapterTests(TestCase):
    def setUp(self):
        self.adapter = EstinSocialAccountAdapter()
        self.student = make_user("etu", "student", email="Etu.Test@estin.dz")

    def refused(self, sociallogin) -> str:
        with self.assertRaises(ImmediateHttpResponse) as ctx:
            self.adapter.pre_social_login(_request(), sociallogin)
        return ctx.exception.response["Location"]

    def test_existing_account_is_linked_case_insensitively(self):
        login = _login("etu.test@estin.dz")
        self.adapter.pre_social_login(_request(), login)
        self.assertEqual(SocialAccount.objects.get(uid="g-123").user, self.student)

    def test_other_domain_is_refused(self):
        self.assertIn("erreur=domaine", self.refused(_login("etu.test@gmail.com")))

    def test_lookalike_domain_is_refused(self):
        self.assertIn("erreur=domaine", self.refused(_login("x@evil-estin.dz.com")))
        self.assertIn("erreur=domaine", self.refused(_login("x@notestin.dz")))

    def test_unverified_email_is_refused(self):
        self.assertIn("erreur=non_verifie", self.refused(_login("etu.test@estin.dz", verified=False)))
        self.assertIn("erreur=non_verifie", self.refused(_login("etu.test@estin.dz", verified="true")))

    def test_unknown_address_is_generically_refused_and_logged_without_account_creation(self):
        with self.assertLogs("accounts.google", level="WARNING") as logs:
            location = self.refused(_login("nobody@estin.dz"))
        self.assertIn("erreur=compte", location)
        self.assertIn("unknown pre-created account", logs.output[0])
        self.assertFalse(User.objects.filter(email="nobody@estin.dz").exists())

    def test_deactivated_account_has_same_generic_refusal_and_is_logged(self):
        User.objects.filter(pk=self.student.pk).update(is_active=False)
        with self.assertLogs("accounts.google", level="WARNING") as logs:
            location = self.refused(_login("etu.test@estin.dz"))
        self.assertIn("erreur=compte", location)
        self.assertIn("inactive account", logs.output[0])

    def test_signup_is_always_closed(self):
        self.assertFalse(self.adapter.is_open_for_signup(_request(), _login("x@estin.dz")))


class LoginPageTests(TestCase):
    @override_settings(GOOGLE_CLIENT_ID="id", GOOGLE_CLIENT_SECRET="secret", PASSWORD_LOGIN_ENABLED=False, SOCIALACCOUNT_PROVIDERS=GOOGLE_CONFIGURED)
    def test_google_button_when_configured(self):
        page = self.client.get(reverse("login"))
        self.assertContains(page, "Se connecter avec Google")
        self.assertNotContains(page, "Connexion par mot de passe")
        self.assertContains(page, 'action="/accounts/google/login/')

    @override_settings(GOOGLE_CLIENT_ID="", GOOGLE_CLIENT_SECRET="")
    def test_explains_missing_configuration(self):
        self.assertContains(self.client.get(reverse("login")), "pas encore configurée")

    def test_error_codes_are_shown_in_french_and_unknown_codes_ignored(self):
        self.assertContains(self.client.get(reverse("login") + "?erreur=compte"), "Connexion impossible")
        self.assertNotContains(self.client.get(reverse("login") + "?erreur=<script>"), "<script>")

    def test_allauth_pages_redirect_to_ours(self):
        self.assertRedirects(self.client.get("/accounts/login/"), reverse("login"), fetch_redirect_response=False)
        self.assertRedirects(self.client.get("/accounts/signup/"), reverse("login"), fetch_redirect_response=False)
