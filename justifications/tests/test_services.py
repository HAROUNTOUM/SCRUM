import datetime as dt

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from attendance.lifecycle import close_session
from attendance.models import Attendance
from core.models import AuditLog
from core.testing import MONDAY, at, make_world
from justifications import services
from justifications.models import Justification
from justifications.services import JustificationError


class JustificationTests(TestCase):
    def setUp(self):
        self.w = make_world(n_students=1)
        self.student = self.w.students[0]
        from academics.models import Session
        Session.objects.filter(pk=self.w.session.pk).update(status=Session.Status.OPEN)
        close_session(self.w.session, now=at(10))
        self.absence = Attendance.objects.get(student=self.student)
        self.now = at(12)  # same day as the absence

    def submit(self, ids=None, reason="Grippe", file=None, now=None):
        return services.submit(self.student, ids or [self.absence.pk], reason, file, now=now or self.now)

    def test_submit_creates_pending_justification(self):
        j = self.submit(file=SimpleUploadedFile("certificat.pdf", b"%PDF-1.4"))
        self.assertEqual(j.status, Justification.Status.PENDING)
        self.assertEqual(list(j.absences.all()), [self.absence])

    def test_empty_reason_and_empty_selection_are_refused(self):
        with self.assertRaises(JustificationError):
            self.submit(reason="   ")
        with self.assertRaises(JustificationError):
            services.submit(self.student, [], "x", now=self.now)

    def test_bad_extension_and_oversize_are_refused(self):
        with self.assertRaises(JustificationError):
            self.submit(file=SimpleUploadedFile("virus.exe", b"x"))
        big = SimpleUploadedFile("gros.pdf", b"0" * (5 * 1024 * 1024 + 1))
        with self.assertRaises(JustificationError):
            self.submit(file=big)

    def test_deadline_is_enforced(self):
        late = at(12, 0, MONDAY + dt.timedelta(days=8))
        with self.assertRaises(JustificationError):
            self.submit(now=late)
        self.submit(now=at(12, 0, MONDAY + dt.timedelta(days=7)))  # last allowed day

    def test_other_students_absence_cannot_be_justified(self):
        from core.testing import make_student
        intruder = make_student("intruder", self.w.group)
        with self.assertRaises(JustificationError):
            services.submit(intruder, [self.absence.pk], "x", now=self.now)

    def test_pending_blocks_duplicate_submission(self):
        self.submit()
        with self.assertRaises(JustificationError):
            self.submit()

    def test_accept_marks_absence_justified_with_audit(self):
        j = self.submit()
        services.decide(j, self.w.admin, True, "Certificat valide")
        self.absence.refresh_from_db()
        self.assertEqual(self.absence.status, Attendance.Status.JUSTIFIED)
        self.assertTrue(AuditLog.objects.filter(action="attendance_justified", new_value="justified").exists())
        with self.assertRaises(JustificationError):
            services.decide(j, self.w.admin, True)  # already processed

    def test_refusal_needs_observation_and_allows_one_resubmission(self):
        j = self.submit()
        with self.assertRaises(JustificationError):
            services.decide(j, self.w.admin, False, "")
        services.decide(j, self.w.admin, False, "Illisible")
        self.absence.refresh_from_db()
        self.assertEqual(self.absence.status, Attendance.Status.ABSENT)
        j2 = self.submit()  # one resubmission allowed
        services.decide(j2, self.w.admin, False, "Toujours illisible")
        with self.assertRaises(JustificationError):
            self.submit()  # two refusals: closed

    def test_already_justified_absence_is_refused(self):
        services.decide(self.submit(), self.w.admin, True)
        with self.assertRaises(JustificationError):
            self.submit()


class DocumentContentTests(TestCase):
    def test_extension_must_match_content(self):
        fake = SimpleUploadedFile("certificat.pdf", b"MZ\x90\x00 not a pdf")
        with self.assertRaises(JustificationError):
            services.validate_document(fake)
        services.validate_document(SimpleUploadedFile("scan.png", b"\x89PNG\r\n\x1a\n...."))
        services.validate_document(SimpleUploadedFile("photo.jpg", b"\xff\xd8\xff\xe0...."))
        services.validate_document(None)  # a document is optional
