"""Démonstration transverse de la revue finale (28-30 décembre 2026).

Un seul scénario traverse tous les modules par HTTP, comme le feraient le lecteur RFID et les
trois rôles : `python manage.py test core.tests.test_parcours_transverse -v 2`.
Seule la connexion Google est remplacée par `force_login` (voir accounts/tests/test_google.py).
"""
import datetime as dt
import json
from unittest import mock

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse

from academics.models import Session
from attendance.models import AlertSent, Attendance, Scan
from core.models import AuditLog
from core.testing import MONDAY, at, make_world
from justifications.models import Justification


class ParcoursTransverseTests(TestCase):
    def setUp(self):
        self.w = make_world(n_students=2)
        self.present, self.absent = self.w.students
        slot = self.w.slot
        later = [
            Session.objects.create(slot=slot, date=MONDAY + dt.timedelta(days=n), start_time=slot.start_time, end_time=slot.end_time)
            for n in (1, 2, 3)
        ]
        self.sessions = [self.w.session, *later]

    def freeze(self, moment):
        return mock.patch("django.utils.timezone.now", return_value=moment)

    def client_for(self, user) -> Client:
        client = Client()
        client.force_login(user)
        return client

    def badge(self, uid: str, token: str | None = None):
        return Client().post(
            reverse("api_scan"), json.dumps({"uid": uid}), content_type="application/json",
            headers={"X-Reader-Token": token or self.w.reader.token},
        )

    def hold_session(self, session: Session, student_minute: int = 5) -> None:
        """Teacher opens by badge, one student badges, teacher closes from the web page."""
        with self.freeze(at(8, 0, session.date)):
            self.assertEqual(self.badge("T0001").json()["code"], "opened")
        with self.freeze(at(8, student_minute, session.date)):
            self.assertEqual(self.badge("S0001").json()["code"], "present")
        with self.freeze(at(9, 55, session.date)):
            response = self.client_for(self.w.teacher).post(reverse("teacher_close", args=[session.pk]))
            self.assertRedirects(response, reverse("teacher_session", args=[session.pk]))

    def test_demonstration_de_bout_en_bout(self):
        self._sequence_1_roles()
        self._sequence_2_refus_du_lecteur()
        self._sequence_3_pointage_et_cloture()
        self._sequence_4_alerte_unique()
        self._sequence_5_justification()
        self._sequence_6_pilotage()

    def _sequence_1_roles(self):
        self.assertEqual(Client().get(reverse("admin_dashboard")).status_code, 302)
        for user, page in ((self.w.admin, "admin_dashboard"), (self.w.teacher, "teacher_today"), (self.absent, "student_dashboard")):
            self.assertRedirects(self.client_for(user).get(reverse("home")), reverse(page))
        self.assertEqual(self.client_for(self.absent).get(reverse("admin_dashboard")).status_code, 403)

    def _sequence_2_refus_du_lecteur(self):
        with self.freeze(at(7, 55)):
            self.assertEqual(self.badge("T0001", token="faux-jeton").status_code, 401)
            for uid, code in (("INCONNUE", "unknown_card"), ("S0001", "session_not_open")):
                response = self.badge(uid)
                self.assertEqual((response.status_code, response.json()["code"]), (422, code))
        self.assertEqual(Scan.objects.filter(ok=False).count(), 2)

    def _sequence_3_pointage_et_cloture(self):
        first = self.sessions[0]
        self.hold_session(first, student_minute=20)
        self.assertTrue(Attendance.objects.get(session=first, student=self.present).late)
        self.assertEqual(Attendance.objects.get(session=first, student=self.absent).status, "absent")
        self.hold_session(self.sessions[1])
        self.assertFalse(AlertSent.objects.exists())

    def _sequence_4_alerte_unique(self):
        mail.outbox.clear()
        self.hold_session(self.sessions[2])
        self.assertEqual(AlertSent.objects.get().student, self.absent)
        alerted = sorted(address for message in mail.outbox for address in message.to)
        self.assertEqual(alerted, sorted([self.absent.email, self.w.admin.email]))
        mail.outbox.clear()
        self.hold_session(self.sessions[3])  # quatrième absence : aucun nouvel envoi
        self.assertEqual((AlertSent.objects.count(), len(mail.outbox)), (1, 0))

    def _sequence_5_justification(self):
        absence = Attendance.objects.get(session=self.sessions[3], student=self.absent)
        with self.freeze(at(12, 0, self.sessions[3].date)):
            student = self.client_for(self.absent)
            response = student.post(reverse("justification_new"), {
                "absences": [absence.pk], "reason": "Rendez-vous médical",
                "document": SimpleUploadedFile("certificat.pdf", b"%PDF-1.4 demo"),
            })
            self.assertRedirects(response, reverse("justification_list"))
            request = Justification.objects.get()
            stranger = self.client_for(self.present).get(reverse("justif_document", args=[request.pk]))
            self.assertIn(stranger.status_code, (403, 404))
            self.client_for(self.w.admin).post(
                reverse("justif_detail", args=[request.pk]), {"decision": "accept", "observation": "Certificat conforme"},
            )
        absence.refresh_from_db()
        request.refresh_from_db()
        self.assertEqual((request.status, absence.status), ("accepted", "justified"))
        self.assertTrue(AuditLog.objects.filter(action="justification_decided", actor=self.w.admin).exists())
        self.assertTrue(self.absent.notifications.filter(title="Justification acceptée").exists())

    def _sequence_6_pilotage(self):
        admin = self.client_for(self.w.admin)
        for name in ("admin_dashboard", "admin_absences", "admin_hours", "admin_alerts", "admin_scans"):
            self.assertEqual(admin.get(reverse(name)).status_code, 200, name)
        self.assertTrue(admin.get(reverse("admin_hours_pdf")).content.startswith(b"%PDF-"))
        for name in ("admin_hours_xlsx", "admin_absences_xlsx"):
            self.assertTrue(admin.get(reverse(name)).content.startswith(b"PK"), name)
