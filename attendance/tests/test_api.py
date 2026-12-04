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
        self.assertEqual(self.client.get(self.url).status_code, 405)

    def test_valid_teacher_scan_returns_200(self):
        with mock.patch("attendance.scanning.timezone.now", return_value=at(8, 0)):
            response = self.post({"uid": "T0001"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["code"], "opened")

    def test_refusal_returns_422_with_code(self):
        response = self.post({"uid": "NOPE"})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["code"], "unknown_card")

    def test_bad_token_returns_401(self):
        self.assertEqual(self.post({"uid": "T0001"}, token="bad").status_code, 401)
        self.assertEqual(self.client.post(self.url, data="{}", content_type="application/json").status_code, 401)  # no token at all

    def test_malformed_bodies_return_400(self):
        for body in ({}, {"uid": ""}, {"uid": 5}, {"uid": "x" * 100}, [1]):
            self.assertEqual(self.post(body).status_code, 400, body)
        self.assertEqual(self.post("{not json", content_type="application/json").status_code, 400)

    def test_form_encoded_uid_is_accepted(self):
        response = self.post("uid=NOPE", content_type="application/x-www-form-urlencoded")
        self.assertEqual(response.status_code, 422)


class ScanApiHardeningTests(TestCase):
    def setUp(self):
        self.w = make_world()
        self.url = reverse("api_scan")

    def test_oversized_body_is_rejected_before_parsing(self):
        big = json.dumps({"uid": "A" * 5000})
        response = self.client.post(self.url, data=big, content_type="application/json", headers={"X-Reader-Token": self.w.reader.token})
        self.assertEqual(response.status_code, 413)

    def test_garbage_content_length_is_rejected_not_500(self):
        response = self.client.post(
            self.url, data="{}", content_type="application/json",
            headers={"X-Reader-Token": self.w.reader.token}, CONTENT_LENGTH="abc",
        )
        self.assertEqual(response.status_code, 413)
