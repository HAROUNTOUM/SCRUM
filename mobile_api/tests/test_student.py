import datetime as dt

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test.client import MULTIPART_CONTENT
from django.urls import reverse

from academics.models import Session
from attendance.models import Attendance
from core.models import Notification
from justifications.models import Justification
from justifications.services import submit

from .base import ApiTestCase

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32


class StudentTests(ApiTestCase):
    def send(self, user=None, **data):
        return self.api_post("student_justifications", user or self.student, data=data, content_type=MULTIPART_CONTENT)

    def test_summary(self):
        data = self.api_get("student_summary", self.student).json()
        self.assertEqual(data["subjects"][0]["unjustified"], 1)
        self.assertTrue(data["recent_absences"][0]["can_justify"])

    def test_profile(self):
        data = self.api_get("me", self.student).json()
        self.assertEqual((data["role"], data["matricule"]), ("student", "M-s1"))

    def test_only_own_absences(self):
        self.assertEqual([a["id"] for a in self.api_get("student_absences", self.student).json()["items"]], [self.absence.pk])
        self.assertEqual(self.api_get("student_absences", self.other).json()["items"], [])

    def test_submit_with_photo_then_it_is_no_longer_eligible(self):
        response = self.send(absences=[self.absence.pk], reason="Malade", document=SimpleUploadedFile("photo.png", PNG))
        self.assertEqual(response.status_code, 201, response.content)
        self.assertTrue(response.json()["has_document"])
        self.assertEqual(self.api_get("student_absences", self.student, eligible="1").json()["items"], [])
        self.assertEqual(len(self.api_get("student_justifications", self.student).json()["items"]), 1)

    def test_invalid_submissions(self):
        self.assertError(self.send(reason="Malade"), 422, "validation_error")
        self.assertError(self.send(absences=[self.absence.pk]), 422, "validation_error")
        fake = SimpleUploadedFile("photo.png", b"not an image")
        response = self.send(absences=[self.absence.pk], reason="Malade", document=fake)
        self.assertError(response, 422, "validation_error")
        self.assertIn("extension", response.json()["error"]["message"])

    def test_cannot_justify_someone_elses_absence(self):
        self.assertError(self.send(user=self.other, absences=[self.absence.pk], reason="Malade"), 422, "validation_error")
        self.assertFalse(Justification.objects.exists())

    def test_document_is_private(self):
        item = submit(self.student, [self.absence.pk], "Malade", SimpleUploadedFile("photo.png", PNG))
        for user, status in ((self.student, 200), (self.admin, 200), (self.other, 403), (self.teacher, 403), (None, 401)):
            with self.subTest(user=user):
                self.assertEqual(self.api_get("document", user, args=[item.pk]).status_code, status)

    def test_absences_are_paginated_without_gap_or_repeat(self):
        for day in range(2, 40):
            s = Session.objects.create(slot=self.world.slot, date=self.today - dt.timedelta(days=day), start_time=dt.time(8), end_time=dt.time(10), status="closed")
            Attendance.objects.create(session=s, student=self.student, status="absent")
        first = self.api_get("student_absences", self.student).json()
        second = self.api_get("student_absences", self.student, cursor=first["next_cursor"]).json()
        ids = [a["id"] for a in first["items"] + second["items"]]
        self.assertEqual((len(first["items"]), len(ids), len(set(ids))), (30, 39, 39))
        self.assertIsNone(second["next_cursor"])

    def test_broken_cursor(self):
        for cursor in ("***", "e30=", "WyJhIiwgImIiLCAiYyJd"):
            with self.subTest(cursor=cursor):
                self.assertError(self.api_get("student_absences", self.student, cursor=cursor), 400, "bad_request")


class NotificationTests(ApiTestCase):
    def test_read_one_then_all(self):
        mine = [Notification.objects.create(user=self.student, title=f"N{i}") for i in range(2)]
        theirs = Notification.objects.create(user=self.other, title="Autre")
        self.assertEqual(self.api_get("me", self.student).json()["unread_notifications"], 2)
        self.assertEqual(self.api_post("notification_read", self.student, args=[mine[0].pk]).status_code, 204)
        self.assertError(self.api_post("notification_read", self.student, args=[theirs.pk]), 404, "not_found")
        self.assertEqual(self.api_post("notifications_read_all", self.student).status_code, 204)
        self.assertTrue(all(n["read"] for n in self.api_get("notifications", self.student).json()["items"]))
        theirs.refresh_from_db()
        self.assertFalse(theirs.read)
        self.assertTrue(reverse("mobile_api:notifications").startswith("/api/v1/"))
