import datetime as dt

from academics.models import Session
from attendance.models import Attendance
from core.testing import make_user
from justifications.services import submit

from .base import ApiTestCase


class TeacherTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.open = Session.objects.create(slot=self.world.slot, date=self.today, start_time=dt.time(8), end_time=dt.time(10), status="open")

    def test_sessions(self):
        data = self.api_get("teacher_sessions", self.teacher).json()
        self.assertEqual([s["id"] for s in data["upcoming"]], [self.open.pk])
        self.assertEqual([s["id"] for s in data["recent"]], [self.closed.pk])

    def test_close_records_absentees_once(self):
        Attendance.objects.create(session=self.open, student=self.other, status="present")
        data = self.api_post("teacher_close", self.teacher, args=[self.open.pk]).json()
        self.assertEqual((data["status"], data["can_close"]), ("closed", False))
        self.assertEqual(sum(r["status"] == "absent" for r in data["roster"]), 2)
        self.assertError(self.api_post("teacher_close", self.teacher, args=[self.open.pk]), 409, "conflict")

    def test_another_teachers_session_is_not_found(self):
        stranger = make_user("prof2", "teacher")
        self.assertError(self.api_get("teacher_session", stranger, args=[self.open.pk]), 404, "not_found")
        self.assertError(self.api_post("teacher_close", stranger, args=[self.open.pk]), 404, "not_found")
        self.open.refresh_from_db()
        self.assertEqual(self.open.status, "open")


class AdminTests(ApiTestCase):
    def test_dashboard_and_reports(self):
        self.assertEqual(self.api_get("admin_dashboard", self.admin).json()["students"], 3)
        self.assertEqual(len(self.api_get("admin_absences", self.admin).json()["items"]), 3)
        self.assertEqual(self.api_get("admin_absences", self.admin, at_threshold="1").json()["items"], [])
        self.assertEqual(self.api_get("admin_hours", self.admin, granularity="month").status_code, 200)
        self.assertError(self.api_get("admin_hours", self.admin, granularity="year"), 400, "bad_request")

    def test_session_filters(self):
        items = self.api_get("admin_sessions", self.admin, status="closed").json()["items"]
        self.assertEqual([s["id"] for s in items], [self.closed.pk])
        self.assertError(self.api_get("admin_sessions", self.admin, date_from="hier"), 422, "validation_error")

    def test_cancel(self):
        planned = Session.objects.create(slot=self.world.slot, date=self.today, start_time=dt.time(8), end_time=dt.time(10))
        self.assertEqual(self.api_post("admin_cancel", self.admin, args=[planned.pk]).json()["status"], "cancelled")
        self.assertError(self.api_post("admin_cancel", self.admin, args=[self.closed.pk]), 409, "conflict")

    def test_makeup(self):
        body = {"date": str(self.today), "start": "14:00", "end": "16:00"}
        self.assertTrue(self.api_post("admin_makeup", self.admin, args=[self.closed.pk], data=body).json()["makeup"])
        self.assertError(self.api_post("admin_makeup", self.admin, args=[self.closed.pk], data=body), 409, "conflict")
        self.assertError(self.api_post("admin_makeup", self.admin, args=[self.closed.pk], data={}), 422, "validation_error")

    def test_correction_needs_a_reason(self):
        body = {"student": self.student.pk, "status": "present"}
        self.assertError(self.api_post("admin_correction", self.admin, args=[self.closed.pk], data=body), 422, "validation_error")
        data = self.api_post("admin_correction", self.admin, args=[self.closed.pk], data={**body, "reason": "Carte oubliée"}).json()
        row = next(r for r in data["roster"] if r["student_id"] == self.student.pk)
        self.assertEqual((row["status"], row["manual"]), ("present", True))

    def test_decision(self):
        item = submit(self.student, [self.absence.pk], "Malade")
        self.assertEqual(len(self.api_get("admin_justifications", self.admin).json()["items"]), 1)
        refuse = self.api_post("admin_decision", self.admin, args=[item.pk], data={"decision": "refuse"})
        self.assertError(refuse, 409, "conflict")  # a refusal must be explained
        data = self.api_post("admin_decision", self.admin, args=[item.pk], data={"decision": "accept"}).json()
        self.assertEqual((data["status"], data["absences"][0]["status"]), ("accepted", "justified"))
        self.assertError(self.api_post("admin_decision", self.admin, args=[item.pk], data={"decision": "accept"}), 409, "conflict")
        self.assertEqual(self.api_get("admin_justification", self.admin, args=[item.pk]).json()["status"], "accepted")
        self.assertError(self.api_get("admin_justifications", self.admin, status="nope"), 400, "bad_request")
