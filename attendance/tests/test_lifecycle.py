import datetime as dt

from django.core import mail
from django.test import TestCase

from academics.models import Session
from attendance.alerts import absence_count
from attendance.lifecycle import (
    LifecycleError, cancel_session, close_due_sessions, close_session, correct_attendance, create_makeup,
)
from attendance.models import AlertSent, Attendance
from attendance.scanning import process_scan
from attendance.stats import student_stats
from core.models import AuditLog, Notification
from core.services import set_setting
from core.testing import MONDAY, at, make_world


class CloseTests(TestCase):
    def setUp(self):
        self.w = make_world()
        process_scan(self.w.reader.token, "T0001", now=at(7, 55))
        process_scan(self.w.reader.token, "S0001", now=at(8, 2))

    def test_close_marks_missing_students_absent(self):
        absent = close_session(self.w.session, now=at(10))
        self.assertEqual(absent, 2)
        s = Attendance.objects.get(student=self.w.students[1])
        self.assertEqual(s.status, Attendance.Status.ABSENT)
        self.w.session.refresh_from_db()
        self.assertEqual(self.w.session.status, Session.Status.CLOSED)
        self.assertEqual(Attendance.objects.get(student=self.w.students[0]).status, "present")

    def test_close_twice_is_refused(self):
        close_session(self.w.session)
        with self.assertRaises(LifecycleError):
            close_session(self.w.session)

    def test_cancel_discards_attendance_and_notifies(self):
        cancel_session(self.w.session, self.w.admin)
        self.w.session.refresh_from_db()
        self.assertEqual(self.w.session.status, Session.Status.CANCELLED)
        self.assertFalse(Attendance.objects.exists())
        self.assertTrue(Notification.objects.filter(user=self.w.teacher, title="Séance annulée").exists())

    def test_closed_session_cannot_be_cancelled(self):
        close_session(self.w.session)
        with self.assertRaises(LifecycleError):
            cancel_session(self.w.session, self.w.admin)

    def test_makeup_session(self):
        slot = self.w.slot
        m = create_makeup(slot, MONDAY + dt.timedelta(days=7), dt.time(14), dt.time(16), self.w.admin)
        self.assertTrue(m.is_makeup)
        with self.assertRaises(LifecycleError):
            create_makeup(slot, MONDAY, dt.time(16), dt.time(14), self.w.admin)

    def test_sweep_closes_open_and_marks_missed(self):
        other = Session.objects.create(slot=self.w.slot, date=MONDAY, start_time=dt.time(14), end_time=dt.time(16))
        closed, missed = close_due_sessions(now=at(17))
        self.assertEqual((closed, missed), (1, 1))
        other.refresh_from_db()
        self.assertEqual(other.status, Session.Status.MISSED)
        self.assertFalse(other.attendances.exists())


class AlertTests(TestCase):
    """The alert counts ALL absences, fires once, and re-arms when the count drops."""

    def setUp(self):
        self.w = make_world(n_students=1)
        self.student = self.w.students[0]
        self.sessions = []
        for i in range(4):
            day = MONDAY + dt.timedelta(days=7 * (i + 1))  # the factory already owns MONDAY
            s = Session.objects.create(slot=self.w.slot, date=day, start_time=dt.time(8), end_time=dt.time(10))
            Session.objects.filter(pk=s.pk).update(status=Session.Status.OPEN)
            self.sessions.append(s)

    def close(self, i):
        close_session(self.sessions[i], now=at(10))

    def test_alert_fires_at_threshold_once(self):
        self.close(0); self.close(1)
        self.assertFalse(AlertSent.objects.exists())
        self.close(2)
        self.assertEqual(AlertSent.objects.get().absences, 3)
        sent = len(mail.outbox)
        self.close(3)
        self.assertEqual(len(mail.outbox), sent)  # no second alert
        self.assertTrue(Notification.objects.filter(user=self.student, title__startswith="Avertissement").exists())
        self.assertTrue(Notification.objects.filter(user=self.w.admin, title__startswith="Avertissement").exists())

    def test_justified_absences_still_count(self):
        for i in range(3):
            self.close(i)
        Attendance.objects.update(status=Attendance.Status.JUSTIFIED)
        self.assertEqual(absence_count(self.student, self.w.subject), 3)

    def test_threshold_is_configurable(self):
        set_setting("alert_threshold", 2)
        self.close(0); self.close(1)
        self.assertTrue(AlertSent.objects.exists())

    def test_correction_below_threshold_rearms_alert(self):
        for i in range(3):
            self.close(i)
        self.assertTrue(AlertSent.objects.exists())
        correct_attendance(self.sessions[0], self.student, "present", self.w.admin, "carte oubliée")
        self.assertFalse(AlertSent.objects.exists())
        self.close(3)  # back at 3 absences -> alert fires again
        self.assertTrue(AlertSent.objects.exists())

    def test_correction_requires_reason_and_is_audited(self):
        self.close(0)
        with self.assertRaises(LifecycleError):
            correct_attendance(self.sessions[0], self.student, "present", self.w.admin, "  ")
        correct_attendance(self.sessions[0], self.student, "present", self.w.admin, "panne lecteur")
        log = AuditLog.objects.get(action="attendance_corrected")
        self.assertEqual((log.old_value, log.new_value, log.reason), ("absent", "present", "panne lecteur"))
        self.assertTrue(Attendance.objects.get(session=self.sessions[0]).manual)

    def test_student_stats(self):
        self.close(0); self.close(1)
        correct_attendance(self.sessions[0], self.student, "present", self.w.admin, "ok")
        (row,) = student_stats(self.student)
        self.assertEqual((row.held, row.present, row.unjustified, row.justified), (2, 1, 1, 0))
        self.assertFalse(row.at_threshold)


class SweepResilienceTests(TestCase):
    def test_one_concurrent_close_does_not_abort_the_sweep(self):
        from unittest import mock
        w = make_world(n_students=1)
        second = Session.objects.create(slot=w.slot, date=MONDAY, start_time=dt.time(11), end_time=dt.time(12))
        Session.objects.filter(pk__in=[w.session.pk, second.pk]).update(status=Session.Status.OPEN)
        real_close = close_session
        calls = []

        def flaky(session, by=None, now=None):
            calls.append(session.pk)
            if session.pk == w.session.pk:
                raise LifecycleError("already closed by the teacher")
            return real_close(session, by=by, now=now)

        with mock.patch("attendance.lifecycle.close_session", side_effect=flaky):
            closed, _ = close_due_sessions(now=at(15))
        self.assertEqual(closed, 1)
        second.refresh_from_db()
        self.assertEqual(second.status, Session.Status.CLOSED)
