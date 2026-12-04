import datetime as dt

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from academics.models import Session
from attendance.lifecycle import close_session
from attendance.models import Attendance
from attendance.scanning import process_scan
from core.testing import MONDAY, at, make_user, make_world


class AccessControlTests(TestCase):
    """Every protected page must refuse anonymous users and wrong roles."""

    def setUp(self):
        self.w = make_world(n_students=1)
        self.student, self.teacher, self.admin = self.w.students[0], self.w.teacher, self.w.admin
        self.s_pk = self.w.session.pk

    def get(self, user, name, *args):
        if user:
            self.client.force_login(user)
        else:
            self.client.logout()
        return self.client.get(reverse(name, args=args))

    def test_anonymous_is_redirected_everywhere(self):
        for name, args in (
            ("student_dashboard", ()), ("teacher_today", ()), ("admin_dashboard", ()), ("sessions_list", ()),
            ("session_detail", (self.s_pk,)), ("justif_queue", ()), ("admin_hours", ()), ("admin_tools", ()),
        ):
            self.assertEqual(self.get(None, name, *args).status_code, 302, name)

    def test_students_cannot_reach_admin_or_teacher_pages(self):
        for name, args in (
            ("admin_dashboard", ()), ("sessions_list", ()), ("session_detail", (self.s_pk,)), ("justif_queue", ()),
            ("admin_hours", ()), ("admin_hours_xlsx", ()), ("admin_scans", ()), ("admin_simulator", ()), ("teacher_today", ()),
        ):
            self.assertEqual(self.get(self.student, name, *args).status_code, 403, name)

    def test_teachers_cannot_reach_admin_or_student_pages(self):
        for name in ("admin_dashboard", "sessions_list", "student_dashboard", "justification_new"):
            self.assertEqual(self.get(self.teacher, name).status_code, 403, name)

    def test_post_only_actions_refuse_get(self):
        self.client.force_login(self.admin)
        for name in ("session_cancel", "session_makeup", "attendance_correct"):
            self.assertEqual(self.client.get(reverse(name, args=[self.s_pk])).status_code, 405, name)

    def test_admin_pages_render(self):
        for name, args in (
            ("admin_dashboard", ()), ("sessions_list", ()), ("session_detail", (self.s_pk,)), ("justif_queue", ()),
            ("admin_hours", ()), ("admin_absences", ()), ("admin_alerts", ()), ("admin_scans", ()), ("admin_tools", ()),
            ("admin_simulator", ()),
        ):
            self.assertEqual(self.get(self.admin, name, *args).status_code, 200, name)


