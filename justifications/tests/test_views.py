from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
import tempfile
from unittest import mock

from academics.models import Session
from attendance.lifecycle import close_session
from attendance.models import Attendance
import datetime as dt

from core.testing import MONDAY, at, make_student, make_world
from justifications.models import Justification

TMP_MEDIA = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=TMP_MEDIA)
class StudentJustificationFlowTests(TestCase):
    def setUp(self):
        self.w = make_world(n_students=1)
        self.student = self.w.students[0]
        Session.objects.filter(pk=self.w.session.pk).update(status="open")
        close_session(self.w.session, now=at(10))
        self.absence = Attendance.objects.get(student=self.student)
        patcher = mock.patch("justifications.services.timezone.now", return_value=at(12))
        patcher.start()
        self.addCleanup(patcher.stop)

    def submit(self, user=None, **extra):
        self.client.force_login(user or self.student)
        data = {"absences": [self.absence.pk], "reason": "Certificat médical", **extra}
        return self.client.post(reverse("justification_new"), data, follow=True)

    def test_dashboard_and_pages_render_for_student(self):
        self.client.force_login(self.student)
        for name in ("student_dashboard", "student_absences", "justification_new", "justification_list"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        self.assertContains(self.client.get(reverse("student_absences")), "Non justifiée")

    def test_submission_with_document_then_admin_accepts(self):
        # Django's test client needs the file inside the same POST data
        self.client.force_login(self.student)
        doc = SimpleUploadedFile("certificat.pdf", b"%PDF-1.4 test")
        response = self.client.post(reverse("justification_new"), {"absences": [self.absence.pk], "reason": "Grippe", "document": doc}, follow=True)
        self.assertContains(response, "a été envoyée")
        j = Justification.objects.get()
        self.client.force_login(self.w.admin)
        self.assertContains(self.client.get(reverse("justif_queue")), self.student.last_name)
        self.client.post(reverse("justif_detail", args=[j.pk]), {"decision": "accept", "observation": "OK"})
        self.absence.refresh_from_db()
        self.assertEqual(self.absence.status, "justified")
        self.client.force_login(self.student)
        self.assertContains(self.client.get(reverse("justification_list")), "Acceptée")

    def test_refusal_without_observation_is_rejected_in_form(self):
        self.submit()
        j = Justification.objects.get()
        self.client.force_login(self.w.admin)
        response = self.client.post(reverse("justif_detail", args=[j.pk]), {"decision": "refuse", "observation": ""})
        self.assertContains(response, "observation est requise")
        j.refresh_from_db()
        self.assertEqual(j.status, "pending")

    def test_rule_violation_shows_form_error(self):
        response = self.submit(document=SimpleUploadedFile("x.exe", b"x"))
        self.assertContains(response, "Format de fichier non accepté")
        self.assertFalse(Justification.objects.exists())

    def test_document_is_private(self):
        self.client.force_login(self.student)
        self.client.post(reverse("justification_new"), {
            "absences": [self.absence.pk], "reason": "x", "document": SimpleUploadedFile("c.pdf", b"%PDF-1.4"),
        })
        j = Justification.objects.get()
        url = reverse("justif_document", args=[j.pk])
        self.assertEqual(self.client.get(url).status_code, 200)  # owner
        self.client.force_login(self.w.admin)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.client.force_login(make_student("other", self.w.group))
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)

    def test_cannot_justify_someone_elses_absence_via_form(self):
        other = make_student("other2", self.w.group)
        response = self.submit(user=other)
        self.assertFalse(Justification.objects.exists())
        self.assertContains(response, "Aucune absence à justifier")  # the form offers nothing to a stranger

    def test_decided_request_cannot_be_decided_twice(self):
        self.submit()
        j = Justification.objects.get()
        self.client.force_login(self.w.admin)
        self.client.post(reverse("justif_detail", args=[j.pk]), {"decision": "accept", "observation": ""})
        self.client.post(reverse("justif_detail", args=[j.pk]), {"decision": "refuse", "observation": "non"})
        j.refresh_from_db()
        self.assertEqual(j.status, "accepted")


@override_settings(MEDIA_ROOT=TMP_MEDIA)
class ExpiredAbsenceTests(TestCase):
    def test_expired_absence_shows_deadline_instead_of_button(self):
        w = make_world(n_students=1)
        Session.objects.filter(pk=w.session.pk).update(status="open")
        close_session(w.session, now=at(10))  # absence dated 02/03/2026, real clock is much later
        self.client.force_login(w.students[0])
        page = self.client.get(reverse("student_absences"))
        self.assertContains(page, "Délai dépassé")
        self.assertNotContains(page, "?absence=")
        self.assertContains(self.client.get(reverse("justification_new")), "Aucune absence à justifier")

    def test_eligible_absences_matches_submit_rules(self):
        from justifications.services import eligible_absences
        w = make_world(n_students=1)
        Session.objects.filter(pk=w.session.pk).update(status="open")
        close_session(w.session, now=at(10))
        student = w.students[0]
        self.assertEqual(eligible_absences(student, now=at(12)).count(), 1)
        self.assertEqual(eligible_absences(student, now=at(12, 0, MONDAY + dt.timedelta(days=8))).count(), 0)
