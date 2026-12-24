import json
from unittest import mock

from django.test import TestCase
from django.urls import reverse

from core.testing import at, make_world


class ScanApiTests(TestCase):
    def setUp(self):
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
        self.assertEqual(response["Content-Type"], "application/json; charset=utf-8")

    def test_refusal_returns_422_with_code(self):
        response = self.post({"uid": "NOPE"})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json(), {
            "error": {"code": "unknown_card", "message": "Carte non reconnue.", "details": []}
        })
        self.assertEqual(response["Content-Type"], "application/json; charset=utf-8")

    def test_bad_token_returns_401(self):
        response = self.post({"uid": "T0001"}, token="bad")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["code"], "invalid_reader")
        response = self.client.post(self.url, data="{}", content_type="application/json")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["code"], "invalid_reader")

    def test_malformed_bodies_return_400(self):
        for body in ({}, {"uid": ""}, {"uid": 5}, {"uid": "x" * 100}, [1]):
            response = self.post(body)
            self.assertEqual(response.status_code, 400, body)
            self.assertEqual(response.json()["error"]["code"], "bad_request")
        response = self.post("{not json", content_type="application/json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "bad_request")

    def test_non_json_content_type_is_rejected(self):
        response = self.post("uid=NOPE", content_type="application/x-www-form-urlencoded")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "bad_request")

    def test_non_utf8_json_is_rejected(self):
        response = self.client.post(
            self.url, data=b'{"uid":"\xff"}', content_type="application/json",
            headers={"X-Reader-Token": self.w.reader.token},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "bad_request")

    def test_unsupported_json_charset_is_rejected(self):
        response = self.client.generic(
            "POST", self.url, data=b'{"uid":"T0001"}',
            content_type="application/json; charset=unknown-charset",
            headers={"X-Reader-Token": self.w.reader.token},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "bad_request")


class ScanApiHardeningTests(TestCase):
    def setUp(self):
        self.w = make_world()
        self.url = reverse("api_scan")

    def test_oversized_body_is_rejected_before_parsing(self):
        big = json.dumps({"uid": "A" * 5000})
        response = self.client.post(self.url, data=big, content_type="application/json", headers={"X-Reader-Token": self.w.reader.token})
        self.assertEqual(response.status_code, 413)
        self.assertEqual(response.json(), {
            "error": {
                "code": "payload_too_large",
                "message": "Requête trop volumineuse.",
                "details": [],
            }
        })

    def test_garbage_content_length_is_rejected_not_500(self):
        response = self.client.post(
            self.url, data="{}", content_type="application/json",
            headers={"X-Reader-Token": self.w.reader.token}, CONTENT_LENGTH="abc",
        )
        self.assertEqual(response.status_code, 413)
