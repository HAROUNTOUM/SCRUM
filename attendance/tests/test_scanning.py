import datetime as dt

from django.test import TestCase

from academics.models import Reader, Room, Session, Slot
from accounts.models import Card
from attendance.models import Attendance, Scan
from attendance.scanning import process_scan
from core.testing import MONDAY, at, make_student, make_world, make_group


class ScanTests(TestCase):
    def setUp(self):
        self.w = make_world()
        self.token = self.w.reader.token

    def scan(self, uid, hour=8, minute=0):
        return process_scan(self.token, uid, now=at(hour, minute))

    def open_session(self):
        self.assertEqual(self.scan("T0001", 7, 55).code, "opened")

    def test_teacher_badge_opens_session(self):
        result = self.scan("T0001", 7, 55)
        self.assertTrue(result.ok)
        self.w.session.refresh_from_db()
        self.assertEqual(self.w.session.status, Session.Status.OPEN)

    def test_teacher_second_badge_is_already_open(self):
        self.open_session()
        self.assertEqual(self.scan("T0001", 8, 5).code, "already_open")

    def test_teacher_outside_tolerance_is_refused(self):
        result = self.scan("T0001", 7, 30)
        self.assertEqual(result.code, "no_session")
        self.assertFalse(result.ok)

    def test_other_teachers_badge_does_not_open_session(self):
        other = make_student("x", self.w.group)  # a user that is not the teacher
        from core.testing import make_user
        t2 = make_user("prof2", "teacher")
        Card.objects.create(uid="T0002", user=t2)
        self.assertEqual(self.scan("T0002", 8, 0).code, "no_session")
        self.w.session.refresh_from_db()
        self.assertEqual(self.w.session.status, Session.Status.SCHEDULED)

    def test_student_before_teacher_is_refused_and_logged(self):
        result = self.scan("S0001", 8, 1)
        self.assertEqual(result.code, "session_not_open")
        self.assertEqual(Scan.objects.filter(code="session_not_open").count(), 1)
        self.assertFalse(Attendance.objects.exists())

    def test_student_present_then_duplicate(self):
        self.open_session()
        first = self.scan("S0001", 8, 5)
        self.assertEqual(first.code, "present")
        self.assertFalse(first.late)
        self.assertEqual(self.scan("S0001", 8, 6).code, "duplicate")
        self.assertEqual(Attendance.objects.filter(student=self.w.students[0]).count(), 1)

    def test_student_late_after_cutoff(self):
        self.open_session()
        result = self.scan("S0002", 8, 16)
        self.assertTrue(result.ok)
        self.assertTrue(result.late)
        self.assertTrue(Attendance.objects.get(student=self.w.students[1]).late)

    def test_unknown_card_is_refused_and_logged(self):
        result = self.scan("FFFF")
        self.assertEqual(result.code, "unknown_card")
        self.assertEqual(Scan.objects.get().card_uid, "FFFF")

    def test_inactive_card_is_refused(self):
        Card.objects.filter(uid="S0003").update(active=False)
        self.open_session()
        self.assertEqual(self.scan("S0003", 8, 5).code, "inactive_card")

    def test_uid_formatting_is_normalised(self):
        self.open_session()
        self.assertEqual(self.scan(" s0-001 ", 8, 5).code, "present")

    def test_invalid_reader_token(self):
        self.assertEqual(process_scan("nope", "S0001", now=at(8)).code, "invalid_reader")
        self.assertFalse(Scan.objects.exists())

    def test_inactive_reader_is_refused(self):
        Reader.objects.filter(pk=self.w.reader.pk).update(active=False)
        self.assertEqual(self.scan("T0001").code, "invalid_reader")

    def test_student_from_another_group_is_refused(self):
        from academics.models import Group
        other = make_student("zed", make_group("G2"), uid="Z0001")
        self.open_session()
        self.assertEqual(self.scan("Z0001", 8, 5).code, "wrong_group")
        self.assertFalse(Attendance.objects.filter(student=other).exists())

    def test_admin_card_cannot_scan(self):
        Card.objects.create(uid="A0001", user=self.w.admin)
        self.assertEqual(self.scan("A0001").code, "not_allowed")

    def test_cancelled_session_cannot_be_opened(self):
        Session.objects.filter(pk=self.w.session.pk).update(status=Session.Status.CANCELLED)
        self.assertEqual(self.scan("T0001").code, "session_cancelled")

    def test_back_to_back_sessions_attach_to_the_one_containing_now(self):
        w = self.w
        slot2 = Slot.objects.create(
            group=w.group, subject=w.subject, teacher=w.teacher, room=w.room,
            weekday=MONDAY.weekday(), start_time=dt.time(10), end_time=dt.time(12),
        )
        second = Session.objects.create(slot=slot2, date=MONDAY, start_time=dt.time(10), end_time=dt.time(12))
        self.open_session()  # first stays open (teacher never closed it)
        self.assertEqual(self.scan("T0001", 9, 58).code, "already_open")  # still inside the first session
        self.assertEqual(self.scan("T0001", 10, 0).code, "opened")  # second starts
        result = self.scan("S0001", 10, 5)
        self.assertEqual(result.code, "present")
        self.assertEqual(Attendance.objects.get().session_id, second.pk)
        # a student badging just before the boundary still belongs to the first session
        self.assertEqual(self.scan("S0002", 9, 58).code, "present")
        self.assertEqual(Attendance.objects.get(student=w.students[1]).session_id, w.session.pk)

    def test_scan_on_another_day_does_not_match(self):
        self.assertEqual(
            process_scan(self.token, "T0001", now=at(8, 0, MONDAY + dt.timedelta(days=1))).code, "no_session"
        )
