import datetime as dt
import io

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from openpyxl import load_workbook

from academics.models import Session
from attendance.lifecycle import close_due_sessions, close_session
from attendance.scanning import process_scan
from core.services import get_setting
from core.testing import MONDAY, at, make_world
from reports import services
from reports.exports import _safe_cell


def run_session(w, session, present=("S0001",), hour=8):
    day = session.date
    process_scan(w.reader.token, "T0001", now=at(hour, 0, day))
    for uid in present:
        process_scan(w.reader.token, uid, now=at(hour, 5, day))
    close_session(session, now=at(hour + 2, 0, day))


class HoursTests(TestCase):
    def setUp(self):
        self.w = make_world(n_students=2)
        week2 = Session.objects.create(slot=self.w.slot, date=MONDAY + dt.timedelta(days=7), start_time=dt.time(8), end_time=dt.time(10))
        week3 = Session.objects.create(slot=self.w.slot, date=MONDAY + dt.timedelta(days=14), start_time=dt.time(8), end_time=dt.time(10))
        week4 = Session.objects.create(slot=self.w.slot, date=MONDAY + dt.timedelta(days=21), start_time=dt.time(8), end_time=dt.time(10))
        run_session(self.w, self.w.session)
        self.week3, self.week2, self.week4 = week3, week2, week4
        week3.status = "cancelled"; week3.save()
        week4.status = "missed"; week4.save()

    def test_only_closed_sessions_count_as_done_and_cancelled_not_planned(self):
        (row,) = services.teacher_hours()
        self.assertEqual(row.sessions_done, 1)
        self.assertEqual(row.done_hours, 2.0)
        self.assertEqual(row.planned_hours, 6.0)  # closed + scheduled + missed; the cancelled one excluded
        self.assertEqual(row.gap, -4.0)

    def test_filters_and_granularity(self):
        rows = services.teacher_hours(granularity="week")
        self.assertEqual(len(rows), 3)
        self.assertEqual(services.teacher_hours(date_to=MONDAY)[0].planned_hours, 2.0)
        self.assertEqual(services.teacher_hours(group=self.w.group, subject=self.w.subject, teacher=self.w.teacher)[0].done_hours, 2.0)
        self.assertEqual(services.teacher_hours(date_from=MONDAY + dt.timedelta(days=60)), [])

    def test_semester_label(self):
        self.assertEqual(services.semester_label(dt.date(2026, 10, 1)), "2026/2027 S1")
        self.assertEqual(services.semester_label(dt.date(2027, 1, 20)), "2026/2027 S1")
        self.assertEqual(services.semester_label(dt.date(2027, 3, 2)), "2026/2027 S2")
        self.assertEqual(services.period_key(dt.date(2027, 3, 2), "month"), "Mars 2027")
        self.assertEqual(services.period_key(dt.date(2026, 12, 3), "week"), "Semaine du 30/11 au 06/12/2026")


class LedgerAndDashboardTests(TestCase):
    def setUp(self):
        self.w = make_world(n_students=2)
        run_session(self.w, self.w.session)  # s1 present, s2 absent

    def test_ledger_rows(self):
        rows = services.absence_ledger()
        by_name = {r.student.username: r for r in rows}
        self.assertEqual((by_name["s1"].present, by_name["s1"].absences), (1, 0))
        self.assertEqual((by_name["s2"].present, by_name["s2"].absences), (0, 1))
        self.assertEqual(services.absence_ledger(only_at_threshold=True), [])
        self.assertEqual(len(services.absence_ledger(group=self.w.group, subject=self.w.subject)), 2)

    def test_dashboard_numbers(self):
        d = services.dashboard()
        self.assertEqual((d["students"], d["teachers"], d["groups"], d["subjects"]), (2, 1, 1, 1))
        self.assertEqual((d["sessions_done"], d["overall_rate"], d["unjustified"]), (1, 50, 1))
        self.assertEqual(d["by_group"][0]["rate"], 50)
        self.assertEqual(services.attendance_rate(0, 0), 0)


