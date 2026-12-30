import datetime as dt

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from academics.models import Session
from attendance.models import Attendance
from core.testing import make_world
from mobile_api import tokens


class ApiTestCase(TestCase):
    """A small school with one session held yesterday: s1 absent, s2 and s3 present."""

    @classmethod
    def setUpTestData(cls):
        cls.world = make_world()
        cls.student, cls.other, cls.third = cls.world.students
        cls.teacher, cls.admin = cls.world.teacher, cls.world.admin
        cls.today = timezone.localdate()
        cls.closed = Session.objects.create(
            slot=cls.world.slot, date=cls.today - dt.timedelta(days=1), start_time=dt.time(8), end_time=dt.time(10), status="closed",
        )
        cls.absence = Attendance.objects.create(session=cls.closed, student=cls.student, status="absent")
        for user in (cls.other, cls.third):
            Attendance.objects.create(session=cls.closed, student=user, status="present")

    def setUp(self):
        self._tokens = {}

    def auth(self, user) -> dict:
        if user is None:
            return {}
        if user.pk not in self._tokens:
            self._tokens[user.pk] = tokens.issue(user)
        return {"Authorization": f"Bearer {self._tokens[user.pk]}"}

    def api_get(self, name, user=None, args=(), **params):
        return self.client.get(reverse(f"mobile_api:{name}", args=args), params, headers=self.auth(user))

    def api_post(self, name, user=None, args=(), data=None, **kwargs):
        kwargs.setdefault("content_type", "application/json")
        return self.client.post(reverse(f"mobile_api:{name}", args=args), data if data is not None else {}, headers=self.auth(user), **kwargs)

    def assertError(self, response, status: int, code: str):
        self.assertEqual(response.status_code, status, response.content)
        self.assertEqual(response.json()["error"]["code"], code)
