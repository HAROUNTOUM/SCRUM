import json
from unittest import mock

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.test import override_settings

from core.testing import at, make_world


class ScanApiTests(TestCase):
    def setUp(self):
        cache.clear()
        self.w = make_world()
        self.url = reverse("api_scan")

    def post(self, body, token=None, content_type="application/json"):
        data = json.dumps(body) if content_type == "application/json" else body
        return self.client.post(
            self.url, data=data, content_type=content_type,
            headers={"X-Reader-Token": token if token is not None else self.w.reader.token},
        )

    def test_get_is_not_allowed(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 405)
        self.assertEqual(response.json()["error"]["code"], "method_not_allowed")

    def test_valid_teacher_scan_returns_200(self):
        with mock.patch("attendance.scanning.timezone.now", return_value=at(8, 0)):
            response = self.post({"uid": "T0001"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["code"], "opened")

    def test_refusal_returns_422_with_code(self):
        response = self.post({"uid": "NOPE"})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["error"]["code"], "unknown_card")
        self.assertEqual(response.json()["error"]["details"], [])

    def test_bad_token_returns_401(self):
        response = self.post({"uid": "T0001"}, token="bad")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["code"], "invalid_reader")
        missing = self.client.post(self.url, data="{}", content_type="application/json")
        self.assertEqual(missing.status_code, 401)
        self.assertEqual(missing.json()["error"]["code"], "invalid_reader")

    def test_malformed_bodies_return_400(self):
        for body in ({}, {"uid": ""}, {"uid": 5}, {"uid": "x" * 100}, [1]):
            self.assertEqual(self.post(body).status_code, 400, body)
        self.assertEqual(self.post("{not json", content_type="application/json").status_code, 400)

    def test_form_encoded_uid_is_accepted(self):
        response = self.post("uid=NOPE", content_type="application/x-www-form-urlencoded")
        self.assertEqual(response.status_code, 422)


class ScanApiHardeningTests(TestCase):
    def setUp(self):
        cache.clear()
        self.w = make_world()
        self.url = reverse("api_scan")

    def test_oversized_body_is_rejected_before_parsing(self):
        big = json.dumps({"uid": "A" * 5000})
        response = self.client.post(self.url, data=big, content_type="application/json", headers={"X-Reader-Token": self.w.reader.token})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "bad_request")

    def test_garbage_content_length_is_rejected_not_500(self):
        response = self.client.post(
            self.url, data="{}", content_type="application/json",
            headers={"X-Reader-Token": self.w.reader.token}, CONTENT_LENGTH="abc",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "bad_request")

    def test_api_errors_use_the_documented_envelope(self):
        response = self.client.get("/api/not-found/")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error"]["code"], "not_found")
        self.assertNotIn("traceback", response.content.decode().lower())

    def test_gateway_security_headers_are_present(self):
        self.client.force_login(self.w.admin)
        response = self.client.get(reverse("timetable_import"))
        self.assertEqual(response["X-Frame-Options"], "DENY")
        self.assertIn("default-src 'self'", response["Content-Security-Policy"])
        self.assertIn("frame-ancestors 'none'", response["Content-Security-Policy"])
        self.assertIn("'nonce-", response["Content-Security-Policy"])
        self.assertIn('nonce="', response.content.decode())

    @override_settings(SECURE_SSL_REDIRECT=True)
    def test_gateway_redirects_http_to_https(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 301)
        self.assertTrue(response["Location"].startswith("https://"))

    def test_api_internal_errors_do_not_expose_exception_details(self):
        with mock.patch("attendance.api.process_scan", side_effect=RuntimeError("private detail")):
            response = self.client.post(
                self.url, data=json.dumps({"uid": "T0001"}), content_type="application/json",
                headers={"X-Reader-Token": self.w.reader.token},
            )
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json()["error"]["code"], "internal_error")
        self.assertNotIn("private detail", response.content.decode())

    @override_settings(API_SCAN_RATE_LIMIT=1)
    def test_scan_is_rate_limited_per_reader(self):
        with mock.patch("attendance.scanning.timezone.now", return_value=at(8, 0)):
            first = self.client.post(
                self.url, data=json.dumps({"uid": "T0001"}), content_type="application/json",
                headers={"X-Reader-Token": self.w.reader.token},
            )
            second = self.client.post(
                self.url, data=json.dumps({"uid": "T0001"}), content_type="application/json",
                headers={"X-Reader-Token": self.w.reader.token},
            )
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 429)
        self.assertEqual(second.json()["error"]["code"], "rate_limited")