class AdminReportViewTests(TestCase):
    def setUp(self):
        self.w = make_world(n_students=2)
        run_session(self.w, self.w.session)
        self.client.force_login(self.w.admin)

    def test_pages_render_with_data(self):
        for name in ("admin_dashboard", "admin_hours", "admin_absences", "admin_alerts", "admin_scans", "admin_tools"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        self.assertContains(self.client.get(reverse("admin_scans") + "?refus=1"), "Pointages")
        self.assertContains(self.client.get(reverse("admin_hours") + "?granularity=month&date_from=2026-01-01"), "Mars 2026")

    def test_xlsx_exports(self):
        for name, sheet_first in (("admin_hours_xlsx", "Enseignant"), ("admin_absences_xlsx", "Matricule")):
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 200)
            ws = load_workbook(io.BytesIO(response.content)).active
            self.assertEqual(ws["A1"].value, sheet_first)
            self.assertGreaterEqual(ws.max_row, 2)

    def test_pdf_export(self):
        response = self.client.get(reverse("admin_hours_pdf"))
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF"))

    def test_spreadsheet_formula_injection_is_neutralised(self):
        self.assertEqual(_safe_cell("=HYPERLINK(\"x\")"), "'=HYPERLINK(\"x\")")
        self.assertEqual(_safe_cell("@cmd"), "'@cmd")
        self.assertEqual(_safe_cell("Normal"), "Normal")
        self.assertEqual(_safe_cell(5), 5)

    def test_csv_import_view(self):
        csv = "matricule;nom;prenom;promo;groupe;carte\n900;Nom;Prenom;1CP;G9;C900\n".encode()
        response = self.client.post(reverse("admin_import"), {"file": SimpleUploadedFile("e.csv", csv)}, follow=True)
        self.assertContains(response, "1 créé")
        bad = self.client.post(reverse("admin_import"), {"file": SimpleUploadedFile("e.txt", b"x")}, follow=True)
        self.assertContains(bad, ".csv")
        latin = self.client.post(reverse("admin_import"), {"file": SimpleUploadedFile("e.csv", "é".encode("latin-1"))}, follow=True)
        self.assertContains(latin, "UTF-8")

    def test_simulator_uses_the_real_engine(self):
        response = self.client.post(reverse("admin_simulator"), {"reader": self.w.reader.pk, "uid": "UNKNOWN"})
        self.assertContains(response, "Carte inconnue")


class CommandTests(TestCase):
    def test_close_due_sessions_command(self):
        w = make_world(n_students=1)
        process_scan(w.reader.token, "T0001", now=at(7, 55))
        call_command("close_due_sessions")  # real clock: March 2026 session is long past
        w.session.refresh_from_db()
        self.assertEqual(w.session.status, "closed")

    def test_sweep_is_noop_when_nothing_due(self):
        self.assertEqual(close_due_sessions(), (0, 0))


class HoursPresentationTests(TestCase):
    def test_future_sessions_are_upcoming_not_missing(self):
        w = make_world(n_students=1)
        Session.objects.filter(pk=w.session.pk).update(date=dt.date(2026, 3, 9))  # a Monday in the "future"
        (row,) = services.teacher_hours(now=at(12))  # 'now' = 02/03/2026 12:00
        self.assertEqual((row.planned_hours, row.done_hours, row.upcoming_hours, row.gap), (0.0, 0.0, 2.0, 0.0))

    def test_session_later_today_is_upcoming(self):
        w = make_world(n_students=1)
        (row,) = services.teacher_hours(now=at(9))  # the 8-10 session hasn't ended yet
        self.assertEqual((row.planned_hours, row.upcoming_hours), (0.0, 2.0))
        (row,) = services.teacher_hours(now=at(11))  # ended but never closed: counts as missing
        self.assertEqual((row.planned_hours, row.gap), (2.0, -2.0))

    def test_hours_filter_and_labels(self):
        from core.templatetags.registre import action_label, hours, scan_label, status_word
        self.assertEqual([hours(2.0), hours(23.333), hours(-3.5), hours(0), hours(None)], ["2 h", "23 h 20", "−3 h 30", "0 h", ""])
        self.assertEqual((scan_label("wrong_group"), scan_label("zzz")), ("Mauvais groupe", "zzz"))
        self.assertEqual((action_label("session_closed"), status_word("justified")), ("Séance clôturée", "justifié"))

    def test_pdf_with_filters_and_typographic_characters_builds(self):
        w = make_world(n_students=1)
        self.client.force_login(w.admin)
        response = self.client.get(reverse("admin_hours_pdf") + f"?teacher={w.teacher.pk}&date_from=2026-01-01")
        self.assertTrue(response.content.startswith(b"%PDF"))

    def test_simulator_keeps_reader_and_clears_uid(self):
        w = make_world(n_students=1)
        self.client.force_login(w.admin)
        response = self.client.post(reverse("admin_simulator"), {"reader": w.reader.pk, "uid": "S0001"})
        form = response.context["form"]
        self.assertEqual(form.initial["reader"], w.reader)
        self.assertFalse(form.is_bound)