class TeacherFlowTests(TestCase):
    def setUp(self):
        self.w = make_world(n_students=2)
        process_scan(self.w.reader.token, "T0001", now=at(7, 55))
        process_scan(self.w.reader.token, "S0001", now=at(8, 3))

    def test_teacher_sees_roster_and_closes_session(self):
        self.client.force_login(self.w.teacher)
        page = self.client.get(reverse("teacher_session", args=[self.w.session.pk]))
        self.assertContains(page, "Clôturer la séance")
        response = self.client.post(reverse("teacher_close", args=[self.w.session.pk]), follow=True)
        self.assertContains(response, "1 absent(s)")
        self.assertEqual(Attendance.objects.filter(status="absent").count(), 1)

    def test_teacher_cannot_see_another_teachers_session(self):
        self.client.force_login(make_user("prof2", "teacher"))
        self.assertEqual(self.client.get(reverse("teacher_session", args=[self.w.session.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("teacher_close", args=[self.w.session.pk])).status_code, 404)

    def test_closing_twice_shows_error_not_crash(self):
        self.client.force_login(self.w.teacher)
        url = reverse("teacher_close", args=[self.w.session.pk])
        self.client.post(url)
        self.assertContains(self.client.post(url, follow=True), "ouverte")

    def test_today_lists_upcoming_sessions(self):
        today = timezone.localdate()
        Session.objects.create(slot=self.w.slot, date=today + dt.timedelta(days=1), start_time=dt.time(9), end_time=dt.time(11))
        self.client.force_login(self.w.teacher)
        self.assertEqual(self.client.get(reverse("teacher_today")).status_code, 200)


class AdminSessionFlowTests(TestCase):
    def setUp(self):
        self.w = make_world(n_students=2)
        self.client.force_login(self.w.admin)
        self.pk = self.w.session.pk

    def test_generate_sessions_via_form(self):
        end = MONDAY + dt.timedelta(days=14)
        response = self.client.post(reverse("session_generate"), {"date_from": MONDAY.isoformat(), "date_to": end.isoformat()}, follow=True)
        self.assertContains(response, "2 séance(s) créée(s)")
        bad = self.client.post(reverse("session_generate"), {"date_from": end.isoformat(), "date_to": MONDAY.isoformat()}, follow=True)
        self.assertContains(bad, "précède")

    def test_cancel_and_makeup(self):
        self.client.post(reverse("session_cancel", args=[self.pk]))
        self.w.session.refresh_from_db()
        self.assertEqual(self.w.session.status, "cancelled")
        response = self.client.post(reverse("session_makeup", args=[self.pk]), {"date": "2026-03-20", "start": "14:00", "end": "16:00"})
        self.assertEqual(Session.objects.filter(is_makeup=True).count(), 1)
        self.assertEqual(response.status_code, 302)

    def test_makeup_with_bad_times_and_duplicate_is_reported(self):
        bad = self.client.post(reverse("session_makeup", args=[self.pk]), {"date": "2026-03-20", "start": "16:00", "end": "14:00"}, follow=True)
        self.assertContains(bad, "heure de fin")
        data = {"date": "2026-03-20", "start": "14:00", "end": "16:00"}
        self.client.post(reverse("session_makeup", args=[self.pk]), data)
        dup = self.client.post(reverse("session_makeup", args=[self.pk]), data, follow=True)
        self.assertContains(dup, "existe déjà")

    def test_manual_correction_requires_reason(self):
        process_scan(self.w.reader.token, "T0001", now=at(8, 0))
        close_session(self.w.session, now=at(10))
        student = self.w.students[0]
        url = reverse("attendance_correct", args=[self.pk])
        bad = self.client.post(url, {"student": student.pk, "status": "present", "reason": ""}, follow=True)
        self.assertContains(bad, "motif est obligatoire")
        self.client.post(url, {"student": student.pk, "status": "present", "reason": "lecteur en panne"})
        self.assertEqual(Attendance.objects.get(student=student).status, "present")

    def test_session_detail_for_closed_session_shows_correction_form(self):
        process_scan(self.w.reader.token, "T0001", now=at(8, 0))
        close_session(self.w.session, now=at(10))
        self.assertContains(self.client.get(reverse("session_detail", args=[self.pk])), "Corriger")

    def test_sessions_list_filters(self):
        url = reverse("sessions_list") + f"?status=scheduled&group={self.w.group.pk}&date_from=2026-01-01"
        self.assertContains(self.client.get(url), "Mathématiques")
        self.assertNotContains(self.client.get(reverse("sessions_list") + "?status=closed"), "Mathématiques")


class TeacherHistoryAndErrorPagesTests(TestCase):
    def test_teacher_sees_recent_sessions_and_month_hours(self):
        w = make_world(n_students=1)
        yesterday = timezone.localdate() - dt.timedelta(days=1)
        past = Session.objects.create(slot=w.slot, date=yesterday, start_time=dt.time(8), end_time=dt.time(10), status="closed")
        self.client.force_login(w.teacher)
        page = self.client.get(reverse("teacher_today"))
        self.assertContains(page, "30 derniers jours")
        self.assertContains(page, reverse("teacher_session", args=[past.pk]))

    def test_french_error_pages(self):
        w = make_world(n_students=1)
        self.client.force_login(w.students[0])
        with self.settings(DEBUG=False):
            self.assertContains(self.client.get(reverse("admin_dashboard")), "Accès refusé", status_code=403)
            self.assertContains(self.client.get("/nexiste-pas/"), "Page introuvable", status_code=404)
